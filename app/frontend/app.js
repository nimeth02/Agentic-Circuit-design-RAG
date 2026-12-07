// app/frontend/app.js — UI for the ingestion and retrieval APIs (no build step)

const $ = (id) => document.getElementById(id);

// ── helpers ────────────────────────────────────────────────────────────────

async function api(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") detail = body.detail;
      else if (Array.isArray(body.detail)) detail = body.detail.map((d) => d.msg).join("; ");
    } catch { /* not JSON; keep the status text */ }
    throw new Error(detail);
  }
  return response.status === 204 ? null : response.json();
}

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

let toastTimer;
function toast(message, isError = false) {
  const node = $("toast");
  node.textContent = message;
  node.classList.toggle("is-error", isError);
  node.classList.add("is-visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => node.classList.remove("is-visible"), isError ? 5000 : 2500);
}

async function withBusy(button, busyLabel, task) {
  const label = button.textContent;
  button.disabled = true;
  button.textContent = busyLabel;
  try {
    await task();
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.textContent = label;
    button.disabled = false;
  }
}

// ── tabs ───────────────────────────────────────────────────────────────────

function showTab(name) {
  document.querySelectorAll(".tab").forEach((tab) => {
    const active = tab.dataset.tab === name;
    tab.classList.toggle("is-active", active);
    tab.setAttribute("aria-selected", String(active));
  });
  document.querySelectorAll(".panel").forEach((panel) => {
    panel.classList.toggle("is-active", panel.id === `tab-${name}`);
  });
  if (name === "ask" || name === "runs") $(`tab-${name}`).append($("ask-run"));   // the one trace: under the form, or under the list of runs
}

document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    history.replaceState(null, "", `#${tab.dataset.tab}`);  // survive a reload
    showTab(tab.dataset.tab);
    if (tab.dataset.tab === "runs") loadRuns().catch(() => {});  // the list of runs, up to date as the tab opens
  });
});

if (["#retrieval", "#ask", "#runs"].includes(location.hash)) showTab(location.hash.slice(1));

// ── health ─────────────────────────────────────────────────────────────────

async function checkHealth() {
  const pill = $("health");
  try {
    await api("/api/health");
    pill.textContent = "Backend online";
    pill.className = "pill pill-ok";
  } catch {
    pill.textContent = "Backend offline";
    pill.className = "pill pill-err";
  }
}

// ── documents ──────────────────────────────────────────────────────────────

async function loadDocuments() {
  const { documents, total } = await api("/api/ingestion/documents");
  $("doc-count").textContent = `(${total})`;
  $("doc-empty").hidden = total > 0;
  $("doc-rows").replaceChildren(...documents.map(documentRow));
}

function documentRow(doc) {
  const remove = el("button", { className: "btn btn-danger", type: "button", textContent: "Delete" });
  remove.setAttribute("aria-label", `Delete ${doc.name}`);
  remove.addEventListener("click", () =>
    withBusy(remove, "Deleting…", async () => {
      await api(`/api/ingestion/documents/${encodeURIComponent(doc.id)}`, { method: "DELETE" });
      toast(`Deleted ${doc.name}`);
      await loadDocuments();
    })
  );
  return el("tr", {},
    el("td", { className: "name", textContent: doc.name }),
    el("td", { textContent: doc.source_type }),
    el("td", { className: "num", textContent: formatBytes(doc.size_bytes) }),
    el("td", { className: "num", textContent: doc.chunk_count }),
    el("td", {}, el("span", { className: "pill pill-ok", textContent: doc.status })),
    el("td", { textContent: new Date(doc.created_at).toLocaleString() }),
    el("td", {}, remove),
  );
}

$("refresh").addEventListener("click", () =>
  withBusy($("refresh"), "Refreshing…", loadDocuments)
);

// ── ingest: files ──────────────────────────────────────────────────────────

let pendingFiles = [];

function setPendingFiles(files) {
  pendingFiles = [...files];
  $("file-list").replaceChildren(
    ...pendingFiles.map((file) =>
      el("li", {}, el("span", { textContent: file.name }), el("span", { textContent: formatBytes(file.size) }))
    )
  );
  $("file-submit").disabled = pendingFiles.length === 0;
}

$("file-input").addEventListener("change", (event) => setPendingFiles(event.target.files));

const dropzone = $("dropzone");
["dragenter", "dragover"].forEach((type) =>
  dropzone.addEventListener(type, (event) => {
    event.preventDefault();
    dropzone.classList.add("is-over");
  })
);
["dragleave", "drop"].forEach((type) =>
  dropzone.addEventListener(type, (event) => {
    event.preventDefault();
    dropzone.classList.remove("is-over");
  })
);
dropzone.addEventListener("drop", (event) => setPendingFiles(event.dataTransfer.files));

$("file-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (!pendingFiles.length) return;
  withBusy($("file-submit"), "Ingesting…", async () => {
    const form = new FormData();
    pendingFiles.forEach((file) => form.append("files", file));
    const { documents } = await api("/api/ingestion/files", { method: "POST", body: form });
    toast(`Ingested ${documents.length} file${documents.length === 1 ? "" : "s"}`);
    $("file-input").value = "";
    setPendingFiles([]);
    await loadDocuments();
  }).then(() => { $("file-submit").disabled = pendingFiles.length === 0; });
});

// ── ingest: text ───────────────────────────────────────────────────────────

$("text-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const button = event.target.querySelector("button[type=submit]");
  withBusy(button, "Ingesting…", async () => {
    const title = $("text-title").value.trim();
    await api("/api/ingestion/text", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, text: $("text-body").value }),
    });
    toast(`Ingested "${title}"`);
    event.target.reset();
    await loadDocuments();
  });
});

// ── retrieval ──────────────────────────────────────────────────────────────

function highlighted(text, query) {
  const words = [...new Set(query.toLowerCase().match(/[a-z0-9]+/g) || [])].filter((w) => w.length > 2);
  const paragraph = el("p");
  if (!words.length) {
    paragraph.textContent = text;
    return paragraph;
  }
  const pattern = new RegExp(`\\b(${words.join("|")})\\b`, "gi");
  let last = 0;
  for (const match of text.matchAll(pattern)) {
    paragraph.append(text.slice(last, match.index), el("mark", { textContent: match[0] }));
    last = match.index + match[0].length;
  }
  paragraph.append(text.slice(last));
  return paragraph;
}

function resultCard(chunk, rank, query) {
  const bar = el("i");
  bar.style.width = `${Math.round(Math.min(chunk.score, 1) * 100)}%`;
  return el("article", { className: "card result" },
    el("div", { className: "result-head" },
      el("span", { className: "result-source" },
        el("span", { className: "result-rank", textContent: `#${rank}` }),
        chunk.document_name,
      ),
      el("span", { className: "score" },
        el("span", { className: "score-bar" }, bar),
        `score ${chunk.score.toFixed(2)}`,
      ),
    ),
    highlighted(chunk.text, query),
  );
}

async function runSearch() {
  const query = $("query").value.trim();
  if (!query) return;
  const data = await api("/api/retrieval/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, top_k: Number($("top-k").value) }),
  });
  const meta = $("search-meta");
  meta.hidden = false;
  meta.textContent = data.results.length
    ? `${data.results.length} result${data.results.length === 1 ? "" : "s"} in ${data.took_ms} ms`
    : "No matching chunks. The dummy data only covers the example topics above.";
  $("results").replaceChildren(...data.results.map((chunk, i) => resultCard(chunk, i + 1, query)));
}

$("search-form").addEventListener("submit", (event) => {
  event.preventDefault();
  withBusy(event.target.querySelector("button[type=submit]"), "Searching…", runSearch);
});

$("examples").addEventListener("click", (event) => {
  if (!event.target.classList.contains("chip")) return;
  $("query").value = event.target.textContent;
  $("search-form").requestSubmit();
});

// ── ask: live trace of the agentic RAG graph ───────────────────────────────
//
// POST /api/rag/ask streams one JSON event per line (see agent/graph.py):
// run_started, step_started / step_finished per node, run_finished or error.
// Left: the run and its steps. Right: input and output of whatever is selected.
// While a run is going, Stop ends it: the server is told (POST /api/rag/runs/{id}/stop)
// and the stream is dropped. The steps that finished before that stay on screen.
// The trace shows the run asked here, or a run opened from the history (further down).

const NODES = {
  query_analyzer: ["Query analyzer", "Decides the kind of request and which collections it needs (reference, examples, errors), lists the topics to look up, and says what the request is for (target: rtl, testbench, test_vectors or other)."],
  knowledge_categorizer: ["Knowledge categorizer", "Chooses which documents to search. No model call when there is only one."],
  tree_navigator: ["Tree navigator", "Reads the top-level table of contents and chooses the sections to open."],
  section_selection: ["Section selection", "Reads the subsections of the opened sections and chooses which to read."],
  content_retrieval: ["Content retrieval", "Loads the original text of the chosen sections. Plain Python, no model."],
  example_navigator: ["Example navigator", "Puts the request in short and chooses the groups of earlier designs to look in. No model call while the collection is small enough to be read as one list. The examples lane runs beside the whole reference lane, only when the request is a task."],
  example_selection: ["Example selection", "Picks the earlier designs to read. An example of the very entity the request is for is taken by rule (plain Python) and nothing else is read; otherwise the model picks from the chosen groups."],
  example_files: ["Example files", "Loads the spec of the chosen examples and the part the request is for: the design for rtl, the testbench for testbench, the MATLAB code for test_vectors, everything for other. Plain Python, no model."],
  examples_retrieval: ["Examples retrieval", "The examples lane as one step, in runs made before it had steps of its own: picked earlier designs of the team and loaded all their source files."],
  errors_retrieval: ["Errors retrieval", "Looks up the failure among the known errors: by its message code when the request has one (plain Python), otherwise the model picks from the list. Runs beside the whole reference lane, only when the request reports an error."],
  evidence_evaluation: ["Evidence evaluation", "Checks whether the text read is enough to answer."],
  retry_search: ["Retry search", "The evidence was not enough: starts one more round of navigation. Plain Python."],
};
// [title, what it does] of a step. A step this script has no entry for (one added to the agent later) is shown by its own name.
const nodeInfo = (name) => NODES[name] || [name, "This page has no description of this step yet."];
const ICONS = { run: "◆", llm: "AI", python: "ƒ", running: "", lane: "⇉" };

let run = null;         // the run on screen: the one asked here, or one opened from the history
let selected = "run";   // "run" or the index of a step
let following = true;   // keep showing the newest step until the user picks one
let liveTimers = [];    // [element, start time] pairs that tick while the run is going
let liveBars = [];      // [bar element, start in ms since the run began, length in ms or null while it runs]
let stopRun = null;     // stops the run asked here while it is going; null when none is

// A run as the trace draws it. running: node -> when it started; t0: the server's clock at the start
// of the run, which step times are measured from. id, caller and status are the history's; seen is
// how many of the run's events have been taken from the history.
const newRun = (question, startedAt) => ({ id: "", caller: "ui", status: "running", seen: 0, question, model: "", steps: [],
  running: {}, t0: 0, startedAt, endedAt: 0, result: null, error: null, stopped: false });

const seconds = (ms) => `${(ms / 1000).toFixed(1)} s`;
const tokensOf = (step) => step.llm_calls.reduce((n, c) => n + (c.input_tokens || 0) + (c.output_tokens || 0), 0);
const pretty = (value) => JSON.stringify(value, null, 2);

// The trace list is a timeline, as in a tracing tool: every row has a bar that begins
// when the step began and is as long as the step took, on the time scale of the whole
// run. The steps of the reference lane and of the examples lane are grouped under one
// row each ("Reference lane", "Examples lane"); the errors step is their sibling. Rows of
// different lanes whose bars overlap ran side by side: they carry a rail, and the lane
// rows are marked "parallel".

const LANE_TITLES = { reference: "Reference lane", examples: "Examples lane" };   // the lanes with steps of their own, in the order shown
const endOf = (step) => step.start + (step.length === null ? Infinity : step.length);
const sideBySide = (a, b) => Boolean(a.lane && b.lane) && a.lane !== b.lane && a.start < endOf(b) && b.start < endOf(a);
const timed = (step) => ({ lane: step.lane, start: step.started_at - run.t0, length: step.took_ms });

function runSpan() {    // ms the timeline covers: the whole run, or what has passed of it
  const elapsed = run.result ? run.result.took_ms : (run.endedAt || Date.now()) - run.startedAt;   // endedAt: set when it failed or was stopped
  return Math.max(1, elapsed, ...run.steps.map((step) => step.started_at - run.t0 + step.took_ms));
}

function layoutBars() {
  const span = runSpan();
  liveBars.forEach(([bar, start, length]) => {
    bar.style.left = `${(Math.min(start, span) / span) * 100}%`;
    bar.style.width = `${((length === null ? Math.max(0, span - start) : length) / span) * 100}%`;
  });
}

function traceRow({ key, kind, title, time, tokens, start = 0, length = null, isChild = false, nested = false,
                    parallel = false, chip = false }) {
  const bar = el("span", { className: `trace-bar ${kind}` });
  liveBars.push([bar, start, length]);
  const row = el("button", { type: "button", className: "trace-row" },
    el("span", { className: `trace-icon ${kind}`, textContent: ICONS[kind] }),
    el("span", { className: "trace-text" },
      el("span", { className: "trace-name", textContent: title }),
      el("span", { className: "trace-sub" }, time,
        tokens ? el("span", { className: "chip-tok", textContent: `${tokens.toLocaleString()} tok` }) : "",
        chip ? el("span", { className: "chip-par", textContent: "parallel" }) : ""),
      el("span", { className: "trace-track" }, bar),
    ),
  );
  row.classList.toggle("is-child", isChild);
  row.classList.toggle("is-nested", nested);
  row.classList.toggle("is-parallel", parallel);
  row.classList.toggle("is-selected", key === selected);
  if (key === null) row.disabled = true;                      // a lane row, or a step still running: nothing to open
  else row.addEventListener("click", () => { selected = key; following = false; renderTrace(); });
  return row;
}

function timeNode(ms, since) {
  const node = el("span", { textContent: seconds(since ? Date.now() - since : ms) });
  if (since) liveTimers.push([node, since]);
  return node;
}

function traceSteps() {   // the finished and the running steps, in the order they began
  const steps = run.steps.map((step, i) => ({ ...timed(step), key: i, node: step.node, kind: step.kind, seq: step.seq,
    time: timeNode(step.took_ms), tokens: tokensOf(step) }));
  Object.entries(run.running).forEach(([node, at]) => steps.push({ key: null, node, kind: "running", lane: at.lane, seq: at.seq,
    start: at.started_at - run.t0, length: null, time: timeNode(0, at.since), tokens: 0 }));
  steps.forEach((step) => { step.parallel = steps.some((other) => sideBySide(step, other)); });
  return steps.sort((a, b) => a.seq - b.seq);
}

function laneRow(title, steps) {   // a lane as one row above its steps: from its first step to its last
  const running = steps.some((step) => step.length === null);
  const start = steps[0].start;
  const length = running ? null : Math.max(...steps.map(endOf)) - start;
  const parallel = steps.some((step) => step.parallel);
  return traceRow({ key: null, kind: "lane", title, start, length, isChild: true, parallel, chip: parallel,
    time: running ? timeNode(0, run.startedAt + start) : timeNode(length), tokens: steps.reduce((n, step) => n + step.tokens, 0) });
}

function renderTraceList() {
  liveTimers = [];
  liveBars = [];
  const done = run.result || run.error || run.stopped;
  const status = run.error ? "failed · " : run.stopped ? "stopped · " : run.result ? "" : "running · ";
  const total = run.steps.reduce((n, step) => n + tokensOf(step), 0);
  const rows = [traceRow({ key: "run", kind: "run", title: `${status}Agentic RAG`, tokens: total,
    time: timeNode(run.result ? run.result.took_ms : run.endedAt - run.startedAt, done ? 0 : run.startedAt) })];
  const stepRow = (step, nested) => traceRow({ ...step, title: nodeInfo(step.node)[0], isChild: true, nested, chip: step.parallel && !nested });
  let lanes = {};     // lane -> its steps, collected until the lanes end
  const closeLanes = () => {   // the lanes with steps of their own, each under its row; then the single steps of the other lanes
    Object.entries(LANE_TITLES).forEach(([lane, title]) => {
      if (lanes[lane]) rows.push(laneRow(title, lanes[lane]), ...lanes[lane].map((step) => stepRow(step, true)));
    });
    Object.entries(lanes).forEach(([lane, steps]) => {
      if (!(lane in LANE_TITLES)) rows.push(...steps.map((step) => stepRow(step, false)));
    });
    lanes = {};
  };
  traceSteps().forEach((step) => {
    if (step.lane) (lanes[step.lane] ||= []).push(step);
    else { closeLanes(); rows.push(stepRow(step, false)); }
  });
  closeLanes();
  $("trace-list").replaceChildren(...rows);
  layoutBars();
}

function block(label, body, note = "", className = "") {
  return el("div", { className: `trace-block ${className}` },
    el("div", { className: "label" }, el("span", { textContent: label }), el("span", { textContent: note })),
    typeof body === "string" ? el("pre", { textContent: body }) : body,
  );
}

function section(title, ...blocks) {
  return el("section", { className: "trace-section" }, el("h3", { textContent: title }), ...blocks);
}

function head(kind, title, meta, note) {
  return el("div", {},
    el("div", { className: "trace-head" },
      el("span", { className: `trace-icon ${kind}`, textContent: ICONS[kind] }),
      el("h2", { textContent: title }),
      el("span", { className: "meta", textContent: meta }),
    ),
    note ? el("p", { className: "trace-note", textContent: note }) : "",
  );
}

function runDetail() {
  const result = run.result;
  const check = (r) => !r.sections_read.length && !r.examples_read.length && !r.errors_read.length ? "Nothing was found in the knowledge base."
    : r.sufficient ? "The sections read are enough to answer the question."
    : `The sections read are not enough. Missing: ${r.missing || "not stated"}`;
  const output = run.error ? [block("Error", run.error, "", "is-error")]
    : run.stopped ? [el("p", { className: "empty", textContent: `Stopped after ${seconds(run.endedAt - run.startedAt)}. `
        + (run.steps.length ? "The steps that had finished are on the left." : "No step had finished yet.") })]
    : result ? [block("Evidence check", check(result)),
        ...result.sections_read.map((s) =>
          block(`${s.number || ""} ${s.title}`, s.text, `${s.node_id} · p. ${s.pages[0]}–${s.pages[1]}`)),
        ...result.examples_read.map((f) => block(`Example: ${f.example} · ${f.file}`, f.text, "earlier code of the team")),
        ...result.errors_read.map((e) => block(`Known error: ${e.title}`, e.text, `${e.node_id} · known error and its fix`))]
    : [el("p", { className: "empty", textContent: "Running… steps appear on the left as they finish." })];
  const meta = result
    ? `${result.model} · ${seconds(result.took_ms)} · ${result.llm_calls} model calls · ${result.input_tokens.toLocaleString()} in / ${result.output_tokens.toLocaleString()} out tokens`
    : run.model;
  return [head("run", "Agentic RAG", meta, "The whole run: the question in, the original text of the sections read out."),
    section("Input", block("Question", run.question, `asked by ${run.caller} · ${new Date(run.startedAt).toLocaleString()}`)),
    section("Output", ...output)];
}

function stepDetail(step) {
  const beside = run.steps.filter((other) => sideBySide(timed(step), timed(other))).map((other) => nodeInfo(other.node)[0]);
  const [title, about] = nodeInfo(step.node);
  const note = beside.length ? `${about} Ran in parallel with: ${beside.join(", ")}.` : about;
  const when = `${seconds(step.took_ms)} · started at ${seconds(step.started_at - run.t0)}`;
  const state = el("details", {}, el("summary", { textContent: "State before this step" }), el("pre", { textContent: pretty(step.input) }));
  const returned = block("What the node returned", pretty(step.output), "added to the state");
  if (!step.llm_calls.length) {
    return [head("python", title, `no model call · ${when}`, note),
      section("Input", block("State before this step", pretty(step.input))), section("Output", returned)];
  }
  const input = [], output = [];
  step.llm_calls.forEach((call) => {
    const thinking = call.reply.match(/^\s*<think>([\s\S]*?)<\/think>\s*/);
    input.push(block("Prompt sent to the model", call.prompt, call.input_tokens ? `${call.input_tokens.toLocaleString()} tokens` : ""));
    if (thinking && thinking[1].trim()) output.push(block("Reasoning", thinking[1].trim(), "", "is-reasoning"));
    output.push(block("Model reply", thinking ? call.reply.slice(thinking[0].length) : call.reply,
      `${call.output_tokens ? `${call.output_tokens.toLocaleString()} tokens · ` : ""}${seconds(call.took_ms)}`));
  });
  return [head("llm", title, `model call · ${when}`, note),
    section("Input", ...input, state), section("Output", ...output, returned)];
}

function renderTrace() {
  renderTraceList();
  const parts = selected === "run" ? runDetail() : stepDetail(run.steps[selected]);
  $("trace-detail").replaceChildren(...parts.filter(Boolean));
}

// One event of a run, taken into that run's record; the trace is drawn again if the run is on screen.
// live: the event is arriving now, so its step began now by this browser's clock. An event from
// the history carries the server's time instead.
function applyEvent(target, event, live = true) {
  if (target.stopped) return;                                 // a line that was on its way when Stop was pressed
  const onScreen = target === run;
  if (event.event === "run_started") { target.model = event.model; target.t0 = event.started_at; }
  if (event.event === "step_started") {
    target.running[event.node] = { since: live ? Date.now() : event.started_at, started_at: event.started_at, seq: event.seq, lane: event.lane };
  }
  if (event.event === "step_finished") {
    target.steps.push(event.step);
    delete target.running[event.step.node];
    if (onScreen && following) selected = target.steps.length - 1;
  }
  if (event.event === "run_finished") { target.result = event.result; if (onScreen && following) selected = "run"; }
  if (event.event === "error") {
    Object.assign(target, { error: event.detail, running: {}, endedAt: Date.now() });
    if (onScreen) selected = "run";
  }
  if (event.event === "run_stopped") Object.assign(target, { stopped: true, running: {}, endedAt: target.startedAt + event.took_ms });
  if (onScreen) renderTrace();
}

function show(record) {   // put a run on screen
  run = record;
  selected = "run";
  following = true;
  $("ask-run").hidden = false;
  renderTrace();
  markRunRows();
}

async function runAsk() {
  const question = $("question").value.trim();
  if (!question) return;
  const mine = newRun(question, Date.now());                  // this run's record, also after another run is opened from the history
  show(mine);
  const connection = new AbortController();
  stopRun = () => {
    if (mine.result || mine.error || mine.stopped) return;
    // The server is told first, so that it ends the model call in flight; then the stream is dropped.
    if (mine.id) fetch(`/api/rag/runs/${mine.id}/stop`, { method: "POST" }).catch(() => {});
    Object.assign(mine, { stopped: true, running: {}, endedAt: Date.now() });
    connection.abort();
    if (run !== mine) return;
    if (following) selected = "run";
    renderTrace();
  };
  $("ask-stop").hidden = false;
  try {
    const response = await fetch("/api/rag/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, caller: "ui" }),
      signal: connection.signal,
    });
    if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
    mine.id = response.headers.get("X-Run-Id") || "";         // the server's name for this run
    loadRuns().catch(() => {});                               // the run is in the history from now on
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop();                                   // the last piece may be half a line
      lines.filter(Boolean).forEach((text) => applyEvent(mine, JSON.parse(text)));
    }
    if (!mine.result && !mine.error && !mine.stopped) throw new Error("The connection closed before the run finished.");
  } catch (error) {
    if (!mine.error && !mine.stopped) applyEvent(mine, { event: "error", detail: error.message });   // dropping the stream on Stop also lands here
  } finally {
    $("ask-stop").hidden = true;
    stopRun = null;
    loadRuns().catch(() => {});                               // how the run ended
  }
  if (mine.error) throw new Error(mine.error);                // also shown as a toast
}

$("ask-form").addEventListener("submit", (event) => {
  event.preventDefault();
  withBusy(event.target.querySelector("button[type=submit]"), "Running…", runAsk);
});

$("ask-stop").addEventListener("click", () => stopRun?.());

$("ask-examples").addEventListener("click", (event) => {
  if (stopRun || !event.target.classList.contains("chip")) return;   // one run at a time: a chip does nothing while a run is going
  $("question").value = event.target.textContent;
  $("ask-form").requestSubmit();
});

// ── runs: the history of runs (its own tab) ────────────────────────────────
//
// The server keeps every run of the agent, whoever asked: this page, or another program
// through the API (the Hardware Agent). GET /api/rag/runs lists them, newest first, and
// GET /api/rag/runs/{id} gives one run's events, the same ones /ask streams. The list is
// read again every few seconds while the tab is open. Opening a run draws it in the trace;
// if it is still going, its new events are fetched every second until it ends.

const OUTCOMES = { running: ["running", "pill"], failed: ["failed", "pill pill-err"], stopped: ["stopped", "pill pill-warn"],
  interrupted: ["interrupted", "pill pill-err"] };            // interrupted: the server stopped during the run
let runsShown = "";     // the list as it was last drawn, so that the rows are left alone when nothing changed

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

function runRow(item) {
  const finished = item.status === "finished";
  const [outcome, style] = !finished ? OUTCOMES[item.status]
    : item.sufficient ? ["sufficient", "pill pill-ok"] : ["not sufficient", "pill pill-warn"];
  const read = !finished ? ""
    : [[item.sections, "section"], [item.examples, "example file"], [item.errors, "known error"]]
        .filter(([n]) => n).map(([n, word]) => plural(n, word)).join(" · ") || "nothing";
  const row = el("tr", { className: "run-row", tabIndex: 0 },
    el("td", { textContent: new Date(item.started_at).toLocaleString() }),
    el("td", {}, el("span", { className: "pill", textContent: item.caller })),
    el("td", { className: "run-question", textContent: item.question, title: item.question }),
    el("td", {}, el("span", { className: style, textContent: outcome })),
    el("td", { textContent: read }),
    el("td", { className: "num", textContent: item.took_ms === null ? "" : seconds(item.took_ms) }),
  );
  row.dataset.runId = item.run_id;
  const open = () => openRun(item.run_id).catch((error) => toast(error.message, true));
  row.addEventListener("click", open);
  row.addEventListener("keydown", (event) => { if (event.key === "Enter") open(); });
  return row;
}

function markRunRows() {   // the row of the run on screen
  document.querySelectorAll(".run-row").forEach((row) => row.classList.toggle("is-selected", Boolean(run) && row.dataset.runId === run.id));
}

async function loadRuns() {
  const { runs } = await api("/api/rag/runs");
  const drawn = JSON.stringify(runs);
  if (drawn !== runsShown) {                                  // drawn again only when something changed
    runsShown = drawn;
    const focused = document.activeElement?.dataset?.runId;   // the keyboard's place in the list survives the redraw
    $("run-empty").hidden = runs.length > 0;
    $("run-rows").replaceChildren(...runs.map(runRow));
    if (focused) document.querySelector(`.run-row[data-run-id="${focused}"]`)?.focus();
  }
  markRunRows();
}

// More of a run's events from the history, taken into its record. The times of such a run are the
// server's clock, which is this machine's clock too: the server only listens on 127.0.0.1.
function feed(record, summary, events) {
  events.forEach((event) => applyEvent(record, event, false));
  record.seen += events.length;
  record.status = summary.status;
  if (summary.status === "running") return;
  if (summary.status === "interrupted") Object.assign(record, { error: "The server stopped before this run finished.", running: {} });
  const lastStep = Math.max(0, ...record.steps.map((step) => step.started_at + step.took_ms - summary.started_at));
  record.endedAt = summary.started_at + (summary.took_ms ?? lastStep);   // an interrupted run has no length: it ends with its last step
}

async function openRun(runId) {
  const { run: summary, events } = await api(`/api/rag/runs/${runId}`);
  const record = Object.assign(newRun(summary.question, summary.started_at), { id: summary.run_id, caller: summary.caller });
  feed(record, summary, events);
  show(record);
  watch(record);
}

async function watch(record) {   // while the run is on screen and still going: its new events, every second
  while (run === record && record.status === "running") {
    await new Promise((resolve) => setTimeout(resolve, 1000));
    if (run !== record) return;
    try {
      const { run: summary, events } = await api(`/api/rag/runs/${record.id}?after=${record.seen}`);
      feed(record, summary, events);
    } catch { continue; }                                     // no answer from the server: try again in a second
    if (run === record) renderTrace();
  }
  loadRuns().catch(() => {});
}

// ── start ──────────────────────────────────────────────────────────────────

// The clocks and bars of a run that is going move twice a second. A run that has ended has none.
setInterval(() => {
  liveTimers.forEach(([node, since]) => { node.textContent = seconds(Date.now() - since); });
  if (liveTimers.length) layoutBars();                        // the time scale grows while the run goes on
}, 500);

// The list of runs is read again every three seconds while the Runs tab is the one open.
setInterval(() => {
  if ($("tab-runs").classList.contains("is-active") && !document.hidden) loadRuns().catch(() => {});
}, 3000);

checkHealth();
loadDocuments().catch((error) => toast(error.message, true));
loadRuns().catch(() => {});
