"""Saves finished games and compares them. It knows no game and takes every result on good faith."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend import scoring
from backend.fields import Day, GameId, PlayerId
from backend.store import Result, Store, StoreUnavailable, get_store

router = APIRouter()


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


StoreDependency = Annotated[Store, Depends(get_store)]


@router.post("/api/results")
def save_result(body: ResultIn, store: StoreDependency) -> DayOut:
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
def read_day(day: Day, player: PlayerId, store: StoreDependency) -> DayOut:
    """Return a day as this player sees it."""
    try:
        return day_for(store, day, player)
    except StoreUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


def day_for(store: Store, day: str, player: str) -> DayOut:
    """Work out every game's stats from its running totals. Scores move as people play."""
    day_games = store.day_games(day)
    names = []
    for day_game in day_games:
        names.append(day_game.game)
    mine = store.player_results(day, player, names)

    games = []
    for day_game in day_games:
        stats = scoring.stats_from_totals(day_game.estimate, day_game.totals)
        yours = None
        result = mine.get(day_game.game)
        if result is not None:
            yours = YourResult(
                seconds=result.seconds,
                solved=result.solved,
                penalty_seconds=result.penalty_seconds,
                score=scoring.score_of(stats, result.seconds),
            )
        games.append(
            GameStats(
                game=day_game.game,
                players=day_game.totals.players,
                typical_seconds=scoring.typical_seconds(stats),
                yours=yours,
            )
        )
    return DayOut(day=day, games=games)
