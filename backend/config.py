"""Settings read from the environment. This is the only place that reads it."""

import os


def mongodb_uri() -> str | None:
    """Return the database address, or None when it is not set."""
    value = os.environ.get("MONGODB_URI")
    if value is None or value.strip() == "":
        return None
    return value


def mongodb_db() -> str:
    """Return the database name."""
    return os.environ.get("MONGODB_DB", "iqmo")
