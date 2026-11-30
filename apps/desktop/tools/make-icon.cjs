// Renders build/icon.png (512x512) from the studio logo with Electron's own Chromium. Usage: electron tools/make-icon.cjs
'use strict'
const { app, BrowserWindow } = require('electron')
const fs = require('node:fs')
const path = require('node:path')
const logo = fs.readFileSync(path.join(__dirname, '..', '..', 'studio', 'public', 'logo.svg'), 'utf8')
const html = `<html><body style="margin:0;background:transparent">
<div style="width:512px;height:512px;border-radius:112px;background:radial-gradient(120% 100% at 30% 15%,#2a2418 0%,#14151b 55%,#0d0e12 100%);display:grid;place-items:center;box-shadow:inset 0 0 0 6px rgba(255,195,90,.18)">
<div style="width:340px;height:340px;filter:drop-shadow(0 0 28px rgba(245,165,36,.45))">${logo.replace('<svg ', '<svg width="340" height="340" ')}</div></div></body></html>`
app.disableHardwareAcceleration()
app.whenReady().then(async () => {
  const w = new BrowserWindow({ width: 512, height: 512, show: false, transparent: true, frame: false, webPreferences: { offscreen: true } })
  await w.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent(html))
  await new Promise((r) => setTimeout(r, 400))
  const img = await w.webContents.capturePage({ x: 0, y: 0, width: 512, height: 512 })
  fs.writeFileSync(path.join(__dirname, '..', 'build', 'icon.png'), img.resize({ width: 512, height: 512 }).toPNG())
  app.quit()
})
