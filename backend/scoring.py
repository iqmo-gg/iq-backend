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


@dataclass(frozen=True)
class Totals:
    """Running totals of a puzzle's times, so its stats never need every time again."""

    players: int = 0
    sum_log: float = 0.0
    sum_log_sq: float = 0.0

    def plus(self, seconds: float) -> Totals:
        """The totals with one more time, in seconds."""
        value = math.log(seconds)
        return Totals(self.players + 1, self.sum_log + value, self.sum_log_sq + value * value)


def totals_of(times: Sequence[float]) -> Totals:
    """Add up a list of times, in seconds."""
    totals = Totals()
    for seconds in times:
        totals = totals.plus(seconds)
    return totals


def stats_from_totals(estimate: Estimate, totals: Totals) -> Stats:
    """Mix the estimate with the real times, given as running totals."""
    weight = ESTIMATE_PLAYERS + totals.players
    average = (ESTIMATE_PLAYERS * math.log(estimate.seconds) + totals.sum_log) / weight

    squares = 0.0
    if totals.players > 0:
        # Rounding can push this a hair below zero when every time is the same.
        squares = max(0.0, totals.sum_log_sq - totals.sum_log**2 / totals.players)
    spread = math.sqrt((ESTIMATE_PLAYERS * estimate.spread**2 + squares) / weight)
    return Stats(average=average, spread=spread)


def stats_of(estimate: Estimate, times: Sequence[float]) -> Stats:
    """Mix the estimate with the real times, in seconds."""
    return stats_from_totals(estimate, totals_of(times))


def iq_of(scores: Sequence[int]) -> int:
    """The average of whole scores, rounded with halves going up."""
    total = sum(scores)
    return (2 * total + len(scores)) // (2 * len(scores))


def score_of(stats: Stats, seconds: float) -> int:
    """Score one time: 100 is average, faster is higher, and it stays between 60 and 160."""
    raw = AVERAGE_SCORE + POINTS_PER_SPREAD * (stats.average - math.log(seconds)) / stats.spread
    kept = min(HIGHEST_SCORE, max(LOWEST_SCORE, raw))
    # Halves go up. Python's own round() would send them to the nearest even number.
    return math.floor(kept + 0.5)


def typical_seconds(stats: Stats) -> float:
    """Return the average as a time, to a tenth of a second."""
    return round(math.exp(stats.average), 1)
