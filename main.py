"""The iqmo backend. Vercel looks for the `app` name in this file."""

from fastapi import FastAPI

from backend.board import router as board_router
from backend.health import router as health_router
from backend.players import router as players_router
from backend.results import router as results_router

app = FastAPI(title="iqmo backend")
app.include_router(health_router)
app.include_router(results_router)
app.include_router(players_router)
app.include_router(board_router)
