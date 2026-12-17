"""The iqmo backend. Vercel looks for the `app` name in this file."""

from fastapi import FastAPI

from backend.health import router as health_router

app = FastAPI(title="iqmo backend")
app.include_router(health_router)
