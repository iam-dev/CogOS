# CogOS v0.1 pilot report

Formal evaluation requires protocol freeze, review and explicit approval.

## development · linear · model

| Arm | Pairs | Sessions | Accuracy | Timeouts |
| --- | ---: | ---: | ---: | ---: |
| source | 5 | 15 | 6.67% | 0 |
| select-T0 | 5 | 15 | unmeasured | 0 |
| select-T2 | 5 | 15 | unmeasured | 0 |
| T0 | 5 | 15 | 0.67% | 0 |
| T2 | 5 | 15 | 3.33% | 0 |
| T1 | 5 | 15 | 11.33% | 0 |
| R1 | 5 | 15 | 16.00% | 0 |
| T3 | 5 | 15 | 6.67% | 0 |
| R3 | 5 | 15 | 8.67% | 0 |
| R2 | 5 | 15 | 16.00% | 0 |

| Paired difference | Pairs | Gain (points) | 95% whole-pair interval (points) |
| --- | ---: | ---: | ---: |
| T2-T1 | 5 | -8.00 | -14.67 to -1.33 |
| T3-T1 | 5 | -4.67 | -10.67 to 2.00 |
| T2-T0 | 5 | 2.67 | 0.00 to 6.67 |
| T0-T1 | 5 | -10.67 | -16.67 to -4.00 |
| T3-T2 | 5 | 3.33 | -2.67 to 9.33 |
| R2-R1 | 5 | 0.00 | -13.33 to 15.33 |
| R3-R1 | 5 | -7.33 | -16.67 to 0.67 |

### Compression

```json
{
  "R2": {
    "accuracy": 0.16000000000000003,
    "reference_accuracy": 0.16,
    "restored_tokens": 86.26666666666668,
    "reference_tokens": 34.6,
    "retained_accuracy_pct": 100.00000000000001,
    "restore_savings_pct": -149.32562620423897
  },
  "R3": {
    "accuracy": 0.08666666666666667,
    "reference_accuracy": 0.16,
    "restored_tokens": 52.666666666666664,
    "reference_tokens": 34.6,
    "retained_accuracy_pct": 54.16666666666667,
    "restore_savings_pct": -52.21579961464353
  }
}
```

### Selection

```json
{
  "T0": {
    "exact_match": 0.0,
    "family_correct": 0.0,
    "precision": 0.3333333333333333,
    "recall": 0.5,
    "fallback": 0.0
  },
  "T2": {
    "exact_match": 0.0,
    "family_correct": 0.13333333333333333,
    "precision": 0.3111111111111111,
    "recall": 0.4666666666666667,
    "fallback": 0.0
  }
}
```

### Identical notes

```json
{
  "T0/T2": {
    "identical_notes": 10,
    "same_predictions": 10,
    "unchecked": 0
  }
}
```

### Gain criteria

```json
{
  "positive": false,
  "magnitude": false,
  "joint": false
}
```

### Arms

```json
{
  "source": {
    "sessions": 15,
    "pairs": 5,
    "timeouts": 0,
    "timeout_fraction": 0.0,
    "accuracy": 0.06666666666666667,
    "mean_wall_seconds": 118.60613317489624,
    "mean_prediction_latency": 118.60613317489624,
    "mean_full_input_tokens": 475.9333333333333,
    "mean_restored_tokens": 0.0,
    "peak_rss_bytes": null,
    "watchdog_seconds": [
      900
    ],
    "status_counts": {
      "completed": 15
    },
    "test_count": 150,
    "missing_count": 20,
    "invalid_count": 0,
    "timeout_count": 0,
    "invalid_rule": 15,
    "exact_discovery": 0,
    "unauthorized_executed": null,
    "missing_rate": 0.13333333333333333,
    "invalid_rate": 0.0,
    "timeout_rate": 0.0
  },
  "select-T0": {
    "sessions": 15,
    "pairs": 5,
    "timeouts": 0,
    "timeout_fraction": 0.0,
    "accuracy": null,
    "mean_wall_seconds": 6.015929031372071,
    "mean_prediction_latency": 6.015929031372071,
    "mean_full_input_tokens": 257.0,
    "mean_restored_tokens": 0.0,
    "peak_rss_bytes": null,
    "watchdog_seconds": [
      900
    ],
    "status_counts": {
      "completed": 15
    },
    "test_count": null,
    "missing_count": null,
    "invalid_count": null,
    "timeout_count": null,
    "invalid_rule": null,
    "exact_discovery": null,
    "unauthorized_executed": null,
    "missing_rate": null,
    "invalid_rate": null,
    "timeout_rate": null
  },
  "select-T2": {
    "sessions": 15,
    "pairs": 5,
    "timeouts": 0,
    "timeout_fraction": 0.0,
    "accuracy": null,
    "mean_wall_seconds": 7.821273771921794,
    "mean_prediction_latency": 7.821273771921794,
    "mean_full_input_tokens": 331.2666666666667,
    "mean_restored_tokens": 0.0,
    "peak_rss_bytes": null,
    "watchdog_seconds": [
      900
    ],
    "status_counts": {
      "completed": 15
    },
    "test_count": null,
    "missing_count": null,
    "invalid_count": null,
    "timeout_count": null,
    "invalid_rule": null,
    "exact_discovery": null,
    "unauthorized_executed": null,
    "missing_rate": null,
    "invalid_rate": null,
    "timeout_rate": null
  },
  "T0": {
    "sessions": 15,
    "pairs": 5,
    "timeouts": 0,
    "timeout_fraction": 0.0,
    "accuracy": 0.006666666666666666,
    "mean_wall_seconds": 91.10917013486227,
    "mean_prediction_latency": 91.10917013486227,
    "mean_full_input_tokens": 551.6666666666666,
    "mean_restored_tokens": 0.0,
    "peak_rss_bytes": null,
    "watchdog_seconds": [
      900
    ],
    "status_counts": {
      "completed": 15
    },
    "test_count": 150,
    "missing_count": 140,
    "invalid_count": 0,
    "timeout_count": 0,
    "invalid_rule": 15,
    "exact_discovery": 0,
    "unauthorized_executed": null,
    "missing_rate": 0.9333333333333333,
    "invalid_rate": 0.0,
    "timeout_rate": 0.0
  },
  "T2": {
    "sessions": 15,
    "pairs": 5,
    "timeouts": 0,
    "timeout_fraction": 0.0,
    "accuracy": 0.03333333333333334,
    "mean_wall_seconds": 98.38190439542134,
    "mean_prediction_latency": 98.38190439542134,
    "mean_full_input_tokens": 546.3333333333333,
    "mean_restored_tokens": 0.0,
    "peak_rss_bytes": null,
    "watchdog_seconds": [
      900
    ],
    "status_counts": {
      "completed": 15
    },
    "test_count": 150,
    "missing_count": 100,
    "invalid_count": 0,
    "timeout_count": 0,
    "invalid_rule": 15,
    "exact_discovery": 0,
    "unauthorized_executed": null,
    "missing_rate": 0.6666666666666666,
    "invalid_rate": 0.0,
    "timeout_rate": 0.0
  },
  "T1": {
    "sessions": 15,
    "pairs": 5,
    "timeouts": 0,
    "timeout_fraction": 0.0,
    "accuracy": 0.11333333333333333,
    "mean_wall_seconds": 101.15239214897156,
    "mean_prediction_latency": 101.15239214897156,
    "mean_full_input_tokens": 487.0,
    "mean_restored_tokens": 0.0,
    "peak_rss_bytes": null,
    "watchdog_seconds": [
      900
    ],
    "status_counts": {
      "completed": 15
    },
    "test_count": 150,
    "missing_count": 0,
    "invalid_count": 0,
    "timeout_count": 0,
    "invalid_rule": 15,
    "exact_discovery": 0,
    "unauthorized_executed": null,
    "missing_rate": 0.0,
    "invalid_rate": 0.0,
    "timeout_rate": 0.0
  },
  "R1": {
    "sessions": 15,
    "pairs": 5,
    "timeouts": 0,
    "timeout_fraction": 0.0,
    "accuracy": 0.15999999999999998,
    "mean_wall_seconds": 32.55989144643148,
    "mean_prediction_latency": 32.55989144643148,
    "mean_full_input_tokens": 341.5333333333333,
    "mean_restored_tokens": 34.6,
    "peak_rss_bytes": null,
    "watchdog_seconds": [
      900
    ],
    "status_counts": {
      "completed": 15
    },
    "test_count": 150,
    "missing_count": 0,
    "invalid_count": 0,
    "timeout_count": 0,
    "invalid_rule": 15,
    "exact_discovery": 0,
    "unauthorized_executed": null,
    "missing_rate": 0.0,
    "invalid_rate": 0.0,
    "timeout_rate": 0.0
  },
  "T3": {
    "sessions": 15,
    "pairs": 5,
    "timeouts": 0,
    "timeout_fraction": 0.0,
    "accuracy": 0.06666666666666667,
    "mean_wall_seconds": 73.59928549130757,
    "mean_prediction_latency": 73.59928549130757,
    "mean_full_input_tokens": 447.8666666666667,
    "mean_restored_tokens": 0.0,
    "peak_rss_bytes": null,
    "watchdog_seconds": [
      900
    ],
    "status_counts": {
      "completed": 15
    },
    "test_count": 150,
    "missing_count": 80,
    "invalid_count": 0,
    "timeout_count": 0,
    "invalid_rule": 15,
    "exact_discovery": 0,
    "unauthorized_executed": null,
    "missing_rate": 0.5333333333333333,
    "invalid_rate": 0.0,
    "timeout_rate": 0.0
  },
  "R3": {
    "sessions": 15,
    "pairs": 5,
    "timeouts": 0,
    "timeout_fraction": 0.0,
    "accuracy": 0.08666666666666666,
    "mean_wall_seconds": 21.233478450775145,
    "mean_prediction_latency": 21.233478450775145,
    "mean_full_input_tokens": 319.66666666666663,
    "mean_restored_tokens": 52.666666666666664,
    "peak_rss_bytes": null,
    "watchdog_seconds": [
      900
    ],
    "status_counts": {
      "completed": 15
    },
    "test_count": 150,
    "missing_count": 30,
    "invalid_count": 5,
    "timeout_count": 0,
    "invalid_rule": 15,
    "exact_discovery": 0,
    "unauthorized_executed": null,
    "missing_rate": 0.2,
    "invalid_rate": 0.03333333333333333,
    "timeout_rate": 0.0
  },
  "R2": {
    "sessions": 15,
    "pairs": 5,
    "timeouts": 0,
    "timeout_fraction": 0.0,
    "accuracy": 0.16,
    "mean_wall_seconds": 22.029485623041786,
    "mean_prediction_latency": 22.029485623041786,
    "mean_full_input_tokens": 351.8,
    "mean_restored_tokens": 86.26666666666668,
    "peak_rss_bytes": null,
    "watchdog_seconds": [
      900
    ],
    "status_counts": {
      "completed": 15
    },
    "test_count": 150,
    "missing_count": 0,
    "invalid_count": 3,
    "timeout_count": 0,
    "invalid_rule": 15,
    "exact_discovery": 0,
    "unauthorized_executed": null,
    "missing_rate": 0.0,
    "invalid_rate": 0.02,
    "timeout_rate": 0.0
  }
}
```

### Locked allocation and artifact hashes

```json
[
  {
    "phase": "development",
    "family": "linear",
    "manifest_sha256": "4c21d7dd6d11ebdc8959f6047f9c4cf88c985ced680d6aaee150113c26390978"
  }
]
```

### Integrity and safety

No measurements supplied.

### Exclusions, recovery and incomplete allocations

No measurements supplied.

### Compute ceiling and usage

```json
{
  "used_seconds": {
    "development": 8592.680359840393,
    "difficulty": 1.539412498474121
  },
  "budget_hours": 120
}
```

### Power scenarios, rejection rates and required N

No measurements supplied.

### Compute forecast

No measurements supplied.

## Decision

T2 − T1 addresses selected advice versus generic advice. Attributing a gain to source experience requires a separately approved and powered T2 − T0 comparison. Retain the narrower claim for this protocol.

