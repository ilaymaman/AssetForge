// Regression test: another process already owns the engine port (e.g. a dev engine on 8765).
// The app must not flap between "Starting the engine…" and ready; it must start its own engine on a free port.
// Usage: node tests/port-conflict.mjs
import { spawn, execSync } from 'node:child_process'
import fs from 'node:fs'
import http from 'node:http'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const appDir = path.resolve(here, '..')
const PREFERRED = 8794
const DEBUG_PORT = 9294
const electron = path.join(appDir, 'node_modules', 'electron', 'dist', 'electron.exe')
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const results = []
const check = (name, ok, detail = '') => { results.push(ok); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? ' — ' + detail : ''}`) }

// an impostor that answers /health like an engine but is not the app's engine
const impostor = http.createServer((req, res) => { res.setHeader('content-type', 'application/json'); res.end(JSON.stringify({ ok: true, version: 'impostor' })) })
await new Promise((r) => impostor.listen(PREFERRED, '127.0.0.1', r))

const proc = spawn(electron, ['.', `--remote-debugging-port=${DEBUG_PORT}`], { cwd: appDir, env: { ...process.env, ASSETFORGE_PORT: String(PREFERRED), ASSETFORGE_USER_DATA: fs.mkdtempSync(path.join(os.tmpdir(), 'af-port-')) }, stdio: 'ignore' })
let ws
try {
  let page
  for (let i = 0; i < 80 && !page; i++) {
    try { page = (await (await fetch(`http://127.0.0.1:${DEBUG_PORT}/json/list`)).json()).find((t) => t.type === 'page' && t.url.startsWith('app://')) } catch {}
    await sleep(500)
  }
  ws = new WebSocket(page.webSocketDebuggerUrl)
  let id = 0
  const pending = new Map()
  ws.onmessage = (m) => { const d = JSON.parse(m.data); pending.get(d.id)?.(d); pending.delete(d.id) }
  await new Promise((r) => (ws.onopen = r))
  const ev = (expression) => new Promise((r) => { const i = ++id; pending.set(i, (d) => r(d.result?.result?.value)); ws.send(JSON.stringify({ id: i, method: 'Runtime.evaluate', params: { expression, returnByValue: true, awaitPromise: true } })) })

  const url = await ev('window.assetforge.engineUrl')
  check('app moves off the occupied port', url && !url.endsWith(`:${PREFERRED}`), url)
  let phase = ''
  for (let i = 0; i < 60 && phase !== 'ready'; i++) { phase = await ev('window.assetforge.runtime().then(r => r.phase)'); await sleep(500) }
  check('engine becomes ready', phase === 'ready', phase)
  // stability: no flapping back to "starting" over 12 s
  const seen = new Set()
  for (let i = 0; i < 24; i++) { seen.add(await ev('window.assetforge.runtime().then(r => r.phase)')); await sleep(500) }
  check('stays ready (no setup-screen loop)', seen.size === 1 && seen.has('ready'), [...seen].join(','))
  check('setup overlay is gone', !(await ev("document.body.innerText.includes('Starting the engine')")))
  for (let i = 0; i < 20; i++) { if (await ev("document.body.innerText.includes('Engine online')")) break; await sleep(500) }
  check('UI talks to its own engine', await ev("document.body.innerText.includes('Engine online')"))
} catch (e) {
  check('port-conflict test crashed', false, String(e?.stack || e))
} finally {
  try { ws?.close() } catch {}
  try { execSync(`taskkill /pid ${proc.pid} /T /F`, { stdio: 'ignore' }) } catch {}
  impostor.close()
  const failed = results.filter((r) => !r).length
  console.log(`\n${results.length - failed}/${results.length} passed`)
  process.exit(failed ? 1 : 0)
}
