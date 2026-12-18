"""Fixtures shared by the router tests. Each one removes what it swapped in."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from backend.board_cache import BoardCache, get_board_cache
from backend.store import get_store
from main import app
from tests.memory_store import FakeClock, MemoryStore


@pytest.fixture
def memory() -> Iterator[MemoryStore]:
    """Use a store in memory for one test, then put the real one back."""
    store = MemoryStore()
    app.dependency_overrides[get_store] = lambda: store
    yield store
    app.dependency_overrides.pop(get_store, None)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def cache(clock: FakeClock) -> Iterator[BoardCache]:
    """Use a fresh board cache with the test's clock, then put the real one back."""
    fresh = BoardCache(clock)
    app.dependency_overrides[get_board_cache] = lambda: fresh
    yield fresh
    app.dependency_overrides.pop(get_board_cache, None)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)
