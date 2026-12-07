# agent/tracing.py — record what every node did, for the trace view
#
# Nodes know nothing about tracing. Each node is wrapped so that, while it runs:
#   - a "step_started" event is sent as it begins
#   - every model call it makes is recorded (prompt, reply, tokens, time)
#   - a "step_finished" event carries the whole step: when it ran, input, model calls, output
#
# Events go out through LangGraph's stream writer (stream_mode="custom").
#
# A run can be given a stop flag (a threading.Event). Once it is set, no step begins
# and a model call in flight ends at the next piece of its reply: both raise RunStopped.

from __future__ import annotations

import time
from contextlib import closing

from langgraph.config import get_stream_writer


class RunStopped(Exception):
    """The run's stop flag was set. Raised inside a node, it ends the run."""


class RecordingLLM:
    """Passes calls through to the real model and keeps what was sent and received."""

    def __init__(self, llm, stop=None):
        self.llm, self.calls, self.stop = llm, [], stop

    def invoke(self, prompt):
        started = time.perf_counter()
        reply = self._reply(prompt)
        usage = getattr(reply, "usage_metadata", None) or {}
        self.calls.append({"prompt": prompt, "reply": str(reply.content),
                           "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"),
                           "took_ms": _ms(started)})
        return reply

    def _reply(self, prompt):
        """The model's whole reply. With a stop flag it is read piece by piece as the
        model writes it, so that a stop ends the call there and not after the reply."""
        if self.stop is None:
            return self.llm.invoke(prompt)
        reply = None
        with closing(self.llm.stream(prompt, stream_usage=True)) as pieces:    # stream_usage: the last piece has the token counts
            for piece in pieces:
                if self.stop.is_set():
                    raise RunStopped               # closing the stream ends the request, and the model stops writing
                reply = piece if reply is None else reply + piece
        return reply


def traced(name, node, llm, retriever, order, lane=None, stop=None):
    """The node as LangGraph runs it: same result, plus the two trace events. `order`
    is the run's counter of steps; `lane` names the lane the node is in (None for the
    nodes before and after the lanes); `stop` is the run's stop flag, if it has one."""
    def run(state):
        if stop is not None and stop.is_set():
            raise RunStopped                       # before the step is announced: a stopped run begins nothing
        emit = get_stream_writer()
        # When it began (clock time, ms), as which step of the run, and in which lane:
        # steps of different lanes that overlap in time ran side by side.
        when = {"started_at": round(time.time() * 1000), "seq": next(order), "lane": lane}
        emit({"event": "step_started", "node": name, **when})
        recorder, started = RecordingLLM(llm, stop), time.perf_counter()
        update = node.run(state, recorder, retriever)
        emit({"event": "step_finished", "step": {
            "node": name, **when,
            "kind": "llm" if recorder.calls else "python",     # did this run call the model?
            "input": shown(state), "llm_calls": recorder.calls, "output": shown(update),
            "took_ms": _ms(started),
        }})
        return update
    return run


def shown(state: dict) -> dict:
    """State as the trace shows it: what was read is listed with its size, not its full text."""
    view = dict(state)
    for key in ("evidence", "examples", "errors"):
        if key in view:
            view[key] = [{k: v for k, v in e.items() if k != "text"} | {"chars": len(e["text"])} for e in view[key]]
    return view


def _ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)
