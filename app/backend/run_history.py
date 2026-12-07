# app/backend/run_history.py — every run of the agent, kept so the UI can show it afterwards
#
# A run is kept whoever asked: this app's page, or another program through the API
# (the Hardware Agent). One SQLite file holds two tables:
#   runs     one row per run: who asked, the question and how it ended (what the list shows)
#   events   the run's events in the order they were sent (what the trace is drawn from)
# An event is written when it happens, so a run that is still going can be watched.
#
# The stored run_finished event leaves out the result's "steps": they repeat the
# step_finished events before it, and are most of a run's size.

from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "run_history.db"
MAX_RUNS = 500          # when a run begins, the runs older than the newest MAX_RUNS are deleted
LISTED_QUESTION_CHARS = 300   # the list carries the start of each question: a caller may send a very long one


@contextmanager
def _db():
    """A connection for one piece of work: committed at the end, rolled back on an error.
    One per call, because every run writes from a thread of its own."""
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def init() -> None:
    """Create the tables if they are not there. Called once, when the server starts: a
    run still marked as going was cut off when the server last stopped."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _db() as db:
        db.executescript("""
            PRAGMA journal_mode = WAL;      -- the list can be read while a run is being written
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY, caller TEXT, question TEXT, started_at INTEGER, status TEXT, model TEXT,
                took_ms INTEGER, sufficient INTEGER, sections INTEGER, examples INTEGER, errors INTEGER, llm_calls INTEGER);
            CREATE TABLE IF NOT EXISTS events (run_id TEXT, n INTEGER, body TEXT, PRIMARY KEY (run_id, n));
        """)
        db.execute("UPDATE runs SET status = 'interrupted' WHERE status = 'running'")


def begin(run_id: str, caller: str, question: str) -> None:
    """A run begins: add it as going, and delete the runs older than the newest MAX_RUNS."""
    with _db() as db:
        db.execute("INSERT INTO runs (run_id, caller, question, started_at, status) VALUES (?, ?, ?, ?, 'running')",
                   (run_id, caller, question, _now()))
        db.execute("DELETE FROM runs WHERE run_id NOT IN (SELECT run_id FROM runs ORDER BY started_at DESC, rowid DESC LIMIT ?)",
                   (MAX_RUNS,))
        db.execute("DELETE FROM events WHERE run_id NOT IN (SELECT run_id FROM runs)")


def record(run_id: str, event: dict) -> None:
    """Keep one event of a run, and bring the run's row up to date with what it says."""
    kind = event["event"]
    with _db() as db:
        if kind == "run_started":
            db.execute("UPDATE runs SET model = ? WHERE run_id = ?", (event["model"], run_id))
        elif kind == "run_finished":
            result = event["result"]
            event = {**event, "result": {key: value for key, value in result.items() if key != "steps"}}
            db.execute("UPDATE runs SET status = 'finished', took_ms = ?, sufficient = ?, sections = ?, examples = ?, errors = ?,"
                       " llm_calls = ? WHERE run_id = ?",
                       (result["took_ms"], result["sufficient"], len(result["sections_read"]), len(result["examples_read"]),
                        len(result["errors_read"]), result["llm_calls"], run_id))
        elif kind == "run_stopped":
            db.execute("UPDATE runs SET status = 'stopped', took_ms = ? WHERE run_id = ?", (event["took_ms"], run_id))
        elif kind == "error":
            db.execute("UPDATE runs SET status = 'failed', took_ms = ? - started_at WHERE run_id = ?", (_now(), run_id))
        # n: the number of events the run already has, so its events are numbered from 0 in the order they came
        db.execute("INSERT INTO events SELECT ?, COUNT(*), ? FROM events WHERE run_id = ?",
                   (run_id, json.dumps(event, ensure_ascii=False), run_id))


def newest(limit: int = 50) -> list[dict]:
    """The newest runs first, one summary each:
        run_id, caller, started_at (clock time in ms), model, took_ms,
        question    its first LISTED_QUESTION_CHARS characters (get gives the whole of it)
        status      "running", "finished", "failed", "stopped", or "interrupted" (the server stopped during the run)
        sufficient, sections, examples, errors, llm_calls      of a finished run: its verdict, how many
                    sections, example files and known errors it read, and its model calls; None otherwise
    """
    with _db() as db:
        return [_summary(row) for row in db.execute(
            "SELECT run_id, caller, substr(question, 1, ?) AS question, started_at, status, model, took_ms, sufficient,"
            " sections, examples, errors, llm_calls FROM runs ORDER BY started_at DESC, rowid DESC LIMIT ?",
            (LISTED_QUESTION_CHARS, limit))]


def get(run_id: str) -> dict | None:
    """One run's summary (see newest), or None if the history does not hold it."""
    with _db() as db:
        row = db.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    return _summary(row) if row else None


def events(run_id: str, after: int = 0) -> list[dict]:
    """The run's events in the order they were sent, without the first `after` of them."""
    with _db() as db:
        return [json.loads(row["body"]) for row in
                db.execute("SELECT body FROM events WHERE run_id = ? AND n >= ? ORDER BY n", (run_id, after))]


def _summary(row: sqlite3.Row) -> dict:
    summary = dict(row)
    if summary["sufficient"] is not None:
        summary["sufficient"] = bool(summary["sufficient"])     # SQLite keeps it as 0 or 1
    return summary


def _now() -> int:
    return round(time.time() * 1000)
