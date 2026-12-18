"""Built boards, kept for a moment, so a busy day does not rebuild its board on every read."""

import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass

from backend import scoring
from backend.ranking import Board, build_board
from backend.store import Store

# How many boards to keep, as each day and list of games has its own.
KEPT_BOARDS = 8


def reuse_seconds(finished: int) -> float:
    """How long a board is reused: 2 seconds for up to 200 players, 100 seconds for 10,000."""
    return max(2.0, finished / 100)


@dataclass(frozen=True)
class _Kept:
    built_at: float
    board: Board


class BoardCache:
    """Keeps the latest boards in this process's memory, and builds one at a time."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._kept: OrderedDict[tuple[str, tuple[str, ...]], _Kept] = OrderedDict()
        self._lock = threading.Lock()
        self._build_lock = threading.Lock()

    def board(self, store: Store, day: str, games: tuple[str, ...]) -> Board:
        """Return the day's board for these games, building it when the kept one is too old."""
        key = (day, games)
        kept = self._fresh(key)
        if kept is not None:
            return kept
        with self._build_lock:
            # Another request may have built it while this one waited.
            kept = self._fresh(key)
            if kept is not None:
                return kept
            built_at = self._clock()
            board = _build(store, day, games)
            with self._lock:
                self._kept[key] = _Kept(built_at=built_at, board=board)
                self._kept.move_to_end(key)
                while len(self._kept) > KEPT_BOARDS:
                    self._kept.popitem(last=False)
            return board

    def _fresh(self, key: tuple[str, tuple[str, ...]]) -> Board | None:
        with self._lock:
            kept = self._kept.get(key)
            if kept is None:
                return None
            if self._clock() - kept.built_at >= reuse_seconds(kept.board.finished):
                return None
            self._kept.move_to_end(key)
            return kept.board


def _build(store: Store, day: str, games: tuple[str, ...]) -> Board:
    stats = {}
    for day_game in store.day_games(day):
        stats[day_game.game] = scoring.stats_from_totals(day_game.estimate, day_game.totals)
    for game in games:
        if game not in stats:
            # Nobody can have finished a game that has no results.
            return Board()
    return build_board(games, store.results(day), stats, store.nicknames(day))


_cache = BoardCache()


def get_board_cache() -> BoardCache:
    """Return the boards of this process. Tests replace this with one that has its own clock."""
    return _cache
