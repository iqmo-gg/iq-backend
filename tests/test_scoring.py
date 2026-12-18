"""Tests for the scoring formulas. No database and no network."""

import math

import pytest

from backend.scoring import (
    Estimate,
    score_of,
    stats_from_totals,
    stats_of,
    totals_of,
    typical_seconds,
)

MATH = Estimate(seconds=45, spread=0.35)
CHESS = Estimate(seconds=40, spread=0.90)
HANOI = Estimate(seconds=45, spread=0.50)

# The three cases from the plan: (estimate, time in seconds, score alone, score in a crowd).
CASES = [
    (MATH, 28.0, 119, 120),
    (CHESS, 44.0, 98, 98),
    (HANOI, 22.0, 120, 121),
]


def crowd_times(estimate: Estimate, size: int = 1000) -> list[float]:
    """Return times that match the estimate: half a spread slower, half a spread faster."""
    slow = estimate.seconds * math.exp(estimate.spread)
    fast = estimate.seconds * math.exp(-estimate.spread)
    return [slow] * (size // 2) + [fast] * (size // 2)


@pytest.mark.parametrize(("estimate", "seconds", "alone", "crowd"), CASES)
def test_first_player_of_the_day(
    estimate: Estimate, seconds: float, alone: int, crowd: int
) -> None:
    stats = stats_of(estimate, [seconds])
    assert score_of(stats, seconds) == alone


@pytest.mark.parametrize(("estimate", "seconds", "alone", "crowd"), CASES)
def test_crowd_that_matches_the_estimate(
    estimate: Estimate, seconds: float, alone: int, crowd: int
) -> None:
    stats = stats_of(estimate, crowd_times(estimate))
    assert score_of(stats, seconds) == crowd


def test_slow_chess_time_in_a_crowd() -> None:
    stats = stats_of(CHESS, crowd_times(CHESS))
    assert score_of(stats, 120.0) == 82


@pytest.mark.parametrize("seconds", [0.1, 3600.0])
def test_scores_stay_between_60_and_160(seconds: float) -> None:
    for estimate in (MATH, CHESS, HANOI):
        for times in ([seconds], crowd_times(estimate)):
            score = score_of(stats_of(estimate, times), seconds)
            assert 60 <= score <= 160


def test_typical_seconds_of_the_first_math_player() -> None:
    assert typical_seconds(stats_of(MATH, [28.0])) == 43.1


def test_totals_give_the_same_average_and_spread_as_the_times() -> None:
    times = [12.0, 28.0, 45.0, 61.5, 200.0]
    logs = []
    for seconds in times:
        logs.append(math.log(seconds))
    mean = sum(logs) / len(logs)
    squares = 0.0
    for value in logs:
        squares += (value - mean) ** 2
    weight = 10 + len(times)
    average = (10 * math.log(MATH.seconds) + sum(logs)) / weight
    spread = math.sqrt((10 * MATH.spread**2 + squares) / weight)

    stats = stats_from_totals(MATH, totals_of(times))
    assert stats.average == pytest.approx(average, abs=1e-9)
    assert stats.spread == pytest.approx(spread, abs=1e-9)
