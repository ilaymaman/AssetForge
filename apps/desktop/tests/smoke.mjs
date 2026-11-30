// Desktop security + startup smoke test. Launches the real Electron app on spare ports and checks it via DevTools.
// Usage: node tests/smoke.mjs        (exits non-zero on any failure)
import { spawn, execSync } from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const appDir = path.resolve(here, '..')
const ENGINE_PORT = 8799
const DEBUG_PORT = 9299
const electron = path.join(appDir, 'node_modules', 'electron', 'dist', process.platform === 'win32' ? 'electron.exe' : 'electron')
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const results = []
const check = (name, ok, detail = '') => { results.push({ name, ok, detail }); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? ' — ' + detail : ''}`) }

const proc = spawn(electron, ['.', `--remote-debugging-port=${DEBUG_PORT}`], { cwd: appDir, env: { ...process.env, ASSETFORGE_PORT: String(ENGINE_PORT), ASSETFORGE_USER_DATA: fs.mkdtempSync(path.join(os.tmpdir(), 'af-smoke-')), ASSETFORGE_DATA: fs.mkdtempSync(path.join(os.tmpdir(), 'af-smoke-data-')) }, stdio: 'ignore' })
let ws
try {
  let page
  for (let i = 0; i < 80 && !page; i++) {
    try { page = (await (await fetch(`http://127.0.0.1:${DEBUG_PORT}/json/list`)).json()).find((t) => t.type === 'page' && t.url.startsWith('app://')) } catch {}
    await sleep(500)
  }
  check('window loads app://assetforge', !!page, page?.url)
  ws = new WebSocket(page.webSocketDebuggerUrl)
  let id = 0
  const pending = new Map()
  ws.onmessage = (m) => { const d = JSON.parse(m.data); pending.get(d.id)?.(d); pending.delete(d.id) }
  await new Promise((r) => (ws.onopen = r))
  const ev = (expression) => new Promise((r) => { const i = ++id; pending.set(i, (d) => r(d.result?.result?.value)); ws.send(JSON.stringify({ id: i, method: 'Runtime.evaluate', params: { expression, returnByValue: true, awaitPromise: true } })) })

  // engine health (started by the app)
  let health = 0
  for (let i = 0; i < 40 && health !== 200; i++) { try { health = (await fetch(`http://127.0.0.1:${ENGINE_PORT}/health`)).status } catch {} await sleep(500) }
  check('engine started by the app', health === 200)
  const noToken = await fetch(`http://127.0.0.1:${ENGINE_PORT}/jobs`).then((r) => r.status).catch(() => 0)
  check('engine rejects requests without the launch token', noToken === 401, `status ${noToken}`)

  check('no Node.js in the renderer', await ev("typeof require === 'undefined' && typeof process === 'undefined' && typeof module === 'undefined'"))
  const keys = await ev('JSON.stringify(Object.keys(window.assetforge || {}).sort())')
  check('preload exposes only the narrow bridge', keys === JSON.stringify(['desktop', 'engineLog', 'engineUrl', 'openDataFolder', 'checkForUpdates', 'installUpdate', 'openPythonDownload', 'recheckRuntime', 'restartEngine', 'runtime', 'setupRuntime', 'token', 'updateStatus', 'version'].sort()), keys)
  check('bridge object is frozen', await ev("Object.isFrozen(window.assetforge)"))
  const trav = await ev("fetch('app://assetforge/..%2F..%2Fpackage.json').then(r => r.status).catch(() => 'blocked')")
  check('app:// path traversal refused', trav === 403 || trav === 404 || trav === 'blocked', String(trav))
  check('CSP header present on the UI', await ev("fetch('app://assetforge/index.html').then(r => (r.headers.get('content-security-policy') || '').includes(\"script-src 'self'\"))"))
  check('window.open is denied', await ev("window.open('https://example.com') === null"))
  await ev("location.href = 'https://example.com'; true")
  await sleep(1500)
  check('external navigation is blocked', String(await ev('location.href')).startsWith('app://assetforge'))
  for (let i = 0; i < 20; i++) { if (await ev("document.body.innerText.includes('Engine online')")) break; await sleep(500) }
  check('UI reaches the engine through the token', await ev("document.body.innerText.includes('Engine online')"))
  // open the Library page explicitly (the app restores the last page) and allow for the code-split chunk
  await ev("window.dispatchEvent(new KeyboardEvent('keydown', { key: '3', ctrlKey: true })); true")
  let lib = false
  for (let i = 0; i < 30 && !lib; i++) { lib = await ev("/\\d[\\d,]* tris|No assets yet|No assets match/.test(document.body.innerText)"); if (!lib) await sleep(300) }
  check('library renders', lib)
  // crash recovery: kill the engine process; the app's watchdog must bring it back
  const pidLine = execSync('netstat -ano -p tcp').toString().split(/\r?\n/).find((l) => l.includes(`127.0.0.1:${ENGINE_PORT}`) && l.includes('LISTENING'))
  const enginePid = pidLine?.trim().split(/\s+/).pop()
  if (enginePid) execSync(`taskkill /pid ${enginePid} /F`, { stdio: 'ignore' })
  await sleep(1000)
  let back = 0
  for (let i = 0; i < 40 && back !== 200; i++) { try { back = (await fetch(`http://127.0.0.1:${ENGINE_PORT}/health`)).status } catch {} await sleep(500) }
  check('watchdog restarts a crashed engine', !!enginePid && back === 200, `pid ${enginePid}`)
  check('runtime reports ready after restart', (await ev('window.assetforge.runtime().then(r => r.phase)')) === 'ready')
} catch (e) {
  check('smoke test crashed', false, String(e))
} finally {
  try { ws?.close() } catch {}
  if (process.platform === 'win32') { try { execSync(`taskkill /pid ${proc.pid} /T /F`, { stdio: 'ignore' }) } catch {} } else proc.kill()
  await sleep(1500)
  const after = await fetch(`http://127.0.0.1:${ENGINE_PORT}/health`).then(() => 'up').catch(() => 'down')
  check('engine stops with the app', after === 'down', after)
  const failed = results.filter((r) => !r.ok).length
  console.log(`\n${results.length - failed}/${results.length} passed`)
  process.exit(failed ? 1 : 0)
}
