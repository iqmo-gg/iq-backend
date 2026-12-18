"""Saves finished games and compares them. It knows no game and takes every result on good faith."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from backend import scoring
from backend.store import MongoResultStore, Result, ResultStore, StoreUnavailable

router = APIRouter()


def _real_date(value: str) -> str:
    """Refuse days that look right but don't exist, such as 2026-02-30."""
    date.fromisoformat(value)
    return value


Day = Annotated[
    str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"), AfterValidator(_real_date)
]
GameId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9-]{0,29}$")]
PlayerId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{8,64}$")]


class EstimateIn(BaseModel):
    """How long the game expects its puzzle to take."""

    seconds: float = Field(gt=0, le=3600)
    spread: float = Field(ge=0.05, le=3)


class ResultIn(BaseModel):
    """One finished game, as the browser reports it."""

    day: Day
    game: GameId
    player: PlayerId
    seconds: float = Field(ge=0.1, le=3600)
    solved: bool
    penalty_seconds: float = Field(ge=0, le=3600)
    estimate: EstimateIn


class YourResult(BaseModel):
    """The player's own result, with its score at this moment."""

    seconds: float
    solved: bool
    penalty_seconds: float
    score: int


class GameStats(BaseModel):
    """One game of the day: how everyone did, and how this player did."""

    game: str
    players: int
    typical_seconds: float
    yours: YourResult | None


class DayOut(BaseModel):
    """A day as one player sees it."""

    day: str
    games: list[GameStats]


def get_store() -> ResultStore:
    """Return the store to use. Tests replace this with one that lives in memory."""
    return MongoResultStore()


Store = Annotated[ResultStore, Depends(get_store)]


@router.post("/api/results")
def save_result(body: ResultIn, store: Store) -> DayOut:
    """Save one finished game. The first result of a day, game and player stands."""
    result = Result(
        day=body.day,
        game=body.game,
        player=body.player,
        seconds=body.seconds,
        solved=body.solved,
        penalty_seconds=body.penalty_seconds,
    )
    estimate = scoring.Estimate(seconds=body.estimate.seconds, spread=body.estimate.spread)
    try:
        store.save(result, estimate)
        return day_for(store, body.day, body.player)
    except StoreUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@router.get("/api/days/{day}")
def read_day(day: Day, player: PlayerId, store: Store) -> DayOut:
    """Return a day as this player sees it."""
    try:
        return day_for(store, day, player)
    except StoreUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


def day_for(store: ResultStore, day: str, player: str) -> DayOut:
    """Work out every game's stats from the day's results. Scores move as people play."""
    by_game: dict[str, list[Result]] = {}
    for result in store.results(day):
        by_game.setdefault(result.game, []).append(result)
    estimates = store.estimates(day, by_game)

    games = []
    for game, results in by_game.items():
        stats = scoring.stats_of(estimates[game], [result.seconds for result in results])
        yours = None
        for result in results:
            if result.player == player:
                yours = YourResult(
                    seconds=result.seconds,
                    solved=result.solved,
                    penalty_seconds=result.penalty_seconds,
                    score=scoring.score_of(stats, result.seconds),
                )
        games.append(
            GameStats(
                game=game,
                players=len(results),
                typical_seconds=scoring.typical_seconds(stats),
                yours=yours,
            )
        )
    return DayOut(day=day, games=games)
