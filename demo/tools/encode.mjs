// Turns the recording (frames/ + frames.json + timeline.json) and the narration (audio/*.wav)
// into one MP4, using Chrome itself as the encoder: a page replays the frames on a canvas at
// their recorded times, plays each narration line at its cue, and MediaRecorder writes
// H.264 + AAC. It runs in real time, so it takes as long as the video.
//
// usage: node encode.mjs <out.mp4> [--mute]      --mute: captions only, no voice
import { createServer } from "node:http"
import { createReadStream, createWriteStream, existsSync, readFileSync, statSync } from "node:fs"
import path from "node:path"
import { launch, sleep, here } from "./cdp.mjs"

const out = path.resolve(process.argv[2] || here("demo.mp4"))
const mute = process.argv.includes("--mute")
const FPS = 25
const PORT = 9380

const rec = JSON.parse(readFileSync(here("frames.json"), "utf8"))
const timeline = JSON.parse(readFileSync(here("timeline.json"), "utf8"))
const lines = JSON.parse(readFileSync(here("lines.json"), "utf8"))
const extra = existsSync(here("extra-cues.json")) ? JSON.parse(readFileSync(here("extra-cues.json"), "utf8")) : []

// A narration line starts 0.35 s into its scene. Extra cues (lines spoken inside a scene) give
// their own start time and replace the caption on screen from then until `until`.
const audio = [
  ...timeline.scenes.map((s) => ({ id: s.id, at: s.at + 0.35 })),
  ...extra.map((c) => ({ id: c.id, at: c.at })),
].filter((a) => existsSync(here("audio", a.id + ".wav")))
const overrides = extra.map((c) => ({ from: c.at - 0.25, to: c.until, text: lines.find((l) => l.id === c.id).caption }))

// The video opens on the first frame that has its caption. The encoder spends its bit budget on
// the opening picture and then skips frames for about five seconds, so a caption that arrives
// half a second in would only show after that pause; a picture that does not change hides it.
const frames = rec.frames.slice()
if (frames.length > 1 && frames[1].t < 1) frames.shift()
frames[0] = { ...frames[0], t: 0 }
const manifest = { fps: FPS, total: rec.total, frames, audio: mute ? [] : audio, overrides }

const PAGE = `<!doctype html><meta charset="utf-8"><body style="margin:0;background:#000"><canvas width="1920" height="1080"></canvas><script type="module">
const m = await (await fetch('/manifest.json')).json()
const canvas = document.querySelector('canvas'), g = canvas.getContext('2d', { alpha: false })
window.__state = { phase: 'loading', t: 0, drawn: 0, late: 0 }
try {
  const ac = new AudioContext({ sampleRate: 48000 }); await ac.resume()
  const dest = ac.createMediaStreamDestination()
  const keepAlive = ac.createGain(); keepAlive.gain.value = 0; const osc = ac.createOscillator(); osc.connect(keepAlive).connect(dest); osc.start()   // the track always carries samples
  const clips = await Promise.all(m.audio.map(async (a) => ({ ...a, buf: await ac.decodeAudioData(await (await fetch('/audio/' + a.id + '.wav')).arrayBuffer()) })))

  const frames = m.frames, cache = new Map()
  const load = async (i) => {
    if (i >= frames.length || cache.has(i)) return
    cache.set(i, null)
    cache.set(i, await createImageBitmap(await (await fetch('/frames/' + frames[i].file)).blob()))
  }
  await Promise.all(Array.from({ length: 40 }, (_, i) => load(i)))

  // Caption replaced for a while: the band's caption area is painted over and the new text set in its place.
  const BAND_TOP = 1080 - 104 * (1920 / 1360), X = 338, WIDTH = 1520, LINE = 38
  const wrap = (text) => { const words = text.split(' '), rows = ['']; for (const w of words) { const trial = rows.at(-1) ? rows.at(-1) + ' ' + w : w; if (g.measureText(trial).width > WIDTH && rows.at(-1)) rows.push(w); else rows[rows.length - 1] = trial } return rows }
  const caption = (text) => {
    g.fillStyle = '#07173a'; g.fillRect(X - 10, BAND_TOP + 1, 1920 - X + 10, 1080 - BAND_TOP)
    g.font = '26.8px "Segoe UI", system-ui, sans-serif'; g.fillStyle = '#fff'; g.textBaseline = 'middle'
    const rows = wrap(text), top = BAND_TOP + (1080 - BAND_TOP - rows.length * LINE) / 2
    rows.forEach((row, i) => g.fillText(row, X + 3.5, top + LINE * (i + 0.5)))
  }

  const type = 'video/mp4;codecs="avc1.42E028,mp4a.40.2"'
  const stream = new MediaStream([...canvas.captureStream(m.fps).getVideoTracks(), ...dest.stream.getAudioTracks()])
  const recorder = new MediaRecorder(stream, { mimeType: type, videoBitsPerSecond: 2_400_000, audioBitsPerSecond: 128_000 })
  const chunks = []
  recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data)
  recorder.onerror = (e) => { window.__state.error = String(e.error || e) }
  const stopped = new Promise((r) => (recorder.onstop = r))

  g.drawImage(cache.get(0), 0, 0, 1920, 1080)
  recorder.start(1000)
  const start = performance.now(), acStart = ac.currentTime + 0.05
  clips.forEach((c) => { const s = ac.createBufferSource(); s.buffer = c.buf; s.connect(dest); s.start(acStart + c.at) })
  window.__state.phase = 'recording'

  let cur = 0, shown = -1
  await new Promise((resolve) => {
    const tick = () => {
      const t = (performance.now() - start) / 1000 - 0.05
      while (cur + 1 < frames.length && frames[cur + 1].t <= t) cur++
      let i = cur; while (i > 0 && !cache.get(i)) i--                       // the newest frame that is decoded
      if (i !== cur) window.__state.late++
      const bitmap = cache.get(i)
      if (bitmap) { g.drawImage(bitmap, 0, 0, 1920, 1080); shown = i }
      const o = m.overrides.find((o) => t >= o.from && t < o.to)
      if (o) caption(o.text)
      for (let k = cur + 1; k <= cur + 45; k++) load(k)
      for (const [k, b] of cache) if (k < shown - 1 && b) { b.close(); cache.delete(k) }
      window.__state.t = t; window.__state.drawn++
      t < m.total ? setTimeout(tick, 1000 / m.fps) : resolve()
    }
    tick()
  })
  await new Promise((r) => setTimeout(r, 400))
  recorder.stop(); await stopped
  window.__state.phase = 'uploading'
  const blob = new Blob(chunks, { type })
  const res = await fetch('/upload', { method: 'POST', body: blob })
  window.__state.bytes = blob.size
  window.__state.phase = res.ok ? 'done' : 'upload failed'
} catch (e) { window.__state.error = String(e && e.stack || e) }
</script>`

const server = createServer((req, res) => {
  const url = decodeURIComponent(req.url.split("?")[0])
  if (req.method === "POST" && url === "/upload") {
    const file = createWriteStream(out)
    req.pipe(file)
    file.on("finish", () => res.writeHead(200).end("ok"))
    return
  }
  if (url === "/") return res.writeHead(200, { "Content-Type": "text/html" }).end(PAGE)
  if (url === "/manifest.json") return res.writeHead(200, { "Content-Type": "application/json" }).end(JSON.stringify(manifest))
  const m = url.match(/^\/(frames|audio)\/([\w.-]+)$/)
  const file = m && here(m[1], m[2])
  if (!file || !existsSync(file)) return res.writeHead(404).end()
  res.writeHead(200, { "Content-Type": m[1] === "frames" ? "image/jpeg" : "audio/wav", "Content-Length": statSync(file).size })
  createReadStream(file).pipe(res)
})
await new Promise((r) => server.listen(PORT, "127.0.0.1", r))

console.log(`encoding ${rec.frames.length} frames, ${manifest.audio.length} narration lines, ${rec.total.toFixed(1)} s -> ${out}`)
const page = await launch({ port: 9381, profileDir: here("chrome-profile-encode") })
await page.send("Page.navigate", { url: `http://127.0.0.1:${PORT}/` })

let last = ""
for (;;) {
  await sleep(5000)
  const s = JSON.parse(await page.evaluate(`JSON.stringify(window.__state || {})`))
  if (s.error) { console.log("ERROR in the encoder page:", s.error); break }
  const line = `${s.phase} ${Number(s.t || 0).toFixed(0)} s`
  if (line !== last && (s.phase !== "recording" || Math.floor(s.t / 30) !== Math.floor((parseFloat(last.split(" ")[1]) || -30) / 30))) { console.log(" ", line, `(ticks ${s.drawn}, late ${s.late})`); last = line }
  if (s.phase === "done" || s.phase === "upload failed") { console.log(`${s.phase}: ${(s.bytes / 1048576).toFixed(1)} MB, ${s.drawn} ticks, ${s.late} late`); break }
}
page.close()
server.close()
process.exit(0)
