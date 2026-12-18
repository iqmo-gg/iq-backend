"""A day's leaderboard. No answer here contains a player id."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from backend import scoring
from backend.board_cache import BoardCache, get_board_cache
from backend.fields import Day, GameId, PlayerId
from backend.players import tag_of
from backend.ranking import Row, row_for, standing
from backend.store import Store, StoreUnavailable, get_store

router = APIRouter()

MOST_GAMES = 12


class RowOut(BaseModel):
    """One listed player."""

    rank: int
    nickname: str
    tag: str
    iq: int
    scores: list[int]
    seconds: float
    you: bool


class YouOut(BaseModel):
    """The asking player, listed or not. When not listed, `rank` is where joining would put them."""

    rank: int
    listed: bool
    nickname: str | None
    tag: str
    iq: int
    scores: list[int]
    seconds: float


class BoardOut(BaseModel):
    """A day's board as one player sees it."""

    day: str
    games: list[str]
    players: int
    rows: list[RowOut]
    you: YouOut | None


StoreDependency = Annotated[Store, Depends(get_store)]
CacheDependency = Annotated[BoardCache, Depends(get_board_cache)]


@router.get("/api/days/{day}/board")
def read_board(
    day: Day,
    games: Annotated[list[GameId], Query()],
    store: StoreDependency,
    cache: CacheDependency,
    player: PlayerId | None = None,
) -> BoardOut:
    """Return the day's board for these games, with the asking player's own row up to date."""
    if not 1 <= len(games) <= MOST_GAMES or len(set(games)) != len(games):
        raise HTTPException(status_code=422, detail=f"List 1 to {MOST_GAMES} games, each once.")
    try:
        board = cache.board(store, day, tuple(games))
        mine = None
        listed = False
        if player is not None:
            stats = {}
            for day_game in store.day_games(day):
                stats[day_game.game] = scoring.stats_from_totals(day_game.estimate, day_game.totals)
            nickname = store.nickname(day, player)
            mine = row_for(player, nickname, games, store.player_results(day, player, games), stats)
            listed = mine is not None and nickname is not None
    except StoreUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    seen = standing(board, player, mine, listed)
    rows = []
    for place, row in enumerate(seen.rows):
        rows.append(
            RowOut(
                rank=place + 1,
                nickname=row.nickname or "",
                tag=tag_of(row.player),
                iq=row.iq,
                scores=list(row.scores),
                seconds=row.seconds,
                you=place == seen.place,
            )
        )
    you = None
    if mine is not None and seen.rank is not None:
        you = _you(mine, seen.rank, listed)
    return BoardOut(day=day, games=list(games), players=seen.players, rows=rows, you=you)


def _you(row: Row, rank: int, listed: bool) -> YouOut:
    return YouOut(
        rank=rank,
        listed=listed,
        nickname=row.nickname if listed else None,
        tag=tag_of(row.player),
        iq=row.iq,
        scores=list(row.scores),
        seconds=row.seconds,
    )
