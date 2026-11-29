/* Narrow preload bridge: exposes only engine connection info and three validated actions. No Node APIs reach the page. */
'use strict'

const { contextBridge, ipcRenderer } = require('electron')

function arg(name) {
  const hit = process.argv.find((a) => a.startsWith(`--${name}=`))
  return hit ? hit.slice(name.length + 3) : null
}

contextBridge.exposeInMainWorld('assetforge', Object.freeze({
  desktop: true,
  engineUrl: arg('af-engine'),
  token: arg('af-token'),
  version: arg('af-version'),
  engineLog: () => ipcRenderer.invoke('af:engine-log'),
  openDataFolder: () => ipcRenderer.invoke('af:open-data-folder'),
  restartEngine: () => ipcRenderer.invoke('af:restart-engine'),
}))
