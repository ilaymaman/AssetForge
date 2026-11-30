/* Narrow preload bridge: exposes only engine connection info and a few validated actions. No Node APIs reach the page. */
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
  runtime: () => ipcRenderer.invoke('af:runtime'),
  setupRuntime: () => ipcRenderer.invoke('af:runtime-setup'),
  recheckRuntime: () => ipcRenderer.invoke('af:runtime-recheck'),
  openPythonDownload: () => ipcRenderer.invoke('af:open-python-download'),
  updateStatus: () => ipcRenderer.invoke('af:update-status'),
  checkForUpdates: () => ipcRenderer.invoke('af:update-check'),
  installUpdate: () => ipcRenderer.invoke('af:update-install'),
}))
