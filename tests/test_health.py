"""Tests for the health check. No test uses the network except a dead local address."""

import re
import time

import pytest
from fastapi.testclient import TestClient

from backend import database
from main import app

client = TestClient(app)


def fake_ping(state: str):
    """Build a stand-in for the database ping that returns `state`."""

    def ping() -> str:
        return state

    return ping


def test_database_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(database, "ping_database", fake_ping("ok"))
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"status", "database", "python", "time"}
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert re.fullmatch(r"3\.\d+\.\d+.*", body["python"])
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z", body["time"])


@pytest.mark.parametrize("state", ["unreachable", "not_configured"])
def test_database_down(monkeypatch: pytest.MonkeyPatch, state: str) -> None:
    monkeypatch.setattr(database, "ping_database", fake_ping(state))
    response = client.get("/api/health")
    assert response.status_code == 503
    assert response.json()["database"] == state


@pytest.mark.parametrize("state", ["ok", "unreachable", "not_configured"])
def test_response_never_mentions_mongodb(monkeypatch: pytest.MonkeyPatch, state: str) -> None:
    monkeypatch.setattr(database, "ping_database", fake_ping(state))
    assert "mongodb" not in client.get("/api/health").text.lower()


def test_ping_not_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MONGODB_URI", raising=False)
    assert database.ping_database() == "not_configured"


def test_ping_unreachable_does_not_raise(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MONGODB_URI", "mongodb://127.0.0.1:9/?serverSelectionTimeoutMS=200")
    started = time.monotonic()
    assert database.ping_database() == "unreachable"
    assert time.monotonic() - started < 5
