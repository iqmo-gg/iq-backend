"""Tests for when the board is rebuilt, with a clock the test controls. No network."""

from typing import Any

from fastapi.testclient import TestClient

from backend.board_cache import BoardCache
from tests.memory_store import DAY, FakeClock, MemoryStore, finish, player_id, same_time

FAST = player_id(1)
SLOW = player_id(2)
MIDDLE = player_id(3)


def read(client: TestClient, player: str | None = None) -> Any:
    params: dict[str, Any] = {"games": ["math"]}
    if player is not None:
        params["player"] = player
    return client.get(f"/api/days/{DAY}/board", params=params)


def two_players(memory: MemoryStore) -> None:
    finish(memory, FAST, {"math": 20.0}, "Fast")
    finish(memory, SLOW, {"math": 80.0}, "Slow")


def test_two_reads_within_two_seconds_build_once(
    memory: MemoryStore, cache: BoardCache, clock: FakeClock, client: TestClient
) -> None:
    two_players(memory)
    read(client)
    clock.advance(1.9)
    read(client)
    assert memory.results_calls == 1


def test_read_after_two_seconds_builds_again(
    memory: MemoryStore, cache: BoardCache, clock: FakeClock, client: TestClient
) -> None:
    two_players(memory)
    read(client)
    clock.advance(2.1)
    read(client)
    assert memory.results_calls == 2


def test_thousand_players_reuse_the_board_for_ten_seconds(
    memory: MemoryStore, cache: BoardCache, clock: FakeClock, client: TestClient
) -> None:
    for number in range(1000):
        finish(memory, player_id(number), {"math": 20.0 + number / 100})
    read(client)
    clock.advance(9.0)
    read(client)
    assert memory.results_calls == 1
    clock.advance(1.5)
    read(client)
    assert memory.results_calls == 2


def test_player_who_finished_after_the_build_gets_a_row_and_rank(
    memory: MemoryStore, cache: BoardCache, clock: FakeClock, client: TestClient
) -> None:
    two_players(memory)
    read(client)
    finish(memory, MIDDLE, {"math": 40.0})
    clock.advance(1.0)
    body = read(client, MIDDLE).json()
    assert memory.results_calls == 1
    assert body["you"]["rank"] == 2
    assert body["you"]["listed"] is False
    assert len(body["you"]["scores"]) == 1


def test_player_who_joined_after_the_build_is_in_the_rows(
    memory: MemoryStore, cache: BoardCache, clock: FakeClock, client: TestClient
) -> None:
    two_players(memory)
    finish(memory, MIDDLE, same_time(40.0))
    read(client)
    memory.set_nickname(DAY, MIDDLE, "Middle")
    clock.advance(1.0)
    body = read(client, MIDDLE).json()
    assert memory.results_calls == 1
    assert body["players"] == 3
    ranks = []
    names = []
    for row in body["rows"]:
        ranks.append(row["rank"])
        names.append(row["nickname"])
    assert ranks == [1, 2, 3]
    assert names == ["Fast", "Middle", "Slow"]
    assert body["rows"][1]["you"] is True
    assert body["you"]["rank"] == 2
    assert body["you"]["listed"] is True
