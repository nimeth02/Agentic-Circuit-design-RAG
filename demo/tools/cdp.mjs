// Minimal Chrome DevTools Protocol helper shared by the demo scripts.
import { spawn } from "node:child_process"
import path from "node:path"

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

export async function launch({ port, profileDir, flags = [] }) {
  const chrome = spawn(
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    [
      "--headless=new",
      "--no-first-run",
      "--hide-scrollbars",
      "--autoplay-policy=no-user-gesture-required",
      "--disable-background-timer-throttling",
      "--disable-renderer-backgrounding",
      "--disable-backgrounding-occluded-windows",
      `--remote-debugging-port=${port}`,
      `--user-data-dir=${profileDir}`,
      ...flags,
      "about:blank",
    ],
    { stdio: "ignore" },
  )
  let target
  for (let i = 0; i < 60 && !target; i++) {
    await sleep(300)
    try {
      target = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find((t) => t.type === "page")
    } catch {}
  }
  if (!target) throw new Error("chrome did not start")

  const ws = new WebSocket(target.webSocketDebuggerUrl)
  await new Promise((r) => (ws.onopen = r))
  let id = 0
  const pending = new Map()
  const listeners = new Map()
  ws.onmessage = (m) => {
    const msg = JSON.parse(m.data)
    if (msg.id && pending.has(msg.id)) {
      pending.get(msg.id)(msg)
      pending.delete(msg.id)
    } else if (msg.method) {
      for (const fn of listeners.get(msg.method) || []) fn(msg.params)
    }
  }
  const send = (method, params = {}) =>
    new Promise((resolve) => {
      const i = ++id
      pending.set(i, resolve)
      ws.send(JSON.stringify({ id: i, method, params }))
    })
  const on = (method, fn) => listeners.set(method, [...(listeners.get(method) || []), fn])
  const evaluate = async (expression) => {
    const r = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true })
    if (r.result?.exceptionDetails) {
      throw new Error("page error: " + JSON.stringify(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails).slice(0, 600))
    }
    return r.result?.result?.value
  }
  const close = () => {
    try { ws.close() } catch {}
    chrome.kill()
  }
  await send("Page.enable")
  await send("Runtime.enable")
  return { send, on, evaluate, close }
}

export const here = (...p) => path.join(import.meta.dirname, ...p)
