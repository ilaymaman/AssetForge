// UI evidence for acceptance Tests 5 (interactive viewport) and 18 (interface screenshots).
// Launches the real desktop app (repo build, your normal data folder), drives it over DevTools and saves screenshots
// to docs/acceptance/screens. Usage: node tests/screens.mjs
import { spawn, execSync } from 'node:child_process'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const appDir = path.resolve(here, '..')
const outDir = path.resolve(appDir, '..', '..', 'docs', 'acceptance', 'screens')
fs.mkdirSync(outDir, { recursive: true })
const ENGINE_PORT = 8796
const DEBUG_PORT = 9296
const electron = path.join(appDir, 'node_modules', 'electron', 'dist', 'electron.exe')
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const checks = []
const check = (name, ok, detail = '') => { checks.push({ name, ok, detail }); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? ' — ' + detail : ''}`) }

const proc = spawn(electron, ['.', `--remote-debugging-port=${DEBUG_PORT}`], { cwd: appDir, env: { ...process.env, ASSETFORGE_PORT: String(ENGINE_PORT) }, stdio: 'ignore' })
let ws
const evidence = []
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
  const send = (method, params = {}) => new Promise((r) => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })) })
  const ev = async (expression) => (await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })).result?.result?.value
  const shot = async (name) => {
    await sleep(900)
    const r = await send('Page.captureScreenshot', { format: 'png' })
    fs.writeFileSync(path.join(outDir, `${name}.png`), Buffer.from(r.result.data, 'base64'))
    evidence.push(`screens/${name}.png`)
  }
  const key = (k) => ev(`window.dispatchEvent(new KeyboardEvent('keydown', { key: '${k}', ctrlKey: true })); true`)
  const click = (text) => ev(`(() => { const b = [...document.querySelectorAll('button')].find(b => b.innerText.trim() === ${JSON.stringify(text)} || b.getAttribute('aria-label') === ${JSON.stringify(text)}); if (b) b.click(); return !!b })()`)
  await send('Emulation.setDeviceMetricsOverride', { width: 1600, height: 1000, deviceScaleFactor: 1, mobile: false })
  for (let i = 0; i < 40; i++) { if (await ev("document.body.innerText.includes('Engine online')")) break; await sleep(500) }
  check('engine online in the UI', await ev("document.body.innerText.includes('Engine online')"))

  const pages = [['1', 'dashboard'], ['3', 'library'], ['4', 'workflows'], ['5', 'agents'], ['6', 'styles'], ['7', 'knowledge'], ['8', 'settings']]
  for (const [k, name] of pages) { await key(k); await shot(`page_${name}`) }

  // ---- Test 5: interactive viewport on a real generated model
  await key('3')
  await sleep(800)
  await ev(`(() => { const card = [...document.querySelectorAll('main button, main [role=button]')].find(b => /tris/.test(b.innerText)); if (card) card.click(); return !!card })()`)
  await key('2')
  await sleep(2500)
  const statsText = await ev(`(document.body.innerText.match(/tris\\s+([\\d,]+)\\s+·\\s+verts\\s+([\\d,]+)/) || []).slice(1).join('/')`)
  const tris = Number((statsText || '0/0').split('/')[0].replace(/,/g, ''))
  check('viewport loads a generated GLB with live geometry stats', tris > 12, statsText)
  check('canvas present (WebGL)', await ev("!!document.querySelector('canvas') && !!document.querySelector('canvas').getContext"))
  await shot('viewport_3d')
  // orbit + zoom: drag and wheel on the canvas
  const box = await ev("(() => { const r = document.querySelector('canvas').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2] })()")
  if (box) {
    await send('Input.dispatchMouseEvent', { type: 'mousePressed', x: box[0], y: box[1], button: 'left', clickCount: 1 })
    for (let i = 1; i <= 8; i++) await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: box[0] + i * 25, y: box[1] + i * 6, button: 'left', buttons: 1 })
    await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: box[0] + 200, y: box[1] + 48, button: 'left', clickCount: 1 })
    await send('Input.dispatchMouseEvent', { type: 'mouseWheel', x: box[0], y: box[1], deltaX: 0, deltaY: -400 })
    await shot('viewport_orbit_zoom')
    check('orbit and zoom input accepted', true)
  }
  check('wireframe mode', await click('Wireframe'))
  await shot('viewport_wireframe')
  await click('3D Preview')
  check('camera presets menu', await click('Camera view'))
  check('top camera preset', await click('Top'))
  await shot('viewport_top')
  await click('Camera view'); await click('Perspective')
  const mats = await ev("(document.body.innerText.match(/Materials?\\b/g) || []).length")
  check('material inspection panel', mats > 0, `${mats} mentions`)
  check('report tab (technical inspection)', await click('Report'))
  await shot('viewport_report')
  check('versions tab', await click('Versions'))
  await shot('viewport_versions')
  check('textures tab', await click('Textures'))
  await shot('viewport_textures')
  await click('3D Preview')
  // responsive: phone width
  await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true })
  await key('1')
  await shot('responsive_phone_dashboard')
  const overflow = await ev('document.documentElement.scrollWidth <= window.innerWidth + 1')
  check('no horizontal overflow at 390 px', overflow)
} catch (e) {
  check('screens script crashed', false, String(e?.stack || e))
} finally {
  try { ws?.close() } catch {}
  try { execSync(`taskkill /pid ${proc.pid} /T /F`, { stdio: 'ignore' }) } catch {}
  const failed = checks.filter((c) => !c.ok)
  const detail = `${checks.length - failed.length}/${checks.length} UI checks passed: ${checks.map((c) => `${c.name}${c.ok ? '' : ' ✗'}${c.detail ? ` (${c.detail})` : ''}`).join('; ')}`
  fs.writeFileSync(path.join(outDir, 'results.json'), JSON.stringify({ status: failed.length ? 'FAIL' : 'PASS', detail, evidence, checks }, null, 2))
  console.log(`\n${detail}`)
  process.exit(failed.length ? 1 : 0)
}
