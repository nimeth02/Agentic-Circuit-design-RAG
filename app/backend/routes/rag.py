# app/backend/routes/rag.py — the agentic RAG graph over the fpga_knowledge tree (real, not dummy)
#
# Every run is kept in the run history (app/backend/run_history.py), whoever asked:
# the page shows them all, also the ones another program sent.

from __future__ import annotations

import json
import logging
import queue
import sqlite3
import threading
import uuid

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from agent import graph
from app.backend import run_history
from app.backend.schemas import AskRequest

router = APIRouter(prefix="/api/rag", tags=["rag"])
log = logging.getLogger(__name__)

_stops: dict[str, threading.Event] = {}    # run id -> its stop flag, for the runs that are going


def _keep(write, *args) -> None:
    """Write to the run history. A run goes on when the history cannot be written."""
    try:
        write(*args)
    except sqlite3.Error:
        log.exception("the run history could not be written")


def _run(run_id: str, question: str, stop: threading.Event, events: queue.Queue) -> None:
    """One run of the graph: each event is kept in the history, then put on a queue for
    the caller; None marks the end."""
    try:
        for event in graph.stream(question, stop=stop):
            _keep(run_history.record, run_id, event)
            events.put(event)
    finally:
        events.put(None)


@router.post("/ask")
def ask(body: AskRequest) -> StreamingResponse:
    """Run the graph for one question and stream its progress, one JSON event
    per line: run_started, then step_started / step_finished for every node,
    then run_finished with the sections read (or error, or run_stopped). See
    agent.graph.stream. The X-Run-Id header names the run for the stop route and
    for the history, where the run is kept under the caller's name (`caller`)."""
    run_id, stop, events = uuid.uuid4().hex, threading.Event(), queue.Queue()

    # The graph runs on a thread of its own, and this generator only passes its events
    # on. Run in here, the graph would be closed with this generator when the client
    # goes away: that close happens on the server's event loop and waits for the model
    # calls in flight, so the whole server would stand still meanwhile.
    def lines():
        _stops[run_id] = stop
        _keep(run_history.begin, run_id, body.caller, body.question)
        threading.Thread(target=_run, args=(run_id, body.question, stop, events), daemon=True).start()
        try:
            while (event := events.get()) is not None:
                yield json.dumps(event, ensure_ascii=False) + "\n"
        finally:                                   # the run ended, or the client went away
            stop.set()
            _stops.pop(run_id, None)

    return StreamingResponse(lines(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "X-Run-Id": run_id})


@router.post("/runs/{run_id}/stop", status_code=204)
def stop_run(run_id: str) -> None:
    """Stop a run that is going: no further step begins and the model call in flight
    is ended. Does nothing for a run that has already ended."""
    if flag := _stops.get(run_id):
        flag.set()


@router.get("/runs")
def list_runs(limit: int = Query(50, ge=1, le=run_history.MAX_RUNS)) -> dict:
    """The runs in the history, newest first, one summary each (see run_history.newest)."""
    return {"runs": run_history.newest(limit)}


@router.get("/runs/{run_id}")
def get_run(run_id: str, after: int = Query(0, ge=0)) -> dict:
    """One run from the history: its summary and its events, the ones /ask streamed
    (the result without its "steps", which the step_finished events already hold).
    A run that is still going gives what has happened so far. To follow it, ask again
    with `after` = the number of events already received: only the newer ones come back."""
    summary = run_history.get(run_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="The run history does not hold this run.")
    return {"run": summary, "events": run_history.events(run_id, after)}
