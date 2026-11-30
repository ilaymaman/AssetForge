/* AssetForge AI — Electron main process.
 *
 * Security model (spec §23):
 *  - contextIsolation: true, nodeIntegration: false, sandbox: true; a narrow preload bridge (preload.cjs)
 *  - UI served from a privileged custom protocol (app://assetforge) with a strict Content-Security-Policy
 *  - new windows denied, navigation outside the app blocked, IPC senders validated
 *  - the engine is spawned by the app, bound to 127.0.0.1, and requires a random per-launch token
 */
'use strict'

const { app, BrowserWindow, protocol, ipcMain, shell, session } = require('electron')
const { spawn, spawnSync } = require('node:child_process')
const net = require('node:net')
const crypto = require('node:crypto')
const fs = require('node:fs')
const path = require('node:path')
const http = require('node:http')

const DEV = process.argv.includes('--dev') || process.env.ASSETFORGE_DEV === '1'
const REPO = path.resolve(__dirname, '..', '..')
const RESOURCES = app.isPackaged ? process.resourcesPath : REPO
const UI_DIR = app.isPackaged ? path.join(process.resourcesPath, 'studio') : path.join(REPO, 'apps', 'studio', 'dist')
const ENGINE_DIR = path.join(RESOURCES, 'engine')
const PREFERRED_PORT = Number(process.env.ASSETFORGE_PORT || 8765)
let PORT = PREFERRED_PORT // may move to a free port at startup (see pickPort)
let ENGINE_URL = `http://127.0.0.1:${PORT}`
const TOKEN = crypto.randomBytes(32).toString('hex')
const LAUNCH_ID = crypto.createHash('sha256').update(TOKEN).digest('hex').slice(0, 16)
const APP_ORIGIN = 'app://assetforge'
const DEV_URL = 'http://localhost:5173'

if (process.env.ASSETFORGE_USER_DATA) app.setPath('userData', process.env.ASSETFORGE_USER_DATA) // clean-install tests

let engine = null
let engineLog = []
let win = null
let stopping = false
let crashes = []
const RUNTIME_DIR = () => path.join(app.getPath('userData'), 'runtime')
const RUNTIME_PY = () => path.join(RUNTIME_DIR(), 'venv', 'Scripts', 'python.exe')
const REQUIREMENTS = path.join(ENGINE_DIR, 'requirements.txt')
// phase: checking | needs-python | needs-setup | installing | starting | ready | crashed | error
const runtime = { phase: 'checking', python: null, pythonVersion: null, log: [], error: null }
const rlog = (line) => { runtime.log.push(line); runtime.log = runtime.log.slice(-300) }

protocol.registerSchemesAsPrivileged([{ scheme: 'app', privileges: { standard: true, secure: true, supportFetchAPI: true, codeCache: true } }])

if (!app.requestSingleInstanceLock()) {
  app.quit()
}

// ----------------------------------------------------------------------------------------------- engine process
const requirementsHash = () => crypto.createHash('sha256').update(fs.readFileSync(REQUIREMENTS)).digest('hex').slice(0, 16)

/** The engine's Python: the dev checkout's venv, else the per-user runtime created by first-run setup. */
function findPython() {
  const dev = path.join(ENGINE_DIR, '.venv', 'Scripts', 'python.exe')
  if (!app.isPackaged && fs.existsSync(dev)) return dev
  const marker = path.join(RUNTIME_DIR(), 'ok.json')
  if (fs.existsSync(RUNTIME_PY()) && fs.existsSync(marker)) {
    try { if (JSON.parse(fs.readFileSync(marker, 'utf8')).requirements === requirementsHash()) return RUNTIME_PY() } catch { /* reinstall */ }
  }
  return null
}

/** A system Python >= 3.11 to create the runtime venv from (py launcher first, then PATH). */
function findBasePython() {
  const candidates = [['py', ['-3.12']], ['py', ['-3.13']], ['py', ['-3.11']], ['py', ['-3']], ['python', []], ['python3', []]]
  for (const [cmd, pre] of candidates) {
    const r = spawnSync(cmd, [...pre, '-c', "import sys;print(sys.executable);print('%d.%d' % sys.version_info[:2])"], { encoding: 'utf8', timeout: 10000, windowsHide: true })
    if (r.status !== 0 || !r.stdout) continue
    const [exe, ver] = r.stdout.trim().split(/\r?\n/)
    const [maj, min] = (ver || '').split('.').map(Number)
    if (maj === 3 && min >= 11 && exe && fs.existsSync(exe.trim())) return { exe: exe.trim(), version: ver }
  }
  return null
}

function checkRuntime() {
  runtime.error = null
  if (findPython()) { runtime.phase = 'starting'; return true }
  const base = findBasePython()
  runtime.python = base ? base.exe : null
  runtime.pythonVersion = base ? base.version : null
  runtime.phase = base ? 'needs-setup' : 'needs-python'
  return false
}

function run(cmd, args) {
  return new Promise((resolve) => {
    rlog(`> ${path.basename(cmd)} ${args.join(' ')}`)
    const p = spawn(cmd, args, { windowsHide: true, env: { ...process.env, PIP_NO_INPUT: '1', PIP_DISABLE_PIP_VERSION_CHECK: '1' } })
    const keep = (b) => b.toString().split(/\r?\n/).filter(Boolean).forEach(rlog)
    p.stdout.on('data', keep)
    p.stderr.on('data', keep)
    p.on('error', (e) => { rlog(String(e)); resolve(1) })
    p.on('exit', (code) => resolve(code ?? 1))
  })
}

/** First-run setup: create a private venv and install the engine's requirements (started by the user in the UI). */
async function setupRuntime() {
  if (runtime.phase === 'installing') return
  const base = findBasePython()
  if (!base) { runtime.phase = 'needs-python'; return }
  runtime.phase = 'installing'
  runtime.error = null
  runtime.log = []
  fs.mkdirSync(RUNTIME_DIR(), { recursive: true })
  const venv = path.join(RUNTIME_DIR(), 'venv')
  let code = fs.existsSync(RUNTIME_PY()) ? 0 : await run(base.exe, ['-m', 'venv', venv])
  if (code === 0) code = await run(RUNTIME_PY(), ['-m', 'pip', 'install', '--upgrade', 'pip'])
  if (code === 0) code = await run(RUNTIME_PY(), ['-m', 'pip', 'install', '-r', REQUIREMENTS])
  if (code !== 0) {
    runtime.phase = 'error'
    runtime.error = 'Installing the engine packages failed (see the log). Check your internet connection and try again.'
    return
  }
  fs.writeFileSync(path.join(RUNTIME_DIR(), 'ok.json'), JSON.stringify({ requirements: requirementsHash(), python: base.version, at: new Date().toISOString() }))
  rlog('Runtime ready.')
  runtime.phase = 'starting'
  await bootEngine()
}

function startEngine() {
  const python = findPython()
  if (!python) {
    engineLog.push('Python runtime not found: first-run setup is required.')
    return false
  }
  const env = { ...process.env, ASSETFORGE_TOKEN: TOKEN, ASSETFORGE_PORT: String(PORT), ASSETFORGE_ORIGINS: `${APP_ORIGIN},${DEV_URL}`, PYTHONUNBUFFERED: '1' }
  if (app.isPackaged) {
    env.PYTHONDONTWRITEBYTECODE = '1' // the install folder may be read-only
    env.ASSETFORGE_PLUGIN_FILE = path.join(process.resourcesPath, 'roblox-plugin', 'AssetForge.rbxm')
  }
  stopping = false
  const proc = spawn(python, [path.join(ENGINE_DIR, 'run_engine.py')], { cwd: ENGINE_DIR, env, windowsHide: true })
  engine = proc
  const keep = (b) => { engineLog.push(...b.toString().split(/\r?\n/).filter(Boolean)); engineLog = engineLog.slice(-400) }
  proc.stdout.on('data', keep)
  proc.stderr.on('data', keep)
  proc.on('exit', (code) => {
    engineLog.push(`engine exited with code ${code}`)
    if (engine === proc) engine = null
    if (stopping) return
    // watchdog: restart a crashed engine (the engine itself marks interrupted jobs as failed on start)
    const now = Date.now()
    crashes = [...crashes.filter((t) => now - t < 120000), now]
    if (crashes.length <= 3) {
      runtime.phase = 'starting'
      engineLog.push(`Engine stopped unexpectedly: restarting (attempt ${crashes.length}/3)`)
      setTimeout(() => { bootEngine() }, 1500 * crashes.length)
    } else {
      runtime.phase = 'crashed'
      runtime.error = 'The engine keeps stopping. Check the engine log or Diagnostics, then restart it.'
    }
  })
  return true
}

async function bootEngine() {
  if (!startEngine()) { checkRuntime(); return false }
  const ok = await waitForEngine()
  if (ok) { runtime.phase = 'ready'; runtime.error = null }
  else if (runtime.phase !== 'crashed') { runtime.phase = 'error'; runtime.error = `The engine did not start.\n${engineLog.slice(-8).join('\n')}` }
  return ok
}

function stopEngine() {
  stopping = true
  if (!engine) return
  const pid = engine.pid
  try {
    if (process.platform === 'win32') spawn('taskkill', ['/pid', String(pid), '/T', '/F'], { windowsHide: true })
    else engine.kill('SIGTERM')
  } catch { /* already gone */ }
  engine = null
}

function waitForEngine(timeoutMs = 20000) {
  const end = Date.now() + timeoutMs
  return new Promise((resolve) => {
    const tick = () => {
      const req = http.get(`${ENGINE_URL}/health`, (res) => {
        let body = ''
        res.on('data', (c) => { body += c })
        res.on('end', () => {
          let ours = false
          try { ours = res.statusCode === 200 && JSON.parse(body).launch_id === LAUNCH_ID } catch { /* not ours */ }
          if (ours) resolve(true)
          else if (Date.now() > end || !engine) resolve(false)
          else setTimeout(tick, 300)
        })
      })
      req.on('error', () => (Date.now() > end || !engine ? resolve(false) : setTimeout(tick, 300)))
      req.setTimeout(1000, () => req.destroy())
    }
    tick()
  })
}

/** Port 8765 may be taken (a dev engine, another app): use the next free local port instead of fighting for it. */
function portFree(port) {
  return new Promise((resolve) => {
    const srv = net.createServer()
    srv.once('error', () => resolve(false))
    srv.once('listening', () => srv.close(() => resolve(true)))
    srv.listen(port, '127.0.0.1')
  })
}
async function pickPort() {
  for (let p = PREFERRED_PORT; p < PREFERRED_PORT + 40; p++) {
    if (await portFree(p)) return p
  }
  return PREFERRED_PORT
}

// ----------------------------------------------------------------------------------------------- UI protocol + CSP
const csp = () => [
  "default-src 'self'",
  "script-src 'self'",
  "style-src 'self' 'unsafe-inline'", // motion/tailwind runtime styles
  `img-src 'self' data: blob: ${ENGINE_URL}`,
  `connect-src 'self' blob: ${ENGINE_URL} ws://127.0.0.1:${PORT}`, // blob: = textures the GLTF loader unpacks from loaded GLBs
  "font-src 'self' data:",
  "worker-src 'self' blob:",
  "object-src 'none'",
  "base-uri 'none'",
  "frame-ancestors 'none'",
  "form-action 'none'",
].join('; ')

const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.svg': 'image/svg+xml', '.png': 'image/png', '.woff2': 'font/woff2', '.woff': 'font/woff', '.json': 'application/json', '.ico': 'image/x-icon' }

function registerAppProtocol() {
  protocol.handle('app', async (request) => {
    const url = new URL(request.url)
    if (url.host !== 'assetforge') return new Response('Not found', { status: 404 })
    let rel = decodeURIComponent(url.pathname)
    if (rel === '/' || rel === '') rel = '/index.html'
    const file = path.normalize(path.join(UI_DIR, rel))
    if (!file.startsWith(UI_DIR + path.sep)) return new Response('Forbidden', { status: 403 }) // path traversal guard
    try {
      const body = await fs.promises.readFile(file)
      return new Response(body, { headers: { 'content-type': MIME[path.extname(file)] || 'application/octet-stream', 'content-security-policy': csp() } })
    } catch {
      return new Response('Not found', { status: 404 })
    }
  })
}

// ----------------------------------------------------------------------------------------------- window
function isAppUrl(u) {
  return u.startsWith(`${APP_ORIGIN}/`) || (DEV && u.startsWith(`${DEV_URL}/`))
}

async function createWindow() {
  win = new BrowserWindow({
    width: 1600, height: 1000, minWidth: 1024, minHeight: 680, show: false, backgroundColor: '#0d0e12',
    title: 'AssetForge AI', autoHideMenuBar: true,
    icon: path.join(__dirname, 'build', 'icon.png'),
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
      spellcheck: false,
      additionalArguments: [`--af-engine=${ENGINE_URL}`, `--af-token=${TOKEN}`, `--af-version=${app.getVersion()}`],
    },
  })
  win.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https:\/\//.test(url)) shell.openExternal(url) // links open in the user's browser, never in-app
    return { action: 'deny' }
  })
  win.webContents.on('will-navigate', (e, url) => { if (!isAppUrl(url)) e.preventDefault() })
  win.webContents.on('will-attach-webview', (e) => e.preventDefault())
  win.once('ready-to-show', () => win.show())
  await win.loadURL(DEV ? DEV_URL : `${APP_ORIGIN}/index.html`)
}

// ----------------------------------------------------------------------------------------------- IPC (narrow, validated)
function trusted(event) {
  const url = event.senderFrame?.url || ''
  return isAppUrl(url)
}

ipcMain.handle('af:engine-log', (event) => (trusted(event) ? engineLog.slice(-200) : []))
ipcMain.handle('af:open-data-folder', async (event) => {
  if (!trusted(event)) return false
  const dir = path.join(process.env.LOCALAPPDATA || app.getPath('appData'), 'AssetForge')
  fs.mkdirSync(dir, { recursive: true })
  await shell.openPath(dir)
  return true
})
ipcMain.handle('af:restart-engine', async (event) => {
  if (!trusted(event)) return false
  stopEngine()
  await new Promise((r) => setTimeout(r, 800))
  crashes = []
  return bootEngine()
})
ipcMain.handle('af:runtime', (event) => (trusted(event) ? { ...runtime, log: runtime.log.slice(-120) } : null))
ipcMain.handle('af:runtime-setup', async (event) => {
  if (!trusted(event)) return false
  if (!['needs-setup', 'error', 'needs-python'].includes(runtime.phase)) return false
  setupRuntime() // progress is polled via af:runtime
  return true
})
ipcMain.handle('af:runtime-recheck', async (event) => {
  if (!trusted(event)) return null
  if (checkRuntime()) bootEngine()
  return { ...runtime, log: [] }
})
ipcMain.handle('af:open-python-download', async (event) => {
  if (!trusted(event)) return false
  await shell.openExternal('https://www.python.org/downloads/windows/')
  return true
})

// ----------------------------------------------------------------------------------------------- auto-update
// Packaged builds check GitHub Releases (build.publish in package.json), download in the background and
// install on quit, or immediately when the user clicks "Restart and update". Dev runs report 'disabled'.
const update = { status: 'disabled', version: null, percent: 0, error: null, checkedAt: null }
let updater = null
function initUpdater() {
  if (!app.isPackaged || process.env.ASSETFORGE_NO_UPDATE === '1') return
  try { updater = require('electron-updater').autoUpdater } catch (e) { update.error = String(e); return }
  updater.autoDownload = true
  updater.autoInstallOnAppQuit = true
  updater.logger = { info: (m) => engineLog.push(`[update] ${m}`), warn: (m) => engineLog.push(`[update] ${m}`), error: (m) => engineLog.push(`[update] ${m}`), debug: () => {} }
  update.status = 'idle'
  updater.on('checking-for-update', () => Object.assign(update, { status: 'checking', error: null }))
  updater.on('update-available', (i) => Object.assign(update, { status: 'downloading', version: i.version, percent: 0 }))
  updater.on('update-not-available', () => Object.assign(update, { status: 'none', checkedAt: Date.now() }))
  updater.on('download-progress', (p) => { update.percent = Math.round(p.percent || 0) })
  updater.on('update-downloaded', (i) => Object.assign(update, { status: 'ready', version: i.version, percent: 100, checkedAt: Date.now() }))
  updater.on('error', (e) => /No published versions/i.test(String(e?.message || e))
    ? Object.assign(update, { status: 'none', error: null, checkedAt: Date.now() }) // no release published yet
    : Object.assign(update, { status: 'error', error: String(e?.message || e).split('\n')[0].slice(0, 300), checkedAt: Date.now() }))
  const check = () => { if (!['checking', 'downloading', 'ready'].includes(update.status)) updater.checkForUpdates().catch(() => {}) }
  setTimeout(check, 10_000)
  setInterval(check, 6 * 3600_000).unref()
  return check
}
let checkUpdate = () => {}
ipcMain.handle('af:update-status', (event) => (trusted(event) ? { ...update, current: app.getVersion() } : null))
ipcMain.handle('af:update-check', async (event) => {
  if (!trusted(event) || !updater) return false
  checkUpdate()
  return true
})
ipcMain.handle('af:update-install', async (event) => {
  if (!trusted(event) || !updater || update.status !== 'ready') return false
  stopEngine()
  setImmediate(() => updater.quitAndInstall(false, true))
  return true
})

// ----------------------------------------------------------------------------------------------- lifecycle
app.on('second-instance', () => { if (win) { if (win.isMinimized()) win.restore(); win.focus() } })

app.whenReady().then(async () => {
  registerAppProtocol()
  session.defaultSession.setPermissionRequestHandler((_wc, _perm, cb) => cb(false)) // no camera/mic/geolocation/etc.
  // The window opens immediately; first-run setup and engine start-up progress are shown inside the app.
  PORT = await pickPort()
  ENGINE_URL = `http://127.0.0.1:${PORT}`
  if (PORT !== PREFERRED_PORT) engineLog.push(`Port ${PREFERRED_PORT} is in use; the engine runs on ${PORT} (Roblox plugin: set this URL in its Connection tab).`)
  const ready = checkRuntime()
  await createWindow()
  if (ready) bootEngine()
  checkUpdate = initUpdater() || checkUpdate
})

app.on('window-all-closed', () => app.quit())
app.on('before-quit', stopEngine)
process.on('exit', stopEngine)
