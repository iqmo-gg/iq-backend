"""Who is on a day's board, and in what order. Plain functions, with no database."""

from bisect import bisect_left
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

from backend import scoring
from backend.store import Result

# How many rows a board answer lists.
BOARD_ROWS = 100

# Results saved before stores recorded the time count as the earliest.
_LONG_AGO = datetime(2000, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class Row:
    """A player who finished every listed game."""

    player: str
    nickname: str | None
    iq: int
    scores: tuple[int, ...]
    seconds: float
    # When their last listed result was saved, which breaks a tie on IQ and time.
    finished_at: datetime


SortKey = tuple[int, float, datetime, str]


def sort_key(row: Row) -> SortKey:
    """Higher IQ first, then the lower total time, then who finished first."""
    # The player id only makes the order fixed when everything else is equal.
    return (-row.iq, row.seconds, row.finished_at, row.player)


def row_for(
    player: str,
    nickname: str | None,
    games: Sequence[str],
    results: Mapping[str, Result],
    stats: Mapping[str, scoring.Stats],
) -> Row | None:
    """Work out a player's row, or None when they have not finished every listed game."""
    scores = []
    total = 0.0
    finished_at = _LONG_AGO
    for game in games:
        result = results.get(game)
        game_stats = stats.get(game)
        if result is None or game_stats is None:
            return None
        scores.append(scoring.score_of(game_stats, result.seconds))
        total += result.seconds
        if result.saved_at is not None and result.saved_at > finished_at:
            finished_at = result.saved_at
    return Row(
        player=player,
        nickname=nickname,
        iq=scoring.iq_of(scores),
        scores=tuple(scores),
        seconds=round(total, 2),
        finished_at=finished_at,
    )


@dataclass
class Board:
    """A day's board as it stood when it was built."""

    # Every player who finished, with a nickname or not.
    finished: int = 0
    # The players with a nickname, in order.
    listed: list[Row] = field(default_factory=list)
    keys: list[SortKey] = field(default_factory=list)
    # Where each listed player stands in `listed`.
    places: dict[str, int] = field(default_factory=dict)


def build_board(
    games: Sequence[str],
    results: Iterable[Result],
    stats: Mapping[str, scoring.Stats],
    nicknames: Mapping[str, str],
) -> Board:
    """Rank every player who finished the listed games."""
    wanted = set(games)
    by_player: dict[str, dict[str, Result]] = {}
    for result in results:
        if result.game in wanted:
            by_player.setdefault(result.player, {})[result.game] = result

    finished = 0
    listed = []
    for player, player_results in by_player.items():
        nickname = nicknames.get(player)
        row = row_for(player, nickname, games, player_results, stats)
        if row is None:
            continue
        finished += 1
        if nickname is not None:
            listed.append(row)
    listed.sort(key=sort_key)

    board = Board(finished=finished, listed=listed)
    for place, row in enumerate(listed):
        board.keys.append(sort_key(row))
        board.places[row.player] = place
    return board


@dataclass(frozen=True)
class Standing:
    """A board as one player sees it."""

    # How many players are listed.
    players: int
    # The first rows, in order, so a row's rank is its place plus one.
    rows: list[Row]
    # The asking player's rank, or the rank they would get by joining. None when they have not finished.
    rank: int | None
    # Where the asking player's own row is in `rows`, or None.
    place: int | None


def standing(
    board: Board,
    player: str | None,
    mine: Row | None,
    listed: bool,
    limit: int = BOARD_ROWS,
) -> Standing:
    """Put the asking player's current row into a board that may be a little old."""
    others = []
    for row in board.listed:
        if len(others) == limit:
            break
        if row.player != player:
            others.append(row)
    players = len(board.listed)
    if player is not None and player in board.places:
        players -= 1
    if mine is None:
        return Standing(players=players, rows=others, rank=None, place=None)

    ahead = bisect_left(board.keys, sort_key(mine))
    old = board.places.get(mine.player)
    if old is not None and old < ahead:
        # Their own older row is ahead of their current one, and it is not someone else.
        ahead -= 1
    if not listed:
        return Standing(players=players, rows=others, rank=ahead + 1, place=None)

    players += 1
    if ahead >= limit:
        return Standing(players=players, rows=others, rank=ahead + 1, place=None)
    rows = others[:ahead] + [mine] + others[ahead:]
    return Standing(players=players, rows=rows[:limit], rank=ahead + 1, place=ahead)
