import { DownloadCloud, Loader2, RefreshCw } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { desktop, type UpdateState } from '../lib/engine'
import { Panel, PanelHeader, toast } from './ui'

/** Polls the desktop app's updater (GitHub Releases). Returns null outside the desktop app. */
export function useUpdateState(intervalMs = 4000) {
  const [state, setState] = useState<UpdateState | null>(null)
  useEffect(() => {
    if (!desktop?.updateStatus) return
    let alive = true
    const tick = () => desktop!.updateStatus!().then((s) => alive && setState(s)).catch(() => {})
    tick()
    const t = setInterval(tick, intervalMs)
    return () => { alive = false; clearInterval(t) }
  }, [intervalMs])
  return state
}

const install = async () => {
  const ok = await desktop?.installUpdate?.()
  if (!ok) toast({ title: 'Update is not ready yet', tone: 'warn' })
}

/** Shows one toast per downloaded version, app-wide. */
export function UpdateNotifier() {
  const s = useUpdateState(30_000)
  const shown = useRef<string | null>(null)
  useEffect(() => {
    if (s?.status === 'ready' && s.version && shown.current !== s.version) {
      shown.current = s.version
      toast({ title: `AssetForge ${s.version} is ready`, body: 'It installs when you close the app, or now from Settings → Updates.' })
    }
  }, [s])
  return null
}

function describe(s: UpdateState) {
  switch (s.status) {
    case 'disabled': return 'Updates are checked only in the installed app.'
    case 'idle': return 'Waiting for the first check.'
    case 'checking': return 'Checking GitHub for a new version…'
    case 'downloading': return `Downloading ${s.version} — ${s.percent}%`
    case 'none': return `You have the latest version${s.checkedAt ? ` (checked ${new Date(s.checkedAt).toLocaleTimeString()})` : ''}.`
    case 'ready': return `Version ${s.version} is downloaded. It installs when you close the app.`
    case 'error': return `Could not check for updates: ${s.error}`
  }
}

export function UpdatesPanel() {
  const s = useUpdateState()
  if (!desktop) return null
  const busy = s?.status === 'checking' || s?.status === 'downloading'
  return (
    <Panel delay={0.2} className="p-4 lg:col-span-2">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <PanelHeader icon={<DownloadCloud />} title="Updates" subtitle={`Version ${s?.current ?? desktop.version ?? '?'} · new versions come from GitHub Releases`} />
        <div className="flex gap-2">
          {s?.status === 'ready' && <button onClick={install} className="btn-forge h-9 px-4 text-[12.5px]">Restart and update</button>}
          <button onClick={() => desktop?.checkForUpdates?.()} disabled={!s || s.status === 'disabled' || busy}
            className="chip flex h-9 items-center gap-1.5 px-3 text-[12.5px] disabled:opacity-50">
            {busy ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />} Check now
          </button>
        </div>
      </div>
      <p className="mt-3 text-[13px] text-ink-300">{s ? describe(s) : 'Reading update status…'}</p>
      {s?.status === 'downloading' && (
        <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-ink-800"><div className="h-full bg-forge-500 transition-all" style={{ width: `${s.percent}%` }} /></div>
      )}
    </Panel>
  )
}
