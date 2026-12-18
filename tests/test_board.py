"""Tests for the board router, with a store in memory and a board cache of its own. No network."""

from typing import Any

from fastapi.testclient import TestClient

from backend.board_cache import BoardCache
from backend.store import get_store
from main import app
from tests.memory_store import (
    DAY,
    GAMES,
    BrokenStore,
    MemoryStore,
    finish,
    player_id,
    same_time,
)

FAST = player_id(1)
SLOW = player_id(2)
MIDDLE = player_id(3)


def read(client: TestClient, player: str | None = None, games: list[str] | None = None) -> Any:
    params: dict[str, Any] = {"games": GAMES if games is None else games}
    if player is not None:
        params["player"] = player
    return client.get(f"/api/days/{DAY}/board", params=params)


def test_day_without_results_is_an_empty_board(
    memory: MemoryStore, cache: BoardCache, client: TestClient
) -> None:
    response = read(client, FAST)
    assert response.status_code == 200
    body = response.json()
    assert body["players"] == 0
    assert body["rows"] == []
    assert body["you"] is None


def test_three_finished_players_two_with_nicknames(
    memory: MemoryStore, cache: BoardCache, client: TestClient
) -> None:
    finish(memory, FAST, same_time(20.0), "Fast")
    finish(memory, SLOW, same_time(80.0), "Slow")
    finish(memory, MIDDLE, same_time(40.0))
    body = read(client, MIDDLE).json()
    assert body["players"] == 2
    ranks = []
    names = []
    for row in body["rows"]:
        ranks.append(row["rank"])
        names.append(row["nickname"])
    assert ranks == [1, 2]
    assert names == ["Fast", "Slow"]
    assert body["you"]["listed"] is False
    assert body["you"]["nickname"] is None
    assert body["you"]["rank"] == 2


def test_hundred_rows_and_the_last_player_ranks_101(
    memory: MemoryStore, cache: BoardCache, client: TestClient
) -> None:
    for number in range(101):
        finish(memory, player_id(number), same_time(20.0 + number), f"Player {number}")
    body = read(client, player_id(100)).json()
    assert body["players"] == 101
    assert len(body["rows"]) == 100
    assert body["you"]["rank"] == 101
    assert body["you"]["listed"] is True


def test_answer_never_contains_a_player_id(
    memory: MemoryStore, cache: BoardCache, client: TestClient
) -> None:
    finish(memory, FAST, same_time(20.0), "Fast")
    finish(memory, SLOW, same_time(80.0), "Slow")
    finish(memory, MIDDLE, same_time(40.0))
    for player in (FAST, MIDDLE):
        text = read(client, player).text
        for hidden in (FAST, SLOW, MIDDLE):
            assert hidden not in text


def test_bad_game_lists_answer_422(
    memory: MemoryStore, cache: BoardCache, client: TestClient
) -> None:
    assert client.get(f"/api/days/{DAY}/board").status_code == 422
    assert read(client, games=["math", "math"]).status_code == 422


def test_unreachable_store_answers_503(cache: BoardCache, client: TestClient) -> None:
    app.dependency_overrides[get_store] = BrokenStore
    try:
        assert read(client, FAST).status_code == 503
    finally:
        app.dependency_overrides.pop(get_store, None)


def test_game_without_totals_is_left_out_without_an_error(
    memory: MemoryStore, cache: BoardCache, client: TestClient
) -> None:
    finish(memory, FAST, same_time(20.0), "Fast")
    # Take away the totals of one game, as data from before the totals existed would.
    del memory.stored_totals[(DAY, "hanoi")]
    day = client.get(f"/api/days/{DAY}", params={"player": FAST})
    assert day.status_code == 200
    names = []
    for game in day.json()["games"]:
        names.append(game["game"])
    assert names == ["math", "chess"]

    board = read(client, FAST)
    assert board.status_code == 200
    assert board.json()["players"] == 0
    assert board.json()["rows"] == []
    assert board.json()["you"] is None
