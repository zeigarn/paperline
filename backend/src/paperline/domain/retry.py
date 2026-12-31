"""When a failed attempt is repeated, and after which delay."""

import random
from dataclasses import dataclass
from datetime import timedelta

BASE_SECONDS = 2.0
LONGEST_SECONDS = 60.0
LONGEST_RETRY_AFTER_SECONDS = 300.0


# The worker disappeared, which is rarely the fault of the step. So also a step with one attempt is
# tried again, but not forever: a document could be the reason.
ATTEMPTS_AFTER_A_LOSS = 3


@dataclass(frozen=True)
class Failure:
    code: str
    message: str
    retryable: bool = False
    # What the other server asked for, for example with the Retry-After header.
    retry_after_seconds: float | None = None
    worker_lost: bool = False


def retry_delay(
    failure: Failure, attempt: int, max_attempts: int, rng: random.Random
) -> timedelta | None:
    """None means: give up. `attempt` counts from 1 and includes the one that just failed.

    The delay is random between zero and an exponentially growing limit ("full jitter"). Without
    the random part, all nodes that failed together would come back together.
    """
    if failure.worker_lost:
        max_attempts = max(max_attempts, ATTEMPTS_AFTER_A_LOSS)
    if not failure.retryable or attempt >= max_attempts:
        return None
    limit = min(LONGEST_SECONDS, BASE_SECONDS * 2**attempt)
    delay = rng.uniform(0, limit)
    if failure.retry_after_seconds is not None:
        delay = max(delay, min(failure.retry_after_seconds, LONGEST_RETRY_AFTER_SECONDS))
    return timedelta(seconds=delay)
