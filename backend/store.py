"""Where the current challenge is kept. Everything deletes itself after a while."""

import logging
import threading
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from pymongo import ASCENDING
from pymongo.client_session import ClientSession
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError, PyMongoError

from backend import config, database
from backend.scoring import Estimate, Totals

logger = logging.getLogger(__name__)

# Everything is deleted this long after it was first saved, so only the current challenge is kept.
# A day lasts up to 25 hours, and a run that crosses midnight counts for the earlier day.
# Changing this does not change an index that already exists: that needs MongoDB's `collMod`.
KEEP_SECONDS = 48 * 60 * 60


@dataclass(frozen=True)
class Result:
    """One finished game of one player on one day."""

    day: str
    game: str
    player: str
    seconds: float
    solved: bool
    penalty_seconds: float
    # When the store saved it. Set by the store, so a new result has none yet.
    saved_at: datetime | None = None


@dataclass(frozen=True)
class DayGame:
    """One game of one day: its estimate and the running totals of its times."""

    game: str
    estimate: Estimate
    totals: Totals


class StoreUnavailable(Exception):
    """The data can't be read or saved right now."""


class Store(Protocol):
    """What the routers need from a store. Every method may raise StoreUnavailable."""

    def save(self, result: Result, estimate: Estimate) -> None:
        """Save a result, and add it to its game's totals.

        The first result of a day and game also saves the estimate.
        A result that is already there changes nothing.
        """

    def day_games(self, day: str) -> list[DayGame]:
        """Return a day's games, in the order their first results arrived."""

    def player_results(self, day: str, player: str, games: Iterable[str]) -> dict[str, Result]:
        """Return one player's results for these games, by game."""

    def results(self, day: str) -> list[Result]:
        """Return every result of a day, in the order they arrived. Only a board build needs it."""

    def set_nickname(self, day: str, player: str, nickname: str) -> None:
        """Set a player's nickname for a day, replacing any earlier one."""

    def nickname(self, day: str, player: str) -> str | None:
        """Return a player's nickname for a day, or None."""

    def nicknames(self, day: str) -> dict[str, str]:
        """Return every nickname of a day, by player."""


class MongoStore:
    """Keeps the current challenge in MongoDB. The `_id` of a document is what makes it unique."""

    _index_lock = threading.Lock()
    _index_ready = False

    def save(self, result: Result, estimate: Estimate) -> None:
        """Save a result and add it to its game's totals, both or neither."""
        value = Totals().plus(result.seconds)
        now = datetime.now(UTC)

        def write(session: ClientSession) -> None:
            db = session.client[config.mongodb_db()]
            # Inserting first means a repeat fails here, before the totals change.
            db["results"].insert_one(
                {
                    "_id": f"{result.day}:{result.game}:{result.player}",
                    "day": result.day,
                    "game": result.game,
                    "player": result.player,
                    "seconds": result.seconds,
                    "solved": result.solved,
                    "penalty_seconds": result.penalty_seconds,
                    "created_at": now,
                },
                session=session,
            )
            db["day_games"].update_one(
                {"_id": f"{result.day}:{result.game}"},
                {
                    "$setOnInsert": {
                        "day": result.day,
                        "game": result.game,
                        "seconds": estimate.seconds,
                        "spread": estimate.spread,
                        "created_at": now,
                    },
                    "$inc": {
                        "players": value.players,
                        "sum_log": value.sum_log,
                        "sum_log_sq": value.sum_log_sq,
                    },
                },
                upsert=True,
                session=session,
            )

        try:
            db = self._database()
            with db.client.start_session() as session:
                session.with_transaction(write)
        except DuplicateKeyError:
            # The first result stands, which also makes a retry safe.
            pass
        except PyMongoError as error:
            raise _unavailable(error) from error

    def day_games(self, day: str) -> list[DayGame]:
        """Return a day's games, in the order their first results arrived."""
        found = []
        try:
            cursor = self._database()["day_games"].find({"day": day})
            for document in cursor.sort([("created_at", ASCENDING), ("_id", ASCENDING)]):
                found.append(
                    DayGame(
                        game=document["game"],
                        estimate=Estimate(seconds=document["seconds"], spread=document["spread"]),
                        totals=Totals(
                            players=document["players"],
                            sum_log=document["sum_log"],
                            sum_log_sq=document["sum_log_sq"],
                        ),
                    )
                )
        except PyMongoError as error:
            raise _unavailable(error) from error
        return found

    def player_results(self, day: str, player: str, games: Iterable[str]) -> dict[str, Result]:
        """Return one player's results for these games, by game."""
        ids = []
        for game in games:
            ids.append(f"{day}:{game}:{player}")
        found = {}
        try:
            for document in self._database()["results"].find({"_id": {"$in": ids}}):
                result = _result_from(document)
                found[result.game] = result
        except PyMongoError as error:
            raise _unavailable(error) from error
        return found

    def results(self, day: str) -> list[Result]:
        """Return every result of a day, in the order they arrived."""
        found = []
        try:
            cursor = self._database()["results"].find({"day": day})
            for document in cursor.sort([("created_at", ASCENDING), ("_id", ASCENDING)]):
                found.append(_result_from(document))
        except PyMongoError as error:
            raise _unavailable(error) from error
        return found

    def set_nickname(self, day: str, player: str, nickname: str) -> None:
        """Set a player's nickname for a day, replacing any earlier one."""
        now = datetime.now(UTC)
        try:
            self._database()["nicknames"].update_one(
                {"_id": f"{day}:{player}"},
                {
                    "$set": {"day": day, "player": player, "nickname": nickname, "updated_at": now},
                    "$setOnInsert": {"created_at": now},
                },
                upsert=True,
            )
        except PyMongoError as error:
            raise _unavailable(error) from error

    def nickname(self, day: str, player: str) -> str | None:
        """Return a player's nickname for a day, or None."""
        try:
            document = self._database()["nicknames"].find_one({"_id": f"{day}:{player}"})
        except PyMongoError as error:
            raise _unavailable(error) from error
        return None if document is None else document["nickname"]

    def nicknames(self, day: str) -> dict[str, str]:
        """Return every nickname of a day, by player."""
        found = {}
        try:
            for document in self._database()["nicknames"].find({"day": day}):
                found[document["player"]] = document["nickname"]
        except PyMongoError as error:
            raise _unavailable(error) from error
        return found

    def _database(self) -> Database:
        """Return the database, with its indexes in place."""
        uri = config.mongodb_uri()
        if uri is None:
            raise StoreUnavailable("The database is not set up.")
        db = database.get_client(uri)[config.mongodb_db()]
        with MongoStore._index_lock:
            if not MongoStore._index_ready:
                db["results"].create_index([("day", ASCENDING), ("game", ASCENDING)])
                db["day_games"].create_index([("day", ASCENDING)])
                db["nicknames"].create_index([("day", ASCENDING)])
                for collection in ("results", "day_games", "nicknames"):
                    db[collection].create_index(
                        [("created_at", ASCENDING)], expireAfterSeconds=KEEP_SECONDS
                    )
                MongoStore._index_ready = True
        return db


def get_store() -> Store:
    """Return the store to use. Tests replace this with one that lives in memory."""
    return MongoStore()


def _result_from(document: dict) -> Result:
    created_at = document.get("created_at")
    if created_at is not None and created_at.tzinfo is None:
        # MongoDB hands dates back without a time zone, and they are UTC.
        created_at = created_at.replace(tzinfo=UTC)
    return Result(
        day=document["day"],
        game=document["game"],
        player=document["player"],
        seconds=document["seconds"],
        solved=document["solved"],
        penalty_seconds=document["penalty_seconds"],
        saved_at=created_at,
    )


def _unavailable(error: PyMongoError) -> StoreUnavailable:
    # Log the class only, because the message can contain the address and password.
    logger.warning("Database call failed: %s", type(error).__name__)
    return StoreUnavailable("The database can't be reached.")
