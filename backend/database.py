"""The MongoDB connection. One client is shared by the whole process."""

import logging
import threading

import certifi
from pymongo import MongoClient

from backend import config

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_client: MongoClient | None = None
_client_uri: str | None = None


def get_client(uri: str) -> MongoClient:
    """Return the shared client, creating it on first use."""
    global _client, _client_uri
    with _lock:
        if _client is None or _client_uri != uri:
            if _client is not None:
                _client.close()
            _client = MongoClient(
                uri,
                serverSelectionTimeoutMS=3000,
                tlsCAFile=certifi.where(),
            )
            _client_uri = uri
        return _client


def ping_database() -> str:
    """Ping the database and return "ok", "unreachable" or "not_configured". Never raises."""
    uri = config.mongodb_uri()
    if uri is None:
        return "not_configured"
    try:
        get_client(uri)[config.mongodb_db()].command("ping")
    except Exception as error:  # noqa: BLE001 - this must never raise
        # Log the class only, because the message can contain the address and password.
        logger.warning("Database ping failed: %s", type(error).__name__)
        return "unreachable"
    return "ok"
