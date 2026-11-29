/* AssetForge AI — Electron main process.
 *
 * Security model (spec §23):
 *  - contextIsolation: true, nodeIntegration: false, sandbox: true; a narrow preload bridge (preload.cjs)
 *  - UI served from a privileged custom protocol (app://assetforge) with a strict Content-Security-Policy
 *  - new windows denied, navigation outside the app blocked, IPC senders validated
 *  - the engine is spawned by the app, bound to 127.0.0.1, and requires a random per-launch token
 */
'use strict'

const { app, BrowserWindow, protocol, net, ipcMain, shell, session, dialog } = require('electron')
const { spawn } = require('node:child_process')
const crypto = require('node:crypto')
const fs = require('node:fs')
const path = require('node:path')
const http = require('node:http')

const DEV = process.argv.includes('--dev') || process.env.ASSETFORGE_DEV === '1'
const REPO = path.resolve(__dirname, '..', '..')
const RESOURCES = app.isPackaged ? process.resourcesPath : REPO
const UI_DIR = app.isPackaged ? path.join(process.resourcesPath, 'studio') : path.join(REPO, 'apps', 'studio', 'dist')
const ENGINE_DIR = path.join(RESOURCES, 'engine')
const PORT = Number(process.env.ASSETFORGE_PORT || 8765)
const ENGINE_URL = `http://127.0.0.1:${PORT}`
const TOKEN = crypto.randomBytes(32).toString('hex')
const APP_ORIGIN = 'app://assetforge'
const DEV_URL = 'http://localhost:5173'

let engine = null
let engineLog = []
let win = null

protocol.registerSchemesAsPrivileged([{ scheme: 'app', privileges: { standard: true, secure: true, supportFetchAPI: true, codeCache: true } }])

if (!app.requestSingleInstanceLock()) {
  app.quit()
}

// ----------------------------------------------------------------------------------------------- engine process
function findPython() {
  const candidates = [
    path.join(ENGINE_DIR, '.venv', 'Scripts', 'python.exe'),
    path.join(app.getPath('userData'), 'runtime', 'venv', 'Scripts', 'python.exe'),
  ]
  return candidates.find((p) => fs.existsSync(p)) || null
}

function startEngine() {
  const python = findPython()
  if (!python) {
    engineLog.push('Python runtime not found. Run the first-time setup (see README: Install).')
    return
  }
  const env = { ...process.env, ASSETFORGE_TOKEN: TOKEN, ASSETFORGE_PORT: String(PORT), ASSETFORGE_ORIGINS: `${APP_ORIGIN},${DEV_URL}`, PYTHONUNBUFFERED: '1' }
  engine = spawn(python, [path.join(ENGINE_DIR, 'run_engine.py')], { cwd: ENGINE_DIR, env, windowsHide: true })
  const keep = (b) => { engineLog.push(...b.toString().split(/\r?\n/).filter(Boolean)); engineLog = engineLog.slice(-400) }
  engine.stdout.on('data', keep)
  engine.stderr.on('data', keep)
  engine.on('exit', (code) => { engineLog.push(`engine exited with code ${code}`); engine = null })
}

function stopEngine() {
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
      const req = http.get(`${ENGINE_URL}/health`, (res) => { res.resume(); resolve(res.statusCode === 200) })
      req.on('error', () => (Date.now() > end ? resolve(false) : setTimeout(tick, 300)))
      req.setTimeout(1000, () => req.destroy())
    }
    tick()
  })
}

// ----------------------------------------------------------------------------------------------- UI protocol + CSP
const CSP = [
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
      return new Response(body, { headers: { 'content-type': MIME[path.extname(file)] || 'application/octet-stream', 'content-security-policy': CSP } })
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
  startEngine()
  return waitForEngine()
})

// ----------------------------------------------------------------------------------------------- lifecycle
app.on('second-instance', () => { if (win) { if (win.isMinimized()) win.restore(); win.focus() } })

app.whenReady().then(async () => {
  registerAppProtocol()
  session.defaultSession.setPermissionRequestHandler((_wc, _perm, cb) => cb(false)) // no camera/mic/geolocation/etc.
  startEngine()
  const ok = await waitForEngine()
  if (!ok && !engine) {
    dialog.showErrorBox('AssetForge Engine', `The engine could not start.\n\n${engineLog.slice(-8).join('\n')}`)
  }
  await createWindow()
})

app.on('window-all-closed', () => app.quit())
app.on('before-quit', stopEngine)
process.on('exit', stopEngine)
