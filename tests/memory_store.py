"""A store that lives in memory, and a clock a test controls, for the router tests."""

from collections.abc import Iterable
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from backend.scoring import Estimate, Totals
from backend.store import DayGame, Result, StoreUnavailable

DAY = "2026-12-17"
GAMES = ["math", "chess", "hanoi"]
ESTIMATE = Estimate(seconds=45, spread=0.5)

_START = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)


def player_id(number: int) -> str:
    """Return a valid player id for a number."""
    return f"player-{number:05d}"


class MemoryStore:
    """Follows the Store protocol. The first result and the first estimate stand."""

    def __init__(self) -> None:
        self.saved: list[Result] = []
        self.stored_estimates: dict[tuple[str, str], Estimate] = {}
        self.stored_totals: dict[tuple[str, str], Totals] = {}
        self.stored_nicknames: dict[tuple[str, str], str] = {}
        self.results_calls = 0
        self._by_key: dict[tuple[str, str, str], Result] = {}

    def save(self, result: Result, estimate: Estimate) -> None:
        key = (result.day, result.game, result.player)
        if key in self._by_key:
            return
        # Every result is saved a second after the one before it.
        saved_at = _START + timedelta(seconds=len(self.saved))
        kept = replace(result, saved_at=saved_at)
        self._by_key[key] = kept
        self.saved.append(kept)
        game_key = (result.day, result.game)
        self.stored_estimates.setdefault(game_key, estimate)
        totals = self.stored_totals.get(game_key, Totals())
        self.stored_totals[game_key] = totals.plus(result.seconds)

    def day_games(self, day: str) -> list[DayGame]:
        found = []
        for (found_day, game), totals in self.stored_totals.items():
            if found_day == day:
                estimate = self.stored_estimates[(day, game)]
                found.append(DayGame(game=game, estimate=estimate, totals=totals))
        return found

    def player_results(self, day: str, player: str, games: Iterable[str]) -> dict[str, Result]:
        found = {}
        for game in games:
            result = self._by_key.get((day, game, player))
            if result is not None:
                found[game] = result
        return found

    def results(self, day: str) -> list[Result]:
        self.results_calls += 1
        return [result for result in self.saved if result.day == day]

    def set_nickname(self, day: str, player: str, nickname: str) -> None:
        self.stored_nicknames[(day, player)] = nickname

    def nickname(self, day: str, player: str) -> str | None:
        return self.stored_nicknames.get((day, player))

    def nicknames(self, day: str) -> dict[str, str]:
        found = {}
        for (found_day, player), nickname in self.stored_nicknames.items():
            if found_day == day:
                found[player] = nickname
        return found


class BrokenStore:
    """A store whose database can't be reached."""

    def save(self, result: Result, estimate: Estimate) -> None:
        raise StoreUnavailable("down")

    def day_games(self, day: str) -> list[DayGame]:
        raise StoreUnavailable("down")

    def player_results(self, day: str, player: str, games: Iterable[str]) -> dict[str, Result]:
        raise StoreUnavailable("down")

    def results(self, day: str) -> list[Result]:
        raise StoreUnavailable("down")

    def set_nickname(self, day: str, player: str, nickname: str) -> None:
        raise StoreUnavailable("down")

    def nickname(self, day: str, player: str) -> str | None:
        raise StoreUnavailable("down")

    def nicknames(self, day: str) -> dict[str, str]:
        raise StoreUnavailable("down")


class FakeClock:
    """A clock that only moves when the test says so."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def finish(
    store: MemoryStore, player: str, times: dict[str, float], nickname: str | None = None
) -> None:
    """Save a player's time for each game given, and a nickname if there is one."""
    for game, seconds in times.items():
        result = Result(
            day=DAY,
            game=game,
            player=player,
            seconds=seconds,
            solved=True,
            penalty_seconds=0,
        )
        store.save(result, ESTIMATE)
    if nickname is not None:
        store.set_nickname(DAY, player, nickname)


def same_time(seconds: float) -> dict[str, float]:
    """Return the same time for every game."""
    times = {}
    for game in GAMES:
        times[game] = seconds
    return times
