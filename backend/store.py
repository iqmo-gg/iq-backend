"""Where finished games are kept."""

import logging
import threading
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from pymongo import ASCENDING
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError, PyMongoError

from backend import config, database
from backend.scoring import Estimate

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Result:
    """One finished game of one player on one day."""

    day: str
    game: str
    player: str
    seconds: float
    solved: bool
    penalty_seconds: float


class StoreUnavailable(Exception):
    """The results can't be read or saved right now."""


class ResultStore(Protocol):
    """What the results router needs from a store. Both methods may raise StoreUnavailable."""

    def save(self, result: Result, estimate: Estimate) -> None:
        """Save a result and its puzzle's estimate. Whatever is already there stays as it is."""

    def results(self, day: str) -> list[Result]:
        """Return every result of a day, in the order they arrived."""

    def estimates(self, day: str, games: Iterable[str]) -> dict[str, Estimate]:
        """Return the stored estimates of these games on a day."""


class MongoResultStore:
    """Keeps results in MongoDB. The `_id` of a document is what makes it unique."""

    _index_lock = threading.Lock()
    _index_ready = False

    def save(self, result: Result, estimate: Estimate) -> None:
        """Save a result and its puzzle's estimate. Whatever is already there stays as it is."""
        try:
            db = self._database()
            # The estimate goes first, so a stored result always has one.
            self._insert_once(
                db,
                "estimates",
                {
                    "_id": f"{result.day}:{result.game}",
                    "seconds": estimate.seconds,
                    "spread": estimate.spread,
                },
            )
            self._insert_once(
                db,
                "results",
                {
                    "_id": f"{result.day}:{result.game}:{result.player}",
                    "day": result.day,
                    "game": result.game,
                    "player": result.player,
                    "seconds": result.seconds,
                    "solved": result.solved,
                    "penalty_seconds": result.penalty_seconds,
                    "created_at": datetime.now(UTC),
                },
            )
        except PyMongoError as error:
            raise _unavailable(error) from error

    def results(self, day: str) -> list[Result]:
        """Return every result of a day, in the order they arrived."""
        found = []
        try:
            cursor = self._database()["results"].find({"day": day})
            for document in cursor.sort([("created_at", ASCENDING), ("_id", ASCENDING)]):
                found.append(
                    Result(
                        day=document["day"],
                        game=document["game"],
                        player=document["player"],
                        seconds=document["seconds"],
                        solved=document["solved"],
                        penalty_seconds=document["penalty_seconds"],
                    )
                )
        except PyMongoError as error:
            raise _unavailable(error) from error
        return found

    def estimates(self, day: str, games: Iterable[str]) -> dict[str, Estimate]:
        """Return the stored estimates of these games on a day."""
        game_by_id = {f"{day}:{game}": game for game in games}
        found = {}
        try:
            for document in self._database()["estimates"].find({"_id": {"$in": list(game_by_id)}}):
                found[game_by_id[document["_id"]]] = Estimate(
                    seconds=document["seconds"], spread=document["spread"]
                )
        except PyMongoError as error:
            raise _unavailable(error) from error
        return found

    def _database(self) -> Database:
        """Return the database, with its index in place."""
        uri = config.mongodb_uri()
        if uri is None:
            raise StoreUnavailable("The database is not set up.")
        db = database.get_client(uri)[config.mongodb_db()]
        with MongoResultStore._index_lock:
            if not MongoResultStore._index_ready:
                db["results"].create_index([("day", ASCENDING), ("game", ASCENDING)])
                MongoResultStore._index_ready = True
        return db

    @staticmethod
    def _insert_once(db: Database, collection: str, document: dict) -> None:
        """Insert a document, unless one with the same `_id` is already there."""
        try:
            db[collection].insert_one(document)
        except DuplicateKeyError:
            # The first one stands, which also makes a retry safe.
            pass


def _unavailable(error: PyMongoError) -> StoreUnavailable:
    # Log the class only, because the message can contain the address and password.
    logger.warning("Database call failed: %s", type(error).__name__)
    return StoreUnavailable("The database can't be reached.")
