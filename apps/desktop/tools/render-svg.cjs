// Rasterize an SVG to PNG with Electron's Chromium. Usage: electron tools/render-svg.cjs <in.svg> <out.png> [size]
'use strict'
const { app, BrowserWindow } = require('electron')
const fs = require('node:fs')
const args = process.argv.slice(process.argv.findIndex((a) => a.endsWith('render-svg.cjs')) + 1)
const [input, output, sizeArg] = args
const size = Number(sizeArg || 512)
app.disableHardwareAcceleration()
app.whenReady().then(async () => {
  const svg = fs.readFileSync(input, 'utf8').replace('<svg ', `<svg width="${size}" height="${size}" `)
  const w = new BrowserWindow({ width: size, height: size, show: false, webPreferences: { offscreen: true } })
  await w.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent(`<body style="margin:0">${svg}</body>`))
  await new Promise((r) => setTimeout(r, 300))
  const img = await w.webContents.capturePage({ x: 0, y: 0, width: size, height: size })
  fs.writeFileSync(output, img.resize({ width: size, height: size }).toPNG())
  app.quit()
})
