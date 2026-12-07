// Records the Agentic Hardware RAG demo: drives the real app in headless Chrome, with a
// caption band, a visible cursor and four explainer cards laid over it, and saves the
// screen as timestamped JPEG frames (frames/) plus the scene timeline (timeline.json).
// encode.mjs then turns frames + narration into the MP4.
//
// usage: node record.mjs [appUrl]
import { mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs"
import { launch, sleep, here } from "./cdp.mjs"

const APP = process.argv[2] || "http://127.0.0.1:8011/"
const W = 1360, H = 765, BAND = 104           // CSS pixels; x 1920/1360 = a 1920x1080 frame
const Q1 = "Can a process with a sensitivity list contain a wait statement?"
const Q2 = "What is a false path in Vivado timing analysis, and when should I use a multicycle path instead?"

const lines = JSON.parse(readFileSync(here("lines.json"), "utf8"))
const durations = JSON.parse(readFileSync(here("durations.json"), "utf8").replace(/^﻿/, ""))

rmSync(here("frames"), { recursive: true, force: true })
mkdirSync(here("frames"))

// A real device scale factor (not an emulated one): only then are the captured frames 1920x1080.
const page = await launch({ port: 9370, profileDir: here("chrome-profile-record"),
  flags: ["--window-size=1500,900", `--force-device-scale-factor=${(1920 / W).toFixed(7)}`] })
const errors = []
page.on("Runtime.exceptionThrown", (p) => errors.push(p.exceptionDetails?.exception?.description || "exception"))

await page.send("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: 0, mobile: false })
await page.send("Page.navigate", { url: APP })
await sleep(2500)

// ── what is laid over the app ───────────────────────────────────────────────
const CSS = `
html { overflow: hidden !important; }
body { height: calc(100vh - ${BAND}px) !important; min-height: 0 !important; overflow-y: auto !important; }
main { padding-bottom: 720px !important; }   /* room to scroll any part of the trace to the top, also while it is still short */
.pill-warn { display: none !important; }
#demo-layer { position: fixed; inset: 0; z-index: 99999; pointer-events: none; font-family: "Segoe UI", system-ui, sans-serif; }
#demo-band { position: absolute; left: 0; right: 0; bottom: 0; height: ${BAND}px; background: #07173a; display: flex; align-items: center; gap: 28px; padding: 0 44px; box-shadow: 0 -8px 24px rgba(7,23,58,.25); }
#demo-scene { flex: 0 0 170px; color: #c5f99b; font: 600 13px/1.3 Consolas, monospace; letter-spacing: .14em; text-transform: uppercase; }
#demo-caption { flex: 1; color: #fff; font-size: 19px; line-height: 1.42; transition: opacity .3s; }
#demo-card { position: absolute; left: 0; right: 0; top: 0; bottom: ${BAND}px; opacity: 0; transition: opacity .55s; color: #fff;
  background: linear-gradient(115deg, #0b2a72 0%, #14499a 30%, #1a6a9c 55%, #228688 78%, #3a9f78 100%); display: flex; align-items: center; justify-content: center; }
#demo-card.on { opacity: 1; }
#demo-cursor { position: absolute; left: 0; top: 0; width: 26px; height: 26px; transform: translate(680px, 380px); transition: transform .7s cubic-bezier(.3,.7,.2,1), opacity .3s; opacity: 0; filter: drop-shadow(0 2px 3px rgba(0,0,0,.45)); }
.demo-ripple { position: absolute; width: 14px; height: 14px; margin: -7px 0 0 -7px; border-radius: 50%; border: 3px solid #1a6a9c; animation: demo-ripple .55s ease-out forwards; }
@keyframes demo-ripple { to { transform: scale(4.2); opacity: 0; } }

.c-wrap { width: 1120px; }
.c-eyebrow { font: 600 15px Consolas, monospace; letter-spacing: .22em; color: #c5f99b; text-transform: uppercase; }
.c-h1 { font-size: 76px; font-weight: 800; letter-spacing: -.02em; line-height: 1.02; margin: 14px 0 16px; }
.c-h2 { font-size: 40px; font-weight: 800; letter-spacing: -.01em; margin: 10px 0 26px; }
.c-sub { font-size: 27px; font-weight: 500; opacity: .95; margin: 0 0 30px; }
.c-chips { display: flex; flex-wrap: wrap; gap: 12px; }
.c-chips span { padding: 9px 20px; border-radius: 999px; font-size: 18px; font-weight: 600; background: rgba(255,255,255,.14); border: 1px solid rgba(255,255,255,.32); }
.c-chips span.lime { background: #c5f99b; border-color: #c5f99b; color: #0c2a66; }
.c-foot { margin-top: 34px; font-size: 17px; opacity: .85; }

.c-cols { display: grid; grid-template-columns: 1.25fr 1fr; gap: 44px; align-items: center; }
.c-wrap.tight .c-h2 { font-size: 36px; margin: 6px 0 16px; }
.tree { font-size: 17px; }
.tree .node { display: inline-block; margin: 3px 0; padding: 6px 15px; border-radius: 10px; background: rgba(255,255,255,.12); border: 1px solid rgba(255,255,255,.28); opacity: 0; transform: translateY(8px); transition: all .45s; }
.tree.show .node { opacity: 1; transform: none; }
.tree .root { font-weight: 700; font-size: 20px; background: rgba(7,23,58,.55); }
.tree .kids { margin-left: 26px; padding-left: 22px; border-left: 2px solid rgba(255,255,255,.35); display: flex; flex-direction: column; align-items: flex-start; }
.tree .dim { background: transparent; border-style: dashed; opacity: 0; font-size: 15px; }
.tree.show .dim { opacity: .75; }
.tree .node.hl { background: #c5f99b; border-color: #c5f99b; color: #0c2a66; font-weight: 700; box-shadow: 0 8px 24px rgba(197,249,155,.35); }
.stats { display: grid; gap: 16px; }
.stat { padding: 14px 22px; border-radius: 16px; background: rgba(7,23,58,.5); border: 1px solid rgba(255,255,255,.2); }
.stat b { display: block; font-size: 36px; font-weight: 800; color: #c5f99b; line-height: 1.1; }
.stat span { font-size: 17px; opacity: .95; }

.lanes { display: grid; grid-template-columns: 150px 1fr 190px; gap: 22px; align-items: center; }
.lbox { padding: 14px 16px; border-radius: 14px; background: rgba(7,23,58,.55); border: 1px solid rgba(255,255,255,.25); font-size: 17px; font-weight: 700; text-align: center; }
.lane { margin: 10px 0; padding: 14px 18px; border-radius: 14px; background: rgba(255,255,255,.12); border: 1px solid rgba(255,255,255,.3); opacity: .25; transition: all .5s; }
.lane.on { opacity: 1; background: rgba(255,255,255,.18); }
.lane h4 { margin: 0 0 4px; font-size: 19px; }
.lane h4 small { font-weight: 500; font-size: 15px; opacity: .9; margin-left: 8px; }
.lane p { margin: 0; font: 15px/1.4 Consolas, monospace; color: #c5f99b; }
.retry { margin-top: 18px; text-align: center; font-size: 17px; opacity: 0; transition: opacity .5s; }
.retry.on { opacity: 1; }
`

const cursorSvg = `<svg viewBox="0 0 24 24" width="26" height="26"><path d="M4 2l15 9.5-6.6 1.3 4 7.6-2.6 1.4-4-7.7L5 18.6z" fill="#fff" stroke="#0c2a66" stroke-width="1.6" stroke-linejoin="round"/></svg>`

const CARDS = {
  title: `<div class="c-wrap">
    <div class="c-eyebrow">Demo</div>
    <div class="c-h1">Agentic Hardware RAG</div>
    <p class="c-sub">Vectorless retrieval over a hierarchical tree knowledge base</p>
    <div class="c-chips"><span class="lime">No embeddings</span><span class="lime">No vector database</span><span>LangGraph agent</span><span>FPGA · VHDL · Vivado</span></div>
    <p class="c-foot">Real runs · real model · reference documents: the VHDL standard and the AMD Vivado user guides</p>
  </div>`,
  tree: `<div class="c-wrap tight">
    <div class="c-eyebrow">The knowledge base is a tree</div>
    <div class="c-h2">Documents keep their own hierarchy</div>
    <div class="c-cols">
      <div class="tree" id="demo-tree">
        <div class="node root" data-k="root">IEEE 1076-2008 · the VHDL language standard</div>
        <div class="kids">
          <div class="node" data-k="c9">9 · Expressions</div>
          <div class="node" data-k="c10">10 · Sequential statements</div>
          <div class="kids">
            <div class="node" data-k="c10_2">10.2 · Wait statement</div>
            <div class="node dim">… 13 more sub-sections</div>
          </div>
          <div class="node" data-k="c11">11 · Concurrent statements</div>
          <div class="kids">
            <div class="node" data-k="c11_3">11.3 · Process statement</div>
            <div class="node dim">… 7 more sub-sections</div>
          </div>
          <div class="node" data-k="c14">14 · Elaboration and execution</div>
          <div class="node dim">… 40 top-level sections in this document</div>
        </div>
      </div>
      <div class="stats">
        <div class="stat"><b>10</b><span>reference documents: two editions of IEEE 1076 and eight AMD Vivado guides</span></div>
        <div class="stat"><b>3,800+</b><span>sections, each stored as its original text with page numbers</span></div>
        <div class="stat"><b>0</b><span>embeddings and vectors: the model navigates the table of contents</span></div>
      </div>
    </div>
  </div>`,
  lanes: `<div class="c-wrap">
    <div class="c-eyebrow">One graph, three lanes</div>
    <div class="c-h2">The agent searches each collection its own way</div>
    <div class="lanes">
      <div class="lbox">Query analyzer<br><small style="font-weight:500;opacity:.85">kind of request, collections</small></div>
      <div>
        <div class="lane" data-l="ref"><h4>Reference lane <small>standards and vendor guides</small></h4><p>knowledge categorizer → tree navigator → section selection → content retrieval</p></div>
        <div class="lane" data-l="ex"><h4>Examples lane <small>the team's earlier designs</small></h4><p>example navigator → example selection → example files</p></div>
        <div class="lane" data-l="err"><h4>Errors lane <small>known errors and their fixes</small></h4><p>errors retrieval, by tool message code or by meaning</p></div>
      </div>
      <div class="lbox">Evidence evaluation<br><small style="font-weight:500;opacity:.85">is the text enough?</small></div>
    </div>
    <div class="retry" id="demo-retry">↺ not enough → retry search, then the reference lane runs again · enough → the original text is returned</div>
  </div>`,
  closing: `<div class="c-wrap">
    <div class="c-eyebrow">Built with</div>
    <div class="c-h1" style="font-size:62px">Agentic Hardware RAG</div>
    <div class="c-chips" style="margin-top:8px"><span class="lime">LangGraph</span><span class="lime">FastAPI</span><span class="lime">Docling</span><span class="lime">DeepEval</span><span>Python</span><span>Tree-structured, vectorless knowledge base</span></div>
    <p class="c-sub" style="margin-top:34px;font-size:23px">Retrieval is scored on a golden dataset of 177 requests</p>
    <p class="c-foot">Built by Nimeth Nimdinu</p>
  </div>`,
}

await page.evaluate(`(() => {
  const style = document.createElement('style'); style.textContent = ${JSON.stringify(CSS)}; document.head.appendChild(style)
  const layer = document.createElement('div'); layer.id = 'demo-layer'
  layer.innerHTML = '<div id="demo-card"></div><div id="demo-cursor">' + ${JSON.stringify(cursorSvg)} + '</div><div id="demo-band"><div id="demo-scene"></div><div id="demo-caption"></div></div>'
  document.body.appendChild(layer)
  const $ = (id) => document.getElementById(id)
  const sc = document.body
  const ease = (t) => t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2
  const animate = (el, to, ms) => new Promise((resolve) => {
    const from = el.scrollTop, t0 = performance.now()
    to = Math.max(0, Math.min(to, el.scrollHeight - el.clientHeight))
    if (Math.abs(to - from) < 2 || ms <= 0) { el.scrollTop = to; return resolve() }
    const step = (now) => { const t = Math.min(1, (now - t0) / ms); el.scrollTop = from + (to - from) * ease(t); t < 1 ? requestAnimationFrame(step) : resolve() }
    requestAnimationFrame(step)
  })
  window.__demo = {
    caption(text, scene) { $('demo-caption').textContent = text; $('demo-scene').textContent = scene || '' },
    card(html) { const c = $('demo-card'); if (html) { c.innerHTML = html; c.classList.add('on') } else c.classList.remove('on') },
    cursor(on) { $('demo-cursor').style.opacity = on ? 1 : 0 },
    cursorTo(x, y) { $('demo-cursor').style.transform = 'translate(' + (x - 4) + 'px,' + (y - 2) + 'px)' },
    ripple(x, y) { const r = document.createElement('div'); r.className = 'demo-ripple'; r.style.left = x + 'px'; r.style.top = y + 'px'; layer.appendChild(r); setTimeout(() => r.remove(), 700) },
    scrollTo(y, ms) { return animate(sc, y, ms) },
    scrollToEl(el, offset, ms) { return animate(sc, el.getBoundingClientRect().top + sc.scrollTop - offset, ms) },
    scrollInside(el, by, ms) { return animate(el, el.scrollTop + by, ms) },
    row(name) { return [...document.querySelectorAll('#trace-list .trace-row')].find((e) => e.querySelector('.trace-name').textContent.trim() === name) },
    output() { return document.querySelectorAll('#trace-detail .trace-section')[1] },
    pre(sectionIndex, blockIndex) { const s = document.querySelectorAll('#trace-detail .trace-section')[sectionIndex]; return s && s.querySelectorAll('.trace-block > pre')[blockIndex] },
  }
})()`)

// ── helpers on this side ────────────────────────────────────────────────────
const js = (v) => JSON.stringify(v)
const demo = (call) => page.evaluate(`Promise.resolve(__demo.${call}).then(() => true)`)

async function clickAt(x, y) {
  await demo(`cursorTo(${x}, ${y})`)
  await page.send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y })
  await sleep(760)
  await demo(`ripple(${x}, ${y})`)
  await page.send("Input.dispatchMouseEvent", { type: "mousePressed", x, y, button: "left", clickCount: 1 })
  await page.send("Input.dispatchMouseEvent", { type: "mouseReleased", x, y, button: "left", clickCount: 1 })
  await sleep(280)
}

async function clickEl(expr, dx = null) {
  const p = await page.evaluate(`(() => { const e = ${expr}; if (!e) return null; const b = e.getBoundingClientRect(); return JSON.stringify({ x: b.left + ${dx === null ? "b.width / 2" : dx}, y: b.top + b.height / 2 }) })()`)
  if (!p) throw new Error("not found: " + expr)
  const { x, y } = JSON.parse(p)
  if (y < 0 || y > H - BAND) throw new Error(`off screen (y=${Math.round(y)}): ${expr}`)
  await clickAt(Math.round(x), Math.round(y))
}

async function type(text, perChar = 34) {
  for (const ch of text) {
    await page.send("Input.insertText", { text: ch })
    await sleep(perChar)
  }
}

async function waitFor(expr, what, timeout = 120000) {
  const t = Date.now()
  while (Date.now() - t < timeout) {
    if (await page.evaluate(`!!(${expr})`)) return
    await sleep(200)
  }
  throw new Error("timed out waiting for " + what)
}
const runGoing = `!document.querySelector('#ask-stop').hidden`
const runDone = `document.querySelector('#ask-stop').hidden && /model calls/.test(document.querySelector('#trace-detail .meta')?.textContent || '')`
const traceTop = () => demo(`scrollToEl(document.querySelector('#ask-run'), 12, 650)`)
const showOutput = (offset = 150, ms = 900) => demo(`scrollToEl(__demo.output(), ${offset}, ${ms})`)

// ── screen capture ──────────────────────────────────────────────────────────
const frames = []
let t0 = 0
page.on("Page.screencastFrame", (p) => {
  page.send("Page.screencastFrameAck", { sessionId: p.sessionId })
  const file = String(frames.length).padStart(5, "0") + ".jpg"
  writeFileSync(here("frames", file), Buffer.from(p.data, "base64"))
  frames.push({ file, t: p.metadata.timestamp })
})

const timeline = []
async function scene(id, actions) {
  const line = lines.find((l) => l.id === id)
  const start = Date.now()
  timeline.push({ id, at: (start - t0) / 1000, speech: durations[id] })
  await demo(`caption(${js(line.caption)}, ${js(line.scene)})`)
  const elapsed = () => (Date.now() - start) / 1000
  const until = async (s) => { const left = s * 1000 - (Date.now() - start); if (left > 0) await sleep(left) }
  await actions({ until, elapsed })
  await until(durations[id] + 0.95)          // 0.35 s before the voice, the line, a short breath after
  console.log(`  ${id.padEnd(10)} at ${timeline.at(-1).at.toFixed(1).padStart(6)} s, lasted ${elapsed().toFixed(1)} s (speech ${durations[id]} s)`)
}

// The first frame is the title card.
await demo(`card(${js(CARDS.title)})`)
await demo(`caption('', 'Title')`)
await sleep(700)
await page.send("Page.startScreencast", { format: "jpeg", quality: 84, maxWidth: 1920, maxHeight: 1080, everyNthFrame: 1 })
t0 = Date.now()
await sleep(400)

await scene("title", async () => {})

await scene("tree", async ({ until }) => {
  await demo(`card(${js(CARDS.tree)})`)
  await sleep(700)
  await page.evaluate(`document.querySelector('#demo-tree').classList.add('show')`)
  await until(3)
})

await scene("navigate", async ({ until }) => {
  const hl = (keys) => page.evaluate(`${js(keys)}.forEach((k) => document.querySelector('#demo-tree [data-k="' + k + '"]').classList.add('hl'))`)
  await until(3.4); await hl(["root"])
  await until(6.0); await hl(["c10", "c11"])
  await until(9.4); await hl(["c10_2", "c11_3"])
})

await scene("ask", async () => {
  await demo(`card(null)`)
  await sleep(650)
  await demo(`cursor(true)`)
  await clickEl(`document.querySelector('[data-tab="ask"]')`)
  await sleep(500)
  await clickEl(`document.querySelector('#question')`, 180)
  await type(Q1)
})

await scene("live", async () => {
  await sleep(500)
  await clickEl(`document.querySelector('#ask-form button[type=submit]')`)
  await waitFor(`!document.querySelector('#ask-run').hidden`, "the trace to appear", 15000)
  await traceTop()
  await waitFor(runDone, "the first run to finish")
})

await scene("navigator", async ({ until }) => {
  await clickEl(`__demo.row('Knowledge categorizer')`, 110)
  await sleep(500)
  await showOutput(260)
  await until(6.2)
  await traceTop()
  await clickEl(`__demo.row('Tree navigator')`, 110)
  await sleep(400)
  await demo(`scrollToEl(document.querySelector('#trace-detail'), 12, 500)`)
  await demo(`scrollInside(__demo.pre(0, 0), 520, 4200)`)
  await until(13.2)
  await showOutput(120)
})

await scene("selection", async ({ until }) => {
  await sleep(300)
  await traceTop()
  await clickEl(`__demo.row('Section selection')`, 110)
  await sleep(400)
  await demo(`scrollInside(__demo.pre(0, 0), 420, 2800)`)
  await until(5.6)
  await showOutput(120)
})

await scene("result", async ({ until }) => {
  await sleep(300)
  await traceTop()
  await clickEl(`__demo.row('Agentic RAG')`, 110)
  await sleep(600)
  await showOutput(20, 1100)
  await until(5.2)
  await demo(`scrollInside(__demo.pre(1, 1), 330, 5200)`)
})

await scene("second", async () => {
  await demo(`scrollTo(0, 800)`)
  await clickEl(`document.querySelector('#question')`, 180)
  await page.evaluate(`document.querySelector('#question').select()`)
  await sleep(250)
  await type(Q2, 26)
  await sleep(350)
  await clickEl(`document.querySelector('#ask-form button[type=submit]')`)
  await waitFor(runGoing, "the second run to start", 15000)
  await traceTop()
  await waitFor(runDone, "the second run to finish")
})

await scene("second2", async ({ until }) => {
  await sleep(300)
  await clickEl(`__demo.row('Knowledge categorizer')`, 110)
  await sleep(400)
  await showOutput(260)
  await until(5.0)
  await traceTop()
  await clickEl(`__demo.row('Agentic RAG')`, 110)
  await sleep(500)
  await showOutput(20, 1000)
})

await scene("lanes", async ({ until }) => {
  await demo(`cursor(false)`)
  await demo(`card(${js(CARDS.lanes)})`)
  const on = (l) => page.evaluate(`document.querySelector('#demo-card [data-l="${l}"]').classList.add('on')`)
  await until(1.0); await on("ref")
  await until(3.6); await on("ex")
  await until(7.6); await on("err")
  await until(12.6); await page.evaluate(`document.querySelector('#demo-retry').classList.add('on')`)
})

await scene("runs", async ({ until }) => {
  await page.evaluate(`document.body.scrollTop = 0`)
  await demo(`card(null)`)
  await sleep(650)
  await demo(`cursor(true)`)
  await clickEl(`document.querySelector('[data-tab="runs"]')`)
  await sleep(1400)
  await until(4.2)
  await clickEl(`document.querySelector('#run-rows tr')`, 420)
  await sleep(900)
  await traceTop()
  await until(8.6)
  await clickEl(`__demo.row('Tree navigator')`, 110)
  await sleep(400)
  await demo(`scrollInside(__demo.pre(0, 0), 380, 3600)`)
})

await scene("closing", async () => {
  await demo(`cursor(false)`)
  await demo(`card(${js(CARDS.closing)})`)
})
await sleep(900)

await page.send("Page.stopScreencast")
await sleep(400)

// The size of a frame, read from the JPEG itself.
const first = readFileSync(here("frames", frames[0].file))
let size = "?"
for (let i = 2; i < first.length - 9; ) {
  if (first[i] !== 0xff) break
  const marker = first[i + 1], len = first.readUInt16BE(i + 2)
  if (marker >= 0xc0 && marker <= 0xc3) { size = first.readUInt16BE(i + 7) + "x" + first.readUInt16BE(i + 5); break }
  i += 2 + len
}

const total = (Date.now() - t0) / 1000
writeFileSync(here("frames.json"), JSON.stringify({ t0: t0 / 1000, total, size, frames: frames.map((f) => ({ file: f.file, t: +(f.t - t0 / 1000).toFixed(3) })) }))
writeFileSync(here("timeline.json"), JSON.stringify({ total, scenes: timeline }, null, 2))
console.log(`recorded ${frames.length} frames of ${size}, ${total.toFixed(1)} s; page errors: ${errors.length}`, errors.slice(0, 3))
page.close()
process.exit(0)
