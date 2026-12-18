"""Fill a test day with made-up players, to see how the backend copes with a busy day.

Run it from the repo with the database settings of `.env`, and a test database name:

    MONGODB_DB=iqmo_dev .venv/bin/python scripts/seed_day.py 2026-12-05 10000

It writes straight to the database, results, totals and nicknames, the way the backend stores them.
Everything it writes deletes itself after 48 hours, like the rest.
"""

import math
import os
import random
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import config, database
from backend.scoring import Totals
from backend.store import MongoStore

# Each game's estimate, and the limit an unsolved game counts as.
GAMES = {
    "math": (45.0, 0.35, 150.0),
    "chess": (40.0, 0.90, 120.0),
    "hanoi": (45.0, 0.50, 120.0),
}
BATCH = 5000


def main() -> None:
    """Seed one day with the given number of players."""
    if len(sys.argv) != 3:
        sys.exit("Usage: seed_day.py <day> <players>")
    day, count = sys.argv[1], int(sys.argv[2])
    name = os.environ.get("MONGODB_DB", "")
    if name in ("", "iqmo"):
        sys.exit("Set MONGODB_DB to a test database, never the live one.")
    uri = config.mongodb_uri()
    if uri is None:
        sys.exit("MONGODB_URI is not set.")

    MongoStore()._database()  # Creates the indexes, including the ones that delete old data.
    db = database.get_client(uri)[name]
    rng = random.Random(day)
    start = datetime.now(UTC)
    totals = dict.fromkeys(GAMES, Totals())
    results = []
    nicknames = []
    for index in range(count):
        player = f"p_seed{index:012d}"
        saved_at = start + timedelta(milliseconds=index)
        for game, (estimate, spread, limit) in GAMES.items():
            seconds = round(min(limit, max(0.1, estimate * math.exp(rng.gauss(0, spread)))), 2)
            totals[game] = totals[game].plus(seconds)
            results.append(
                {
                    "_id": f"{day}:{game}:{player}",
                    "day": day,
                    "game": game,
                    "player": player,
                    "seconds": seconds,
                    "solved": seconds < limit,
                    "penalty_seconds": 0,
                    "created_at": saved_at,
                }
            )
        if index % 5 != 4:
            nicknames.append(
                {
                    "_id": f"{day}:{player}",
                    "day": day,
                    "player": player,
                    "nickname": f"Seed {index}",
                    "created_at": saved_at,
                    "updated_at": saved_at,
                }
            )

    for first in range(0, len(results), BATCH):
        db["results"].insert_many(results[first : first + BATCH], ordered=False)
    for first in range(0, len(nicknames), BATCH):
        db["nicknames"].insert_many(nicknames[first : first + BATCH], ordered=False)
    for game, (estimate, spread, _limit) in GAMES.items():
        db["day_games"].insert_one(
            {
                "_id": f"{day}:{game}",
                "day": day,
                "game": game,
                "seconds": estimate,
                "spread": spread,
                "players": totals[game].players,
                "sum_log": totals[game].sum_log,
                "sum_log_sq": totals[game].sum_log_sq,
                "created_at": start,
            }
        )
    print(f"Seeded {day}: {count} players, {len(nicknames)} with a nickname.")


if __name__ == "__main__":
    main()
