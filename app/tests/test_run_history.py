# app/tests/test_run_history.py — the run history: what /ask keeps, and what the history routes give back
#
# No model and no knowledge base: agent.graph.stream is replaced by a function that
# yields the events of a run, and the history is a file in the test's own folder.

import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.backend import run_history
from app.backend.main import app
from app.backend.routes import rag

SECTION = {"node_id": "D/clause_8_1", "number": "8.1", "title": "Wait statement", "pages": [120, 122], "text": "The wait statement ..."}
STEP = {"node": "query_analyzer", "started_at": 1000, "seq": 1, "lane": None, "kind": "llm", "input": {"question": "q"},
        "llm_calls": [], "output": {"topics": []}, "took_ms": 5}


def _finished(question, stop=None):
    """The events of a run that ends well, as agent.graph.stream yields them."""
    yield {"event": "run_started", "question": question, "model": "fake", "started_at": 1000}
    yield {"event": "step_started", "node": "query_analyzer", "started_at": 1000, "seq": 1, "lane": None}
    yield {"event": "step_finished", "step": STEP}
    yield {"event": "run_finished", "result": {
        "question": question, "sections_read": [SECTION], "examples_read": [], "errors_read": [], "sufficient": True, "missing": "",
        "steps": [STEP], "model": "fake", "llm_calls": 1, "input_tokens": 10, "output_tokens": 2, "took_ms": 7}}


def _failed(question, stop=None):
    yield {"event": "run_started", "question": question, "model": "fake", "started_at": 1000}
    yield {"event": "error", "detail": "RuntimeError: no model"}


def _stopped(question, stop=None):
    yield {"event": "run_started", "question": question, "model": "fake", "started_at": 1000}
    yield {"event": "run_stopped", "took_ms": 3}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(run_history, "DB_PATH", tmp_path / "run_history.db")
    monkeypatch.setattr(rag.graph, "stream", _finished)
    with TestClient(app) as test_client:           # entering it starts the app, which creates the history
        yield test_client


def _ask(client, **body):
    """One call of /ask: the run's id and the events it streamed."""
    response = client.post("/api/rag/ask", json=body)
    return response.headers["x-run-id"], [json.loads(line) for line in response.text.splitlines()]


def test_a_run_is_kept_with_its_caller_and_its_events(client):
    run_id, streamed = _ask(client, question="What does wait do?", caller="hardware-agent")

    listed = client.get("/api/rag/runs").json()["runs"]
    assert len(listed) == 1 and listed[0]["started_at"] > 0
    assert listed[0] | {"started_at": 0} == {
        "run_id": run_id, "caller": "hardware-agent", "question": "What does wait do?", "started_at": 0, "status": "finished",
        "model": "fake", "took_ms": 7, "sufficient": True, "sections": 1, "examples": 0, "errors": 0, "llm_calls": 1}

    kept = client.get(f"/api/rag/runs/{run_id}").json()
    assert kept["run"] == listed[0]
    assert kept["events"][:3] == streamed[:3]                                   # the events as they were streamed
    assert "steps" in streamed[3]["result"] and "steps" not in kept["events"][3]["result"]    # the steps are not kept twice
    assert kept["events"][3]["result"]["sections_read"] == [SECTION]            # the text read is kept whole
    assert client.get(f"/api/rag/runs/{run_id}", params={"after": 3}).json()["events"] == kept["events"][3:]


def test_a_caller_without_a_name_is_kept_as_api_and_the_newest_run_comes_first(client):
    first, _ = _ask(client, question="one")
    second, _ = _ask(client, question="two", caller="ui")

    runs = client.get("/api/rag/runs").json()["runs"]
    assert [(r["run_id"], r["caller"]) for r in runs] == [(second, "ui"), (first, "api")]
    assert [r["run_id"] for r in client.get("/api/rag/runs", params={"limit": 1}).json()["runs"]] == [second]


def test_the_list_carries_only_the_start_of_a_long_question(client):
    question = "Fix this. " + "state " * 100
    run_id, _ = _ask(client, question=question)

    assert client.get("/api/rag/runs").json()["runs"][0]["question"] == question[:run_history.LISTED_QUESTION_CHARS]
    assert client.get(f"/api/rag/runs/{run_id}").json()["run"]["question"] == question      # one run gives it whole


def test_a_failed_run_and_a_stopped_run_say_how_they_ended(client, monkeypatch):
    monkeypatch.setattr(rag.graph, "stream", _failed)
    failed, _ = _ask(client, question="q")
    monkeypatch.setattr(rag.graph, "stream", _stopped)
    stopped, _ = _ask(client, question="q")

    runs = {r["run_id"]: r for r in client.get("/api/rag/runs").json()["runs"]}
    assert runs[failed]["status"] == "failed" and runs[failed]["took_ms"] >= 0 and runs[failed]["sufficient"] is None
    assert runs[stopped]["status"] == "stopped" and runs[stopped]["took_ms"] == 3
    assert client.get(f"/api/rag/runs/{failed}").json()["events"][-1] == {"event": "error", "detail": "RuntimeError: no model"}


def test_a_run_cut_off_when_the_server_stopped_is_marked_interrupted_at_the_next_start(client):
    run_history.begin("abc", "hardware-agent", "q")
    assert run_history.get("abc")["status"] == "running"

    run_history.init()                                                          # the server starts again
    assert run_history.get("abc")["status"] == "interrupted"


def test_only_the_newest_runs_are_kept(client, monkeypatch):
    monkeypatch.setattr(run_history, "MAX_RUNS", 2)
    ids = [_ask(client, question=f"q{i}")[0] for i in range(3)]

    assert [r["run_id"] for r in client.get("/api/rag/runs").json()["runs"]] == [ids[2], ids[1]]
    assert client.get(f"/api/rag/runs/{ids[0]}").status_code == 404 and run_history.events(ids[0]) == []


def test_a_run_goes_on_when_the_history_cannot_be_written(client, monkeypatch):
    def broken(*args):
        raise sqlite3.OperationalError("disk full")

    monkeypatch.setattr(run_history, "record", broken)
    _, streamed = _ask(client, question="q")
    assert [e["event"] for e in streamed] == ["run_started", "step_started", "step_finished", "run_finished"]


def test_a_run_the_history_does_not_hold_is_not_found(client):
    assert client.get("/api/rag/runs/nope").status_code == 404
