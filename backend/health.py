"""The health check, used to see that the backend and the database work."""

import platform
from datetime import UTC, datetime

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from backend import database

router = APIRouter()


@router.get("/api/health")
def health() -> JSONResponse:
    """Report the state of the backend and the database."""
    state = database.ping_database()
    body = {
        "status": "ok",
        "database": state,
        "python": platform.python_version(),
        "time": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
    }
    return JSONResponse(body, status_code=200 if state == "ok" else 503)
