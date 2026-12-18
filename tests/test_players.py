"""Tests for the nickname router, with a store that lives in memory. No network."""

import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.memory_store import DAY, MemoryStore, player_id

ALEX = player_id(1)
SAM = player_id(2)


def put(client: TestClient, nickname: Any, player: str = ALEX, day: str = DAY) -> Any:
    return client.put(f"/api/days/{day}/players/{player}", json={"nickname": nickname})


def test_put_cleans_the_nickname_and_answers_with_a_tag(
    memory: MemoryStore, client: TestClient
) -> None:
    response = put(client, "  Alex   B ")
    assert response.status_code == 200
    body = response.json()
    assert body["nickname"] == "Alex B"
    assert re.fullmatch(r"[0-9]{4}", body["tag"])
    assert memory.nickname(DAY, ALEX) == "Alex B"


def test_same_player_always_gets_the_same_tag(memory: MemoryStore, client: TestClient) -> None:
    first = put(client, "Alex").json()["tag"]
    again = put(client, "Alex Two").json()["tag"]
    other_day = put(client, "Alex", day="2026-12-18").json()["tag"]
    assert first == again == other_day


def test_second_put_replaces_the_nickname(memory: MemoryStore, client: TestClient) -> None:
    put(client, "Alex")
    put(client, "Sam", player=SAM)
    put(client, "Alexander")
    assert memory.nickname(DAY, ALEX) == "Alexander"
    assert memory.nickname(DAY, SAM) == "Sam"


@pytest.mark.parametrize("nickname", ["", "   ", "a" * 21, "bad\x07name"])
def test_bad_nickname_answers_422(memory: MemoryStore, client: TestClient, nickname: str) -> None:
    assert put(client, nickname).status_code == 422
    assert memory.nickname(DAY, ALEX) is None
