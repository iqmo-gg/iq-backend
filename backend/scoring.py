"""How a time is compared with everyone else's. Plain functions, with no database.

Times are compared by ratio, so everything here works with logarithms.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

# The difficulty estimate counts as this many players who have already finished.
ESTIMATE_PLAYERS = 10

AVERAGE_SCORE = 100
POINTS_PER_SPREAD = 15
LOWEST_SCORE = 60
HIGHEST_SCORE = 160


@dataclass(frozen=True)
class Estimate:
    """A guess at how long a puzzle takes, made before anyone has played it."""

    seconds: float
    spread: float


@dataclass(frozen=True)
class Stats:
    """The average and the spread of a puzzle's times, both as logarithms."""

    average: float
    spread: float


def stats_of(estimate: Estimate, times: Sequence[float]) -> Stats:
    """Mix the estimate with the real times, in seconds."""
    logs = [math.log(seconds) for seconds in times]
    weight = ESTIMATE_PLAYERS + len(logs)
    total = math.fsum(logs)
    average = (ESTIMATE_PLAYERS * math.log(estimate.seconds) + total) / weight

    squares = 0.0
    if logs:
        mean = total / len(logs)
        squares = math.fsum((value - mean) ** 2 for value in logs)
    spread = math.sqrt((ESTIMATE_PLAYERS * estimate.spread**2 + squares) / weight)
    return Stats(average=average, spread=spread)


def score_of(stats: Stats, seconds: float) -> int:
    """Score one time: 100 is average, faster is higher, and it stays between 60 and 160."""
    raw = AVERAGE_SCORE + POINTS_PER_SPREAD * (stats.average - math.log(seconds)) / stats.spread
    kept = min(HIGHEST_SCORE, max(LOWEST_SCORE, raw))
    # Halves go up. Python's own round() would send them to the nearest even number.
    return math.floor(kept + 0.5)


def typical_seconds(stats: Stats) -> float:
    """Return the average as a time, to a tenth of a second."""
    return round(math.exp(stats.average), 1)
