"""Tests for the ranking functions. No database, no network."""

import math
from datetime import UTC, datetime, timedelta

import pytest

from backend.ranking import build_board
from backend.scoring import Stats, iq_of
from backend.store import Result

# A time of 0.1 or 0.2 seconds always scores the highest possible, so those players tie on IQ.
STATS = {
    "math": Stats(average=math.log(40), spread=0.5),
    "chess": Stats(average=math.log(40), spread=0.5),
}
START = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)


def result(player: str, game: str, seconds: float, minute: int) -> Result:
    """Build a result that was saved at a minute past noon."""
    return Result(
        day="2026-12-17",
        game=game,
        player=player,
        seconds=seconds,
        solved=True,
        penalty_seconds=0,
        saved_at=START + timedelta(minutes=minute),
    )


def test_order_is_iq_then_time_then_who_finished_first() -> None:
    results = [
        result("average", "math", 40.0, 0),
        result("slow-tie", "math", 0.2, 3),
        result("fastest", "math", 0.1, 4),
        result("early-tie", "math", 0.2, 2),
    ]
    nicknames = {
        "average": "A",
        "slow-tie": "B",
        "fastest": "C",
        "early-tie": "D",
    }
    board = build_board(["math"], results, STATS, nicknames)
    order = []
    for row in board.listed:
        order.append(row.player)
    assert order == ["fastest", "early-tie", "slow-tie", "average"]


def test_player_missing_a_listed_game_is_left_out() -> None:
    results = [
        result("whole", "math", 40.0, 0),
        result("whole", "chess", 40.0, 1),
        result("partial", "math", 40.0, 2),
    ]
    nicknames = {"whole": "A", "partial": "B"}
    board = build_board(["math", "chess"], results, STATS, nicknames)
    assert board.finished == 1
    assert list(board.places) == ["whole"]


@pytest.mark.parametrize(
    ("scores", "iq"),
    [([100, 101], 101), ([99, 100], 100), ([100, 100], 100), ([100, 101, 101], 101)],
)
def test_iq_rounds_a_half_up(scores: list[int], iq: int) -> None:
    assert iq_of(scores) == iq
