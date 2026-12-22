"""Absolute deadlines for the sequential Linux pilot and its fresh workers."""

from contextlib import contextmanager
import signal
import time


class ComputeLimitExceeded(TimeoutError):
    """The phase must stop, including setup, validation and scoring."""


def remaining(deadline):
    seconds = deadline - time.time()
    if seconds <= 0:
        raise TimeoutError('deadline reached')
    return seconds


@contextmanager
def watchdog(deadline, error=TimeoutError, message='session watchdog expired'):
    """Bound blocking operations too. A nested scope preserves the earlier alarm."""
    seconds = deadline - time.time()
    if seconds <= 0:
        raise error(message)
    previous, interval = signal.getitimer(signal.ITIMER_REAL)
    if previous and previous <= seconds:
        yield
        return

    def expire(signum, frame):
        raise error(message)

    restore_at = time.monotonic() + previous
    handler = signal.signal(signal.SIGALRM, expire)
    try:
        signal.setitimer(signal.ITIMER_REAL, seconds)
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, handler)
        if previous:
            signal.setitimer(signal.ITIMER_REAL, max(.000001, restore_at - time.monotonic()), interval)
