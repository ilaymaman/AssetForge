// Clean-install acceptance test (Milestone 10): runs the *packaged* app (dist/win-unpacked) with an empty profile and
// empty data folder, goes through first-run runtime setup in the UI, then generates a real asset through the engine.
// Requires: `npm run pack` first, a system Python 3.11+, Blender, and internet access for the one-time pip install.
// Usage: node tests/clean-install.mjs [--keep]
import { spawn, execSync } from 'node:child_process'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const exe = path.resolve(here, '..', 'dist', 'win-unpacked', 'AssetForge AI.exe')
const ENGINE_PORT = 8797
const DEBUG_PORT = 9297
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const results = []
const t0 = Date.now()
const check = (name, ok, detail = '') => { results.push({ name, ok, detail }); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? ' — ' + detail : ''}  (${((Date.now() - t0) / 1000).toFixed(1)}s)`) }

if (!fs.existsSync(exe)) { console.error(`Packaged app not found: ${exe}\nRun: npm run pack`); process.exit(2) }
const root = fs.mkdtempSync(path.join(os.tmpdir(), 'af-clean-'))
const env = { ...process.env, ASSETFORGE_PORT: String(ENGINE_PORT), ASSETFORGE_USER_DATA: path.join(root, 'profile'), ASSETFORGE_DATA: path.join(root, 'data') }
const proc = spawn(exe, [`--remote-debugging-port=${DEBUG_PORT}`], { env, stdio: 'ignore' })
let ws
try {
  let page
  for (let i = 0; i < 80 && !page; i++) {
    try { page = (await (await fetch(`http://127.0.0.1:${DEBUG_PORT}/json/list`)).json()).find((t) => t.type === 'page' && t.url.startsWith('app://')) } catch {}
    await sleep(500)
  }
  check('packaged app opens its window', !!page, page?.url)
  ws = new WebSocket(page.webSocketDebuggerUrl)
  let id = 0
  const pending = new Map()
  ws.onmessage = (m) => { const d = JSON.parse(m.data); pending.get(d.id)?.(d); pending.delete(d.id) }
  await new Promise((r) => (ws.onopen = r))
  const ev = (expression) => new Promise((r) => { const i = ++id; pending.set(i, (d) => r(d.result?.result?.value)); ws.send(JSON.stringify({ id: i, method: 'Runtime.evaluate', params: { expression, returnByValue: true, awaitPromise: true } })) })

  let rt = await ev('window.assetforge.runtime()')
  for (let i = 0; i < 20 && rt?.phase === 'checking'; i++) { await sleep(300); rt = await ev('window.assetforge.runtime()') }
  check('fresh profile asks for first-run setup', rt?.phase === 'needs-setup', `${rt?.phase} · python ${rt?.pythonVersion}`)
  await sleep(800)
  check('setup screen is shown in the UI', await ev("document.body.innerText.includes('Finish setting up AssetForge')"))
  await ev("[...document.querySelectorAll('button')].find(b => b.innerText.includes('Install runtime')).click(); true")
  let phase = ''
  for (let i = 0; i < 600; i++) {  // up to 10 minutes on slow connections
    rt = await ev('window.assetforge.runtime()')
    phase = rt?.phase
    if (phase === 'ready' || phase === 'error' || phase === 'crashed') break
    await sleep(1000)
  }
  check('runtime installs and the engine starts', phase === 'ready', phase === 'ready' ? '' : `${phase}: ${rt?.error}\n${(rt?.log || []).slice(-15).join('\n')}`)
  check('venv created in the profile, not the install folder', fs.existsSync(path.join(root, 'profile', 'runtime', 'venv', 'Scripts', 'python.exe')))

  const token = await ev('window.assetforge.token')
  const H = { 'X-AssetForge-Token': token, 'Content-Type': 'application/json' }
  const api = (p, init = {}) => fetch(`http://127.0.0.1:${ENGINE_PORT}${p}`, { ...init, headers: H }).then((r) => r.json())
  for (let i = 0; i < 20; i++) { if (await ev("document.body.innerText.includes('Engine online')")) break; await sleep(500) }
  check('UI shows the engine online', await ev("document.body.innerText.includes('Engine online')"))
  const diag = await api('/diagnostics')
  const fails = diag.checks.filter((c) => c.status === 'fail')
  check('diagnostics: no failures on a clean install', fails.length === 0, fails.map((c) => `${c.label}: ${c.detail}`).join('; ') || `${diag.summary.pass} passed`)
  const rb = await api('/roblox')
  check('bundled Roblox plugin is available', rb.plugin_available === true)

  const job = await api('/jobs', { method: 'POST', body: JSON.stringify({ prompt: 'wooden crate', style: 'lowpoly', quality: 'Fast', project: 'Clean install' }) })
  let j = job
  for (let i = 0; i < 300 && !['succeeded', 'failed', 'canceled'].includes(j.status); i++) { await sleep(1000); j = await api(`/jobs/${job.id}`) }
  check('first asset generates on the clean install', j.status === 'succeeded', j.error || j.asset_id)
  if (j.asset_id) {
    const a = await api(`/assets/${j.asset_id}`)
    check('asset has geometry and exports', a.versions?.[0]?.triangles > 0 && !!a.files?.glb && !!a.files?.fbx, `${a.versions?.[0]?.triangles} tris`)
    check('data stays in the chosen data folder', fs.existsSync(path.join(root, 'data', 'assets', j.asset_id)))
  }
} catch (e) {
  check('clean-install test crashed', false, String(e?.stack || e))
} finally {
  try { ws?.close() } catch {}
  try { execSync(`taskkill /pid ${proc.pid} /T /F`, { stdio: 'ignore' }) } catch {}
  await sleep(1500)
  const after = await fetch(`http://127.0.0.1:${ENGINE_PORT}/health`).then(() => 'up').catch(() => 'down')
  check('engine stops with the app', after === 'down', after)
  if (!process.argv.includes('--keep')) { try { fs.rmSync(root, { recursive: true, force: true }) } catch {} } else console.log(`kept ${root}`)
  const failed = results.filter((r) => !r.ok).length
  console.log(`\n${results.length - failed}/${results.length} passed`)
  process.exit(failed ? 1 : 0)
}
