import { AnimatePresence, motion } from 'motion/react'
import { CloudUpload, Gamepad2, KeyRound, Link2, Plug, ShieldCheck, Trash2, X } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { api, EngineError, useEngine, type Asset } from '../lib/engine'
import { Panel, PanelHeader, ease, toast } from './ui'

export interface Upload {
  id: string; asset_id: string; version: number; display_name: string; status: 'awaiting_approval' | 'uploading' | 'processing' | 'done' | 'failed' | 'rejected'
  source: string; requested_at: number; roblox_asset_id: string | null; moderation: string | null; error: string | null
}
interface RobloxConfig {
  has_api_key: boolean; creator_type: 'user' | 'group'; creator_id: string | null; studs_per_meter: number
  plugins: { id: string; label: string; created_at: number; last_seen: number | null }[]; pending: Upload[]
  plugin_available: boolean; plugin_installed: boolean; plugins_dir: string
}

/** Engine pushes {type:'roblox'} events; engine.tsx re-dispatches them as a DOM event. */
export function useRobloxEvents(fn: (e: { event: string; id?: string; status?: string }) => void) {
  useEffect(() => {
    const h = (ev: Event) => fn((ev as CustomEvent).detail)
    window.addEventListener('assetforge:roblox', h)
    return () => window.removeEventListener('assetforge:roblox', h)
  }, [fn])
}

const STATUS_LABEL: Record<Upload['status'], string> = {
  awaiting_approval: 'Waiting for your approval', uploading: 'Uploading…', processing: 'Roblox is processing…', done: 'Uploaded', failed: 'Failed', rejected: 'Declined',
}

export function RobloxPanel() {
  const { status } = useEngine()
  const [cfg, setCfg] = useState<RobloxConfig | null>(null)
  const [key, setKey] = useState('')
  const [creatorId, setCreatorId] = useState('')
  const [creatorType, setCreatorType] = useState<'user' | 'group'>('user')
  const [code, setCode] = useState<{ code: string; expires_at: number } | null>(null)
  const [now, setNow] = useState(Date.now() / 1000)

  const load = useCallback(() => api<RobloxConfig>('/roblox').then((c) => { setCfg(c); setCreatorId(c.creator_id ?? ''); setCreatorType(c.creator_type) }).catch(() => {}), [])
  useEffect(() => { if (status === 'online') load() }, [status, load])
  useRobloxEvents(useCallback((e) => { if (e.event === 'paired') { setCode(null); toast({ title: 'Roblox Studio paired' }) } load() }, [load]))
  useEffect(() => { if (!code) return; const t = setInterval(() => setNow(Date.now() / 1000), 1000); return () => clearInterval(t) }, [code])

  const save = async (body: Record<string, string>, msg: string) => {
    try { setCfg(await api<RobloxConfig>('/roblox/settings', { method: 'PUT', body: JSON.stringify(body) })); toast({ title: msg }) }
    catch (e) { toast({ title: 'Could not save', body: (e as EngineError).message, tone: 'warn' }) }
  }
  const install = async () => {
    try { setCfg(await api<RobloxConfig>('/roblox/install-plugin', { method: 'POST' })); toast({ title: 'Plugin installed', body: 'Restart Roblox Studio (or reopen your place) — look for the AssetForge AI toolbar.' }) }
    catch (e) { toast({ title: 'Could not install the plugin', body: (e as EngineError).message, tone: 'warn' }) }
  }
  const left = code ? Math.max(0, Math.round(code.expires_at - now)) : 0

  return (
    <Panel delay={0.15} className="p-4 lg:col-span-2">
      <PanelHeader icon={<Gamepad2 />} title="Roblox Studio" subtitle="Optional companion plugin · Open Cloud uploads only with your approval" />
      <div className="mt-3 grid gap-4 md:grid-cols-3">
        <div className="space-y-2">
          <p className="flex items-center gap-1.5 text-[12.5px] font-medium"><Plug size={14} className="text-forge-400" /> 1 · Plugin</p>
          <p className="text-[11.5px] text-ink-400">{cfg?.plugin_installed ? 'Installed in ' : 'Copies AssetForge.rbxm into '}<code className="break-all">{cfg?.plugins_dir ?? '…'}</code></p>
          <button onClick={install} disabled={!cfg?.plugin_available} className="btn-forge h-9 w-full text-[12.5px]">{cfg?.plugin_installed ? 'Reinstall / update plugin' : 'Install plugin'}</button>
        </div>
        <div className="space-y-2">
          <p className="flex items-center gap-1.5 text-[12.5px] font-medium"><Link2 size={14} className="text-forge-400" /> 2 · Pair</p>
          <AnimatePresence mode="wait">
            {code && left > 0 ? (
              <motion.div key="code" initial={{ opacity: 0, scale: 0.96 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0 }} className="panel-inset p-3 text-center">
                <p className="font-mono text-[26px] tracking-[0.3em] text-forge-200">{code.code}</p>
                <p className="text-[11px] text-ink-400">Enter in the plugin's Connection tab · {Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')}</p>
              </motion.div>
            ) : (
              <motion.button key="btn" initial={{ opacity: 0 }} animate={{ opacity: 1 }} onClick={async () => setCode(await api('/roblox/pairing', { method: 'POST' }))} className="chip h-9 w-full text-[12.5px]">Pair Roblox Studio</motion.button>
            )}
          </AnimatePresence>
          {cfg?.plugins.map((p) => (
            <div key={p.id} className="flex items-center gap-2 text-[11.5px]">
              <span className={`size-1.5 rounded-full ${p.last_seen && now - p.last_seen < 120 ? 'bg-emerald-400' : 'bg-ink-500'}`} />
              <span className="flex-1 truncate">{p.label}</span>
              <span className="text-ink-500">{p.last_seen ? new Date(p.last_seen * 1000).toLocaleDateString() : 'never used'}</span>
              <button onClick={() => api<RobloxConfig>(`/roblox/plugins/${p.id}`, { method: 'DELETE' }).then(setCfg)} aria-label="Revoke" className="text-ink-500 hover:text-rose-300"><Trash2 size={12} /></button>
            </div>
          ))}
        </div>
        <div className="space-y-2">
          <p className="flex items-center gap-1.5 text-[12.5px] font-medium"><KeyRound size={14} className="text-forge-400" /> 3 · Open Cloud (optional)</p>
          <input type="password" value={key} onChange={(e) => setKey(e.target.value)} placeholder={cfg?.has_api_key ? '•••••••• saved (encrypted)' : 'API key with Assets read + write'} className="panel-inset h-9 w-full px-3 text-[12px] outline-none" autoComplete="off" />
          <div className="flex gap-2">
            <select value={creatorType} onChange={(e) => setCreatorType(e.target.value as 'user' | 'group')} className="panel-inset h-9 px-2 text-[12px] outline-none"><option value="user">User</option><option value="group">Group</option></select>
            <input value={creatorId} onChange={(e) => setCreatorId(e.target.value.replace(/\D/g, ''))} placeholder="Creator id" className="panel-inset h-9 min-w-0 flex-1 px-3 text-[12px] outline-none" />
          </div>
          <div className="flex gap-2">
            <button onClick={() => { save({ ...(key ? { api_key: key } : {}), creator_type: creatorType, creator_id: creatorId }, 'Roblox settings saved'); setKey('') }} className="chip h-9 flex-1 text-[12.5px]">Save</button>
            {cfg?.has_api_key && <button onClick={() => save({ api_key: '' }, 'API key removed')} className="chip h-9 px-3 text-[12px] text-rose-300">Remove key</button>}
          </div>
          <p className="text-[11px] text-ink-500">Stored with Windows DPAPI. Never sent to the plugin or to AI providers.</p>
        </div>
      </div>
    </Panel>
  )
}

/** Floating approval card: every Open Cloud upload (plugin- or app-initiated) needs an explicit click here. */
export function RobloxApprovals() {
  const { status } = useEngine()
  const [pending, setPending] = useState<Upload[]>([])
  const [creator, setCreator] = useState('')
  const load = useCallback(() => api<RobloxConfig>('/roblox').then((c) => { setPending(c.pending); setCreator(c.creator_id ? `${c.creator_type} ${c.creator_id}` : '') }).catch(() => {}), [])
  useEffect(() => { if (status === 'online') load() }, [status, load])
  useRobloxEvents(useCallback((e) => {
    load()
    if (e.event === 'upload' && (e.status === 'done' || e.status === 'failed')) toast({ title: e.status === 'done' ? 'Roblox upload finished' : 'Roblox upload failed', tone: e.status === 'done' ? undefined : 'warn' })
  }, [load]))
  const decide = async (u: Upload, approve: boolean) => {
    try { await api(`/roblox/uploads/${u.id}/${approve ? 'approve' : 'reject'}`, { method: 'POST' }); toast({ title: approve ? 'Uploading to Roblox…' : 'Upload declined' }) }
    catch (e) { toast({ title: 'Could not upload', body: (e as EngineError).message, tone: 'warn' }) }
    load()
  }
  return (
    <div className="pointer-events-none fixed bottom-5 left-5 z-[90] flex w-[min(360px,calc(100vw-2.5rem))] flex-col gap-2">
      <AnimatePresence>
        {pending.map((u) => (
          <motion.div key={u.id} layout initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, x: -20 }} transition={{ duration: 0.24, ease }}
            className="panel pointer-events-auto border-forge-500/40 p-3">
            <div className="flex items-start gap-2">
              <ShieldCheck size={18} className="mt-0.5 shrink-0 text-forge-400" />
              <div className="min-w-0 flex-1">
                <p className="text-[13px] font-medium">Publish “{u.display_name}” to Roblox?</p>
                <p className="mt-0.5 text-[11.5px] text-ink-400">Requested by {u.source.replace('plugin:', 'Studio plugin · ')}. Uploads the GLB as a Model asset{creator ? ` owned by ${creator}` : ''} via Open Cloud. Roblox moderates it; this cannot be undone from here.</p>
                <div className="mt-2 flex gap-2">
                  <button onClick={() => decide(u, true)} className="btn-forge flex h-8 items-center gap-1.5 px-3 text-[12px]"><CloudUpload size={13} /> Approve upload</button>
                  <button onClick={() => decide(u, false)} className="chip flex h-8 items-center gap-1 px-3 text-[12px]"><X size={12} /> Decline</button>
                </div>
              </div>
            </div>
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  )
}

/** Toolbar popover body: upload the current version (the confirm click is the approval) + history + manual fallback. */
export function RobloxUploadBody({ asset, onDone }: { asset: Asset; onDone: () => void }) {
  const [uploads, setUploads] = useState<Upload[]>([])
  const [busy, setBusy] = useState(false)
  const load = useCallback(() => api<Upload[]>(`/roblox/uploads?asset_id=${asset.id}`).then(setUploads).catch(() => {}), [asset.id])
  useEffect(() => { load() }, [load])
  useRobloxEvents(useCallback(() => { load() }, [load]))
  const v = asset.current_version
  const upload = async () => {
    setBusy(true)
    try { await api('/roblox/uploads', { method: 'POST', body: JSON.stringify({ asset_id: asset.id, version: v, approve: true }) }); toast({ title: `Uploading v${v} to Roblox…` }); load() }
    catch (e) { toast({ title: 'Could not upload', body: (e as EngineError).message, tone: 'warn' }) } finally { setBusy(false) }
  }
  return (
    <div>
      <p className="text-[13px] font-medium">Send to Roblox</p>
      <p className="mt-0.5 text-[11.5px] text-ink-400">Uploads v{v} (GLB, PBR textures) as a Model via Open Cloud. Clicking the button is your approval; Roblox moderation applies.</p>
      <button disabled={busy} onClick={() => { if (window.confirm(`Publish "${asset.name}" v${v} to Roblox as a Model asset?`)) upload() }} className="btn-forge mt-2 flex h-9 w-full items-center justify-center gap-1.5 text-[13px]"><CloudUpload size={14} /> Upload v{v} to Roblox</button>
      {uploads.length > 0 && (
        <div className="mt-2 space-y-1">
          {uploads.slice(0, 4).map((u) => (
            <div key={u.id} className="flex items-center gap-2 text-[11.5px]">
              <span className="w-7 text-ink-500">v{u.version}</span>
              <span className={`flex-1 truncate ${u.status === 'failed' ? 'text-rose-300' : u.status === 'done' ? 'text-emerald-300' : 'text-ink-300'}`} title={u.error ?? ''}>
                {STATUS_LABEL[u.status]}{u.roblox_asset_id ? ` · ${u.roblox_asset_id}` : ''}{u.error ? ` · ${u.error}` : ''}
              </span>
              {u.roblox_asset_id && <button onClick={() => { navigator.clipboard.writeText(`rbxassetid://${u.roblox_asset_id}`); toast({ title: 'Copied rbxassetid' }) }} className="text-forge-300">copy</button>}
            </div>
          ))}
        </div>
      )}
      <p className="mt-2 border-t border-white/[0.06] pt-2 text-[11px] text-ink-500">No API key? Download .fbx from More, then Studio → Import 3D, Scale Unit = Meter. Or use the Studio plugin's preview insert.</p>
      <button onClick={onDone} className="sr-only">Close</button>
    </div>
  )
}
