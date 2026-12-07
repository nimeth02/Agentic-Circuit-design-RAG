# app/backend/main.py — FastAPI app: ingestion + retrieval APIs, and the UI
#
# Run from the repo root:
#     python -m app.backend            (http://127.0.0.1:8001, auto-reload;
#                                       set APP_PORT to use another port)
#
# UI at /, interactive API docs at /docs.

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.backend import run_history
from app.backend.routes import ingestion, rag, retrieval

FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"


@asynccontextmanager
async def lifespan(_: FastAPI):
    run_history.init()                         # the history of the agent's runs, before the first one
    yield


app = FastAPI(title="Agentic Hardware RAG", version="0.1.0", lifespan=lifespan)


@app.get("/api/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok", "mode": "dummy"}


app.include_router(ingestion.router)
app.include_router(retrieval.router)
app.include_router(rag.router)

class PageFiles(StaticFiles):
    """The UI's files, sent so that the browser asks each time whether they changed.

    Without this a browser may keep an older app.js for hours, and that script does not know
    the steps added to the agent since: the trace of a new run then fails to open.
    """

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"      # kept by the browser, but checked with the server before each use
        return response


# Mounted last so it never shadows the /api routes.
app.mount("/", PageFiles(directory=FRONTEND_DIR, html=True), name="frontend")
