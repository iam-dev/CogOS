"""Simulate bounded, paired outcomes on the accuracy grid of the pilot."""
from __future__ import annotations

import hashlib
import json
import math
import time

import numpy as np

from .analysis import BOOTSTRAPS, _audit, _check_phase, _matched, _mode, _number, _pair_scores


def _integer(value, minimum, name):
    if type(value) is not int or value < minimum:
        raise ValueError(f'{name} must be an integer >= {minimum}')
    return value


def _paired_data(rows, manifest):
    _check_phase(rows, 'power', manifest)
    arms, problems = _audit(rows, manifest)
    if problems:
        raise ValueError('incomplete power allocation')
    pairs, missing = _matched(arms, 'T2', 'T1')
    if missing or len(pairs) < 2:
        raise ValueError('power requires complete paired data from at least two fresh pairs')
    seed_counts = {len(v) for v in pairs.values()}
    if len(seed_counts) != 1:
        raise ValueError('freeze a common number of seeds per pair')
    for matched in pairs.values():
        for left, right in matched:
            for row in (left, right):
                if row.get('test_count') != 10 or abs(10*row['accuracy'] - round(10*row['accuracy'])) > 1e-8:
                    raise ValueError('power data must contain accuracy on ten scored inputs')
    grid = 10 * seed_counts.pop()
    observed = np.rint(np.array(_pair_scores(pairs)) * grid).astype(int)
    return observed[:, 0], observed[:, 1], grid


def _scenario(informed, placebo, grid, effect, edge_fraction):
    """Shift pilot informed scores to the specified mean on the bounded grid.

    Mix adjacent integer shifts at saturation boundaries. A prespecified edge
    component puts mass on near-chance vs perfect outcomes in both directions
    with sign probabilities chosen to preserve the same target effect.
    """
    target = np.mean(placebo) + effect * grid
    if not -1e-10 <= target <= grid + 1e-10:
        raise ValueError('assumed gain is impossible at the observed control accuracy')
    target = float(np.clip(target, 0, grid))
    for shift in range(-grid, grid+1):
        upper = np.clip(informed + shift, 0, grid)
        if upper.mean() >= target - 1e-12:
            break
    lower = np.clip(informed + shift - 1, 0, grid)
    span = upper.mean() - lower.mean()
    mix = np.clip((target - lower.mean())/span, 0, 1) if span else 1.0
    pmf = np.zeros(2 * grid + 1)
    for adjusted, weight in ((lower, 1-mix), (upper, mix)):
        hist = np.bincount(adjusted-placebo+grid, minlength=len(pmf))
        pmf += (1-edge_fraction)*weight*hist/len(placebo)
    edge = grid-round(grid/7)
    high = (1 + effect*grid/edge)/2
    pmf[grid+edge] += edge_fraction*high
    pmf[grid-edge] += edge_fraction*(1-high)
    pmf /= pmf.sum()
    return pmf


def _intervals(counts, n, grid, rng):
    """Sample percentile intervals exactly in law, without allocating B × N per study.

    n-fold convolution gives the conditional whole-pair bootstrap sum PMF.
    Dirichlet spacings generate the four order statistics of B uniform draws
    used by the linearly interpolated 2.5% and 97.5% quantiles. Mapping them
    through each conditional CDF yields the same endpoints as sorting B draws.
    """
    support = np.flatnonzero(counts.any(axis=0))
    left, right = int(support[0]), int(support[-1])
    if left == right:
        means = np.full(len(counts), (left-grid)/grid)
        return means, means
    width = n*(right-left)+1
    fft_size = 1 << (width-1).bit_length()
    f = np.fft.rfft(counts[:, left:right+1] / n, n=fft_size)
    pmf = np.fft.irfft(f**n, n=fft_size)[:, :width]
    cdf = np.cumsum(np.maximum(0, pmf), axis=1)
    cdf /= cdf[:, -1:]
    positions = np.array([.025, .975]) * (BOOTSTRAPS - 1)
    lower = np.floor(positions).astype(int)
    ranks = np.array([lower[0], lower[0]+1, lower[1], lower[1]+1]) + 1
    spacing = np.diff(np.r_[0, ranks, BOOTSTRAPS+1])
    uniforms = np.cumsum(rng.dirichlet(spacing, size=len(counts)),axis=1)[:, :4]
    samples = np.stack([np.searchsorted(dist, u) for dist,u in zip(cdf,uniforms)])
    sums = samples + n*(left-grid)
    endpoints = sums[:,::2] + np.diff(sums.reshape(-1,2,2),axis=2)[:,:,0] * (positions-lower)
    return endpoints[:,0]/(n*grid), endpoints[:,1]/(n*grid)


def _studies(pmf, n, grid, repetitions, rng, deadline):
    support = np.arange(-grid,grid+1)
    detected = magnitude = joint = negative = 0
    # Limit FFT memory footprint across batch sizes and machines.
    chunk = max(1,min(250,220_000//(2*grid*n+1)))
    for start in range(0,repetitions,chunk):
        if deadline is not None and time.monotonic() >= deadline:
            raise TimeoutError('simulation compute ceiling reached')
        k = min(chunk,repetitions-start)
        counts = rng.multinomial(n,pmf,size=k)
        gains = (counts @ support) / (n*grid)
        lo,hi = _intervals(counts,n,grid,rng)
        positive = lo > 1e-12
        large = gains >= .1-1e-12
        detected += int(positive.sum())
        magnitude += int(large.sum())
        joint += int((large & positive).sum())
        negative += int((hi < -1e-12).sum())
    return dict(detection_rate=detected/repetitions, magnitude_rate=magnitude/repetitions,
                joint_rate=joint/repetitions, negative_rejection_rate=negative/repetitions,
                two_sided_rejection_rate=(detected+negative)/repetitions)


def simulate_power(config):
    rows = config.get('rows',[])
    informed,placebo,grid = _paired_data(rows, config.get('manifest'))
    master = _integer(config.get('seed'),0,'simulation seed')
    reps = _integer(config.get('simulations',10_000),10_000,'studies per scenario and size')
    sizes = config.get('candidate_sizes')
    if not isinstance(sizes,list) or not sizes or any(type(n) is not int or n < 2 for n in sizes):
        raise ValueError('specify candidate pair counts of at least two')
    if sorted(set(sizes)) != sizes:
        raise ValueError('prespecify unique sizes in ascending order')
    scenarios = config.get('scenarios')
    if not isinstance(scenarios,list) or not scenarios:
        raise ValueError('prespecify pilot, higher-variance and null scenarios')
    names = set()
    kinds = set()
    definitions = []
    for scenario in scenarios:
        name = scenario.get('name')
        if not isinstance(name,str) or not name or name in names:
            raise ValueError('each scenario needs a unique name')
        names.add(name)
        effect = _number(scenario.get('effect'),maximum=.1)
        if effect not in (0,.10):
            raise ValueError('use a zero-effect null or a ten-point alternative')
        edges = _number(scenario.get('edge_fraction'),maximum=1)
        kinds.add((effect, bool(edges)))
        pmf = _scenario(informed,placebo,grid,effect,edges)
        support = np.arange(-grid,grid+1) / grid
        sd = math.sqrt(float(pmf @ ((support-effect)**2)))
        definitions.append((name,effect,edges,pmf,sd))
    if not ({(.1,False),(.1,True)} <= kinds and any(effect == 0 for effect,_ in kinds)):
        raise ValueError('prespecify a null, empirical alternative and higher-variance alternative')
    baseline = max(sd for _,effect,edge,_,sd in definitions if effect and not edge)
    if not any(sd > baseline+1e-12 for _,effect,edge,_,sd in definitions if effect and edge):
        raise ValueError('the stress scenario must increase paired variability')
    # One-sided Bernstein bound for the Monte Carlo binomial rejection count.
    # Per null scenario/size, chance of exceeding this cutoff when the true
    # two-sided rejection probability is .05 is at most 1%.
    alpha = .05
    log_inverse_tail = math.log(100)
    null_limit = (alpha + math.sqrt(2 * alpha * (1-alpha) * log_inverse_tail / reps)
                  + 2 * log_inverse_tail / (3*reps))
    plan = dict(null_alpha=alpha, null_mc_tail=.01, null_tolerance="Bernstein upper bound",
                seed=master, simulations=reps, candidate_sizes=sizes, scenarios=scenarios,
                bootstrap_draws=BOOTSTRAPS, protocol_version=2)
    digest = hashlib.sha256(json.dumps(plan,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    results = []
    qualified = []
    started = time.monotonic()
    limit = config.get('time_limit_seconds')
    deadline = None if limit is None else started + _number(limit)
    for n in sizes:
        passed = True
        for index,(name,effect,edge,pmf,sd) in enumerate(definitions):
            rng = np.random.default_rng(np.random.SeedSequence([master,n,index]))
            rates = _studies(pmf,n,grid,reps,rng,deadline)
            results.append(dict(scenario=name, effect=effect, edge_fraction=edge, sd=sd, pairs=n,
                                null_false_positive_rate=rates['two_sided_rejection_rate'] if not effect else None,
                                **rates))
            if effect:
                passed &= rates['detection_rate'] >= .80
            else:
                passed &= rates['two_sided_rejection_rate'] <= null_limit
        if passed:
            qualified.append(n)
    pilot_sd = float(np.std((informed-placebo)/grid,ddof=1))
    return dict(mode=_mode(rows[0]), null_rejection_limit=null_limit, plan=plan, plan_sha256=digest, pilot_pairs=len(informed),
                pilot_paired_sd=pilot_sd, approximate_n=math.ceil((2.8*pilot_sd/.10)**2),
                studies=results, required_n=min(qualified) if qualified else None,
                elapsed_seconds=time.monotonic()-started,
                disposition='candidate identified; formal approval pending' if qualified else
                            'expand and refreeze the size range; disclose the amendment')
