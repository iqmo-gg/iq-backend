"""Tests for the results router, with a store that lives in memory. No network."""

from collections.abc import Iterable, Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.results import get_store
from backend.scoring import Estimate
from backend.store import Result, StoreUnavailable
from main import app

DAY = "2026-12-17"
ALEX = "p_3f9c2a7e41d0"
SAM = "p_8b21d4c6e9a7"


class MemoryStore:
    """A store in memory. The first result and the first estimate stand."""

    def __init__(self) -> None:
        self.saved: list[Result] = []
        self.stored_estimates: dict[tuple[str, str], Estimate] = {}

    def save(self, result: Result, estimate: Estimate) -> None:
        self.stored_estimates.setdefault((result.day, result.game), estimate)
        for old in self.saved:
            if (old.day, old.game, old.player) == (result.day, result.game, result.player):
                return
        self.saved.append(result)

    def results(self, day: str) -> list[Result]:
        return [result for result in self.saved if result.day == day]

    def estimates(self, day: str, games: Iterable[str]) -> dict[str, Estimate]:
        return {game: self.stored_estimates[(day, game)] for game in games}


class BrokenStore:
    """A store whose database can't be reached."""

    def save(self, result: Result, estimate: Estimate) -> None:
        raise StoreUnavailable("down")

    def results(self, day: str) -> list[Result]:
        raise StoreUnavailable("down")

    def estimates(self, day: str, games: Iterable[str]) -> dict[str, Estimate]:
        raise StoreUnavailable("down")


@pytest.fixture
def memory() -> Iterator[MemoryStore]:
    """Use a store in memory for one test, then put the real one back."""
    store = MemoryStore()
    app.dependency_overrides[get_store] = lambda: store
    yield store
    app.dependency_overrides.pop(get_store, None)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def body(player: str = ALEX, seconds: float = 28.0, estimate_seconds: float = 45) -> dict[str, Any]:
    """Build a valid POST body for the math game."""
    return {
        "day": DAY,
        "game": "math",
        "player": player,
        "seconds": seconds,
        "solved": True,
        "penalty_seconds": 0,
        "estimate": {"seconds": estimate_seconds, "spread": 0.35},
    }


def test_first_post_scores_the_player(memory: MemoryStore, client: TestClient) -> None:
    response = client.post("/api/results", json=body())
    assert response.status_code == 200
    game = response.json()["games"][0]
    assert game["game"] == "math"
    assert game["players"] == 1
    assert game["typical_seconds"] == 43.1
    assert game["yours"] == {"seconds": 28.0, "solved": True, "penalty_seconds": 0, "score": 119}


def test_same_post_again_keeps_the_first_time(memory: MemoryStore, client: TestClient) -> None:
    client.post("/api/results", json=body(seconds=28.0))
    response = client.post("/api/results", json=body(seconds=10.0))
    assert response.status_code == 200
    game = response.json()["games"][0]
    assert game["players"] == 1
    assert game["yours"]["seconds"] == 28.0


def test_second_player_changes_the_first_score(memory: MemoryStore, client: TestClient) -> None:
    first = client.post("/api/results", json=body(ALEX, 28.0)).json()
    second = client.post("/api/results", json=body(SAM, 200.0))
    assert second.json()["games"][0]["players"] == 2

    again = client.get(f"/api/days/{DAY}", params={"player": ALEX}).json()
    old_score = first["games"][0]["yours"]["score"]
    assert again["games"][0]["players"] == 2
    assert again["games"][0]["yours"]["score"] != old_score


def test_later_estimate_does_not_replace_the_first(memory: MemoryStore, client: TestClient) -> None:
    client.post("/api/results", json=body(ALEX, 28.0, estimate_seconds=45))
    client.post("/api/results", json=body(SAM, 60.0, estimate_seconds=500))
    assert memory.stored_estimates[(DAY, "math")] == Estimate(seconds=45, spread=0.35)


def test_player_with_no_results_sees_the_games(memory: MemoryStore, client: TestClient) -> None:
    client.post("/api/results", json=body(ALEX))
    response = client.get(f"/api/days/{DAY}", params={"player": SAM})
    assert response.status_code == 200
    games = response.json()["games"]
    assert len(games) == 1
    assert games[0]["players"] == 1
    assert games[0]["yours"] is None


@pytest.mark.parametrize(
    ("field", "value"),
    [("day", "17-12-2026"), ("game", "Math"), ("seconds", 0)],
)
def test_bad_input_answers_422(
    memory: MemoryStore, client: TestClient, field: str, value: Any
) -> None:
    bad = body()
    bad[field] = value
    assert client.post("/api/results", json=bad).status_code == 422


def test_unreachable_store_answers_503(client: TestClient) -> None:
    app.dependency_overrides[get_store] = BrokenStore
    try:
        assert client.post("/api/results", json=body()).status_code == 503
        assert client.get(f"/api/days/{DAY}", params={"player": ALEX}).status_code == 503
    finally:
        app.dependency_overrides.pop(get_store, None)
