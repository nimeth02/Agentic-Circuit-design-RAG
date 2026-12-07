// Checks a finished demo MP4 by playing it in Chrome: duration and size, stills at given
// times (saved as verify-<t>.jpg), and where speech starts and stops in the audio track.
// usage: node verify.mjs <file.mp4> <t1,t2,...>
import { createServer } from "node:http"
import { createReadStream, statSync, writeFileSync } from "node:fs"
import path from "node:path"
import { launch, here } from "./cdp.mjs"

const file = path.resolve(process.argv[2])
const times = (process.argv[3] || "").split(",").filter(Boolean).map(Number)
const size = statSync(file).size

const server = createServer((req, res) => {
  if (req.url === "/") return res.writeHead(200, { "Content-Type": "text/html" }).end("<!doctype html><body></body>")
  const range = /bytes=(\d+)-(\d*)/.exec(req.headers.range || "")
  const start = range ? Number(range[1]) : 0, end = range && range[2] ? Number(range[2]) : size - 1
  res.writeHead(range ? 206 : 200, { "Content-Type": "video/mp4", "Accept-Ranges": "bytes", "Content-Length": end - start + 1,
    ...(range ? { "Content-Range": `bytes ${start}-${end}/${size}` } : {}) })
  createReadStream(file, { start, end }).pipe(res)
})
await new Promise((r) => server.listen(9390, "127.0.0.1", r))

const page = await launch({ port: 9391, profileDir: here("chrome-profile-verify") })
await page.send("Page.navigate", { url: "http://127.0.0.1:9390/" })
await new Promise((r) => setTimeout(r, 800))

const info = JSON.parse(await page.evaluate(`(async () => {
  const v = document.createElement('video'); v.muted = true; v.preload = 'auto'; v.src = '/video.mp4'; document.body.appendChild(v); window.v = v
  await new Promise((res, rej) => { v.onloadedmetadata = res; v.onerror = () => rej(new Error('cannot load: ' + (v.error && v.error.message))) })
  if (!isFinite(v.duration)) { v.currentTime = 1e9; await new Promise((r) => (v.onseeked = r)) }   // a recording's length is known once its end is read
  return JSON.stringify({ duration: v.duration, w: v.videoWidth, h: v.videoHeight, seekable: v.seekable.length ? v.seekable.end(0) : 0 })
})()`))
console.log("video:", JSON.stringify(info), `${(size / 1048576).toFixed(1)} MB`)

for (const t of times) {
  const b64 = await page.evaluate(`(async () => {
    v.currentTime = ${t}
    await new Promise((r) => (v.onseeked = r))
    await new Promise((r) => setTimeout(r, 150))
    const c = document.createElement('canvas'); c.width = v.videoWidth; c.height = v.videoHeight
    c.getContext('2d').drawImage(v, 0, 0)
    return c.toDataURL('image/jpeg', 0.92).split(',')[1]
  })()`)
  writeFileSync(here(`verify-${t}.jpg`), Buffer.from(b64, "base64"))
}
if (times.length) console.log("stills saved for", times.join(", "))

const speech = JSON.parse(await page.evaluate(`(async () => {
  const ac = new AudioContext()
  const buf = await ac.decodeAudioData(await (await fetch('/video.mp4')).arrayBuffer())
  const data = buf.getChannelData(0), win = Math.round(buf.sampleRate * 0.1), segs = []
  let on = false, startT = 0, quiet = 0
  for (let i = 0; i + win <= data.length; i += win) {
    let sum = 0; for (let k = i; k < i + win; k++) sum += data[k] * data[k]
    const loud = Math.sqrt(sum / win) > 0.004, t = i / buf.sampleRate
    if (loud) { if (!on) { on = true; startT = t } quiet = 0 }
    else if (on && ++quiet >= 7) { segs.push([+startT.toFixed(1), +(t - 0.6).toFixed(1)]); on = false }   // 0.7 s of silence ends a line
  }
  if (on) segs.push([+startT.toFixed(1), +buf.duration.toFixed(1)])
  return JSON.stringify({ audioSeconds: +buf.duration.toFixed(1), channels: buf.numberOfChannels, rate: buf.sampleRate, segs })
})()`))
console.log(`audio: ${speech.audioSeconds} s, ${speech.channels} ch, ${speech.rate} Hz, ${speech.segs.length} spoken stretches`)
console.log(speech.segs.map(([a, b]) => `${a}-${b}`).join("  "))
page.close()
server.close()
process.exit(0)
