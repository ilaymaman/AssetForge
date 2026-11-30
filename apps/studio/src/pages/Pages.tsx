import { AnimatePresence, motion } from 'motion/react'
import {
  Activity, Box, Brush, Cpu, FolderOpen, Gauge, Plus, Search, Settings2, Sparkles, Workflow, Server, BookOpen, Wand2, ArrowRight,
} from 'lucide-react'
import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Panel, PanelHeader, Dropdown, toast } from '../components/ui'
import { api, desktop, useEngine, useSystemInfo, ENGINE_URL, EngineError } from '../lib/engine'
import { STYLES, useApp, PROVIDERS, PROVIDER_LABEL } from '../lib/store'
import { AssetCard } from '../studio/AssetCard'
import { ProvidersPanel } from './ProvidersPanel'
import { RobloxPanel } from '../components/Roblox'
import { DiagnosticsPanel } from '../components/Diagnostics'
import { UpdatesPanel } from '../components/Updates'
import { BillingView } from './Billing'
import { BatchDialog } from './BatchDialog'

function PageHead({ title, subtitle, action }: { title: string; subtitle: string; action?: ReactNode }) {
  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-[26px] font-semibold tracking-[-0.02em]">{title}</h1>
        <p className="mt-1 text-[14px] text-ink-300">{subtitle}</p>
      </div>
      {action}
    </motion.div>
  )
}

function StatusRow({ label, value, tone }: { label: string; value: string; tone: 'ok' | 'bad' | 'idle' }) {
  const dot = { ok: 'bg-emerald-400', bad: 'bg-rose-400', idle: 'bg-ink-400' }[tone]
  return (
    <div className="flex items-center justify-between gap-3 py-2.5 text-[13.5px]">
      <span className="shrink-0 text-ink-200">{label}</span>
      <span className="flex min-w-0 items-center gap-2 text-ink-300"><span className={`size-1.5 shrink-0 rounded-full ${dot}`} /><span className="truncate">{value}</span></span>
    </div>
  )
}

const ago = (ts: number) => {
  const s = Math.max(0, Date.now() / 1000 - ts)
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)} min ago`
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`
  return `${Math.floor(s / 86400)} d ago`
}

export function DashboardPage() {
  const { setPage, project, provider } = useApp()
  const { status, assets, jobs, selectAsset } = useEngine()
  const { info } = useSystemInfo()
  const engineTone = status === 'online' ? 'ok' : status === 'offline' ? 'bad' : 'idle'
  const online = status === 'online'
  const providersReady = info?.providers.filter((p) => p.installed) ?? []
  const stats = [
    { label: 'Assets generated', icon: Box, value: assets.length },
    { label: 'Active jobs', icon: Activity, value: jobs.filter((j) => j.status === 'queued' || j.status === 'running').length },
    { label: 'Jobs succeeded', icon: Sparkles, value: jobs.filter((j) => j.status === 'succeeded').length },
    { label: 'Jobs failed', icon: Workflow, value: jobs.filter((j) => j.status === 'failed').length },
  ]
  return (
    <div className="space-y-4 p-4 md:p-6">
      <PageHead title="Dashboard" subtitle={`Overview for ${project}`} action={
        <button onClick={() => setPage('studio')} className="btn-forge flex h-10 items-center gap-2 px-5 text-[14px]"><Sparkles size={16} /> New Asset</button>
      } />
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        {stats.map((s, i) => (
          <Panel key={s.label} delay={0.05 * i} className="group p-4">
            <div className="flex items-center justify-between">
              <span className="text-[12.5px] text-ink-300">{s.label}</span>
              <s.icon size={18} className="text-forge-500 transition-transform group-hover:rotate-12" />
            </div>
            <motion.p key={String(s.value)} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="mt-3 text-[28px] font-semibold tracking-tight">{online ? s.value : '—'}</motion.p>
            <p className="text-[11.5px] text-ink-500">{online ? 'From the engine database' : 'Engine offline'}</p>
          </Panel>
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Panel delay={0.2} className="p-4">
          <PanelHeader icon={<Server />} title="System Status" subtitle="Live checks from the engine" />
          <div className="mt-3 divide-y divide-white/[0.05]">
            <StatusRow label="AssetForge Engine" value={online && info ? `v${info.engine.version} · schema ${info.engine.schema}` : status} tone={engineTone} />
            <StatusRow label="Blender" value={!online ? 'Unknown (engine offline)' : info?.blender.selected ? `Blender ${info.blender.selected.version}` : 'Not found'} tone={!online ? 'idle' : info?.blender.selected ? 'ok' : 'bad'} />
            <StatusRow label="AI providers" value={!online ? 'Unknown' : providersReady.length ? providersReady.map((p) => p.name).join(', ') + ' (installed)' : 'None installed'} tone={!online ? 'idle' : providersReady.length ? 'ok' : 'idle'} />
            <StatusRow label="Planner" value={!online ? 'Unknown' : providersReady.some((p) => p.id === provider) ? `AI · ${PROVIDER_LABEL[provider]} (rule-based fallback)` : 'Rule-based templates (no AI provider selected)'} tone={!online ? 'idle' : providersReady.some((p) => p.id === provider) ? 'ok' : 'idle'} />
            <StatusRow label="Free disk" value={info ? `${info.disk_free_gb} GB` : '—'} tone="idle" />
          </div>
        </Panel>
        <Panel delay={0.25} className="p-4">
          <PanelHeader icon={<Wand2 />} title="Quick Create" subtitle="Templates the engine can build today" />
          <div className="mt-3 space-y-2">
            {['Stylized treasure chest with gold trim', 'Low-poly green potion', 'Huge simulator sword with a diamond', 'Realistic iron barrel'].map((t) => (
              <QuickLink key={t} label={t} />
            ))}
          </div>
        </Panel>
        <Panel delay={0.3} className="p-4">
          <PanelHeader icon={<Activity />} title="Recent Activity" subtitle="Generation jobs" />
          {jobs.length ? (
            <ul className="mt-3 space-y-1.5">
              {jobs.slice(0, 6).map((j) => (
                <li key={j.id}>
                  <button
                    onClick={() => { if (j.asset_id) { selectAsset(j.asset_id); setPage('studio') } }}
                    className="flex w-full items-center gap-2.5 rounded-lg px-2 py-1.5 text-left text-[12.5px] transition-colors hover:bg-white/[0.04]"
                  >
                    <span className={`size-1.5 shrink-0 rounded-full ${j.status === 'succeeded' ? 'bg-emerald-400' : j.status === 'failed' ? 'bg-rose-400' : j.status === 'canceled' ? 'bg-ink-400' : 'animate-pulse bg-forge-400'}`} />
                    <span className="min-w-0 flex-1 truncate text-ink-200">{j.prompt}</span>
                    <span className="shrink-0 text-[11px] text-ink-500">{ago(j.created_at)}</span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <div className="grid h-[150px] place-items-center text-[13px] text-ink-400">No activity yet</div>
          )}
        </Panel>
      </div>
    </div>
  )
}

const QUICK_STYLE: [string, (typeof STYLES)[number]['id']][] = [['stylized', 'stylized'], ['low-poly', 'lowpoly'], ['simulator', 'simulator'], ['realistic', 'realistic'], ['studded', 'studded']]

function QuickLink({ label }: { label: string }) {
  const { setPage, setPrompt, setStyle } = useApp()
  const style = QUICK_STYLE.find(([w]) => label.toLowerCase().includes(w))?.[1]
  return (
    <motion.button whileHover={{ x: 3 }} onClick={() => { setPrompt(label); if (style) setStyle(style); setPage('studio') }} className="chip flex h-11 w-full items-center gap-3 px-3.5 text-left text-[13.5px]">
      <Sparkles size={15} className="shrink-0 text-forge-400" />
      <span className="flex-1 truncate">{label}</span>
      <ArrowRight size={15} className="shrink-0 text-ink-400" />
    </motion.button>
  )
}

type Sort = 'Newest' | 'Name' | 'Triangles' | 'Score'

export function LibraryPage() {
  const { assets, status } = useEngine()
  const { setPage } = useApp()
  const [q, setQ] = useState('')
  const [sort, setSort] = useState<Sort>('Newest')
  const [style, setStyleFilter] = useState<string>('All styles')
  const [favOnly, setFavOnly] = useState(false)
  const [statusF, setStatusF] = useState<string>('Any status')
  const [collectionF, setCollectionF] = useState<string>('All collections')
  const [tagF, setTagF] = useState<string>('All tags')
  const tags = useMemo(() => ['All tags', ...Array.from(new Set(assets.flatMap((a) => a.tags ?? []))).sort()], [assets])
  const [batchOpen, setBatchOpen] = useState(false)
  const collections = useMemo(() => ['All collections', ...Array.from(new Set(assets.map((a) => a.collection).filter(Boolean) as string[])).sort()], [assets])
  const list = useMemo(() => {
    const needle = q.trim().toLowerCase()
    const out = assets.filter((a) =>
      (!needle || `${a.name} ${a.prompt} ${a.category} ${a.style} ${(a.tags ?? []).join(' ')}`.toLowerCase().includes(needle)) &&
      (tagF === 'All tags' || (a.tags ?? []).includes(tagF)) &&
      (style === 'All styles' || STYLES.find((s) => s.label === style)?.id === a.style) &&
      (!favOnly || a.favorite) &&
      (statusF === 'Any status' || (a.status ?? 'draft') === statusF.toLowerCase()) &&
      (collectionF === 'All collections' || a.collection === collectionF))
    const key: Record<Sort, (a: (typeof assets)[number]) => number | string> = {
      Newest: (a) => -a.created_at,
      Name: (a) => a.name.toLowerCase(),
      Triangles: (a) => -(a.report?.stats.triangles ?? 0),
      Score: (a) => -(a.report?.summary.technical_score ?? 0),
    }
    return [...out].sort((x, y) => (key[sort](x) < key[sort](y) ? -1 : key[sort](x) > key[sort](y) ? 1 : 0))
  }, [assets, q, sort, style, favOnly, statusF, collectionF, tagF])

  return (
    <div className="flex flex-col gap-4 p-4 md:p-6">
      <PageHead title="Library" subtitle={`${assets.length} asset${assets.length === 1 ? '' : 's'} · click one to open it in the Studio`} action={
        <button onClick={() => setBatchOpen(true)} className="btn-forge flex h-10 items-center gap-2 px-4 text-[13.5px]"><Plus size={16} /> Batch generate</button>
      } />
      <BatchDialog open={batchOpen} onClose={() => setBatchOpen(false)} />
      <div className="flex flex-wrap gap-2.5">
        <label className="panel-inset flex h-10 min-w-[220px] flex-1 items-center gap-2 px-3">
          <Search size={16} className="text-ink-400" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search names, prompts, categories, tags…" className="w-full bg-transparent text-[13.5px] outline-none placeholder:text-ink-500" />
        </label>
        <Dropdown value={style} options={['All styles', ...STYLES.map((s) => s.label)]} onChange={setStyleFilter} className="w-[160px]" />
        <Dropdown value={sort} options={['Newest', 'Name', 'Triangles', 'Score'] as const} onChange={setSort} label="Sort" className="w-[170px]" />
        <Dropdown value={statusF} options={['Any status', 'Draft', 'Approved', 'Rejected']} onChange={setStatusF} className="w-[150px]" />
        {tags.length > 1 && <Dropdown value={tagF} options={tags} onChange={setTagF} renderOption={(v) => (v === 'All tags' ? v : `#${v}`)} className="w-[160px]" />}
        {collections.length > 1 && <Dropdown value={collectionF} options={collections} onChange={setCollectionF} className="w-[190px]" />}
        <button onClick={() => setFavOnly((f) => !f)} className={`chip h-10 px-3.5 text-[13px] ${favOnly ? '!border-forge-500/60 text-forge-300' : 'text-ink-200'}`}>★ Favorites</button>
      </div>
      {list.length ? (
        <motion.div layout className="grid grid-cols-[repeat(auto-fill,minmax(168px,1fr))] gap-4 [&>*]:!w-full">
          <AnimatePresence>
            {list.map((a, i) => (
              <div key={a.id} onClickCapture={(e) => { if (!(e.target as HTMLElement).closest('button')) setTimeout(() => setPage('studio'), 150) }} className="[&>*]:!w-full">
                <AssetCard a={a} i={i} />
              </div>
            ))}
          </AnimatePresence>
        </motion.div>
      ) : (
        <div className="grid h-60 place-items-center text-[14px] text-ink-400">
          {status === 'offline' ? 'Engine offline — start it to load the library.' : assets.length ? 'No assets match these filters.' : 'No assets yet. Generate one in the Studio.'}
        </div>
      )}
    </div>
  )
}

export function SettingsPage() {
  const app = useApp()
  const [refreshKey, setRefreshKey] = useState(0)
  const { info } = useSystemInfo([refreshKey])
  const { status } = useEngine()
  const [path, setPath] = useState('')
  const [saving, setSaving] = useState(false)
  const [tab, setTabState] = useState<'general' | 'billing'>(() => { try { return localStorage.getItem('af.settings.tab') === 'billing' ? 'billing' : 'general' } catch { return 'general' } })
  const setTab = (t: 'general' | 'billing') => { setTabState(t); try { localStorage.setItem('af.settings.tab', t) } catch { /* private mode */ } }

  const saveBlender = async (value: string) => {
    setSaving(true)
    try {
      await api('/settings', { method: 'PUT', body: JSON.stringify({ blender_path: value }) })
      toast({ title: value ? 'Blender path saved' : 'Using auto-detected Blender' })
      setPath('')
      setRefreshKey((k) => k + 1)
    } catch (e) {
      toast({ title: 'Could not use that path', body: (e as EngineError).message, tone: 'warn' })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="space-y-4 p-4 md:p-6">
      <PageHead title="Settings" subtitle="UI preferences are saved on this device; engine settings in the engine database" />
      <div role="tablist" aria-label="Settings sections" className="flex gap-1 border-b border-white/[0.08]">
        {([['general', 'General'], ['billing', 'Billing']] as const).map(([id, label]) => (
          <button key={id} role="tab" aria-selected={tab === id} onClick={() => setTab(id)}
            className={`-mb-px border-b-2 px-4 py-2 text-[13.5px] font-medium transition-colors ${tab === id ? 'border-forge-500 text-ink-100' : 'border-transparent text-ink-400 hover:text-ink-200'}`}>{label}</button>
        ))}
      </div>
      {tab === 'billing' ? <BillingView /> : (
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel className="p-4">
          <PanelHeader icon={<Cpu />} title="Blender" subtitle="Detected by the engine by running each executable" />
          <div className="mt-3 space-y-2">
            {info?.blender.installs.length ? info.blender.installs.map((b, i) => (
              <div key={b.path} className={`chip flex items-center gap-3 px-3 py-2.5 ${i === 0 ? '!border-forge-500/50' : ''}`}>
                <span className={`size-2 shrink-0 rounded-full ${i === 0 ? 'bg-emerald-400' : 'bg-ink-500'}`} />
                <div className="min-w-0 flex-1">
                  <p className="text-[13.5px] font-medium">Blender {b.version} {i === 0 && <span className="ml-1 text-[11px] text-forge-300">in use</span>}</p>
                  <p className="truncate font-mono text-[11px] text-ink-400" title={b.path}>{b.path}</p>
                </div>
                {i !== 0 && <button disabled={saving} onClick={() => saveBlender(b.path)} className="chip h-8 px-3 text-[12px]">Use</button>}
              </div>
            )) : (
              <p className="text-[13px] text-ink-400">{info ? 'No working Blender found. Enter its path below.' : status === 'online' ? 'Detecting…' : 'Engine offline.'}</p>
            )}
            <form onSubmit={(e) => { e.preventDefault(); if (path.trim()) saveBlender(path.trim()) }} className="flex gap-2 pt-1">
              <input value={path} onChange={(e) => setPath(e.target.value)} placeholder="C:\…\blender.exe" className="panel-inset h-10 min-w-0 flex-1 px-3 font-mono text-[12px] outline-none focus:border-forge-500/50" />
              <button disabled={saving || !path.trim()} className="chip h-10 px-4 text-[13px] disabled:opacity-50">Set path</button>
            </form>
          </div>
        </Panel>

        <ProvidersPanel />
        <RobloxPanel />
        <DiagnosticsPanel />
        <UpdatesPanel />

        <Panel delay={0.1} className="p-4">
          <PanelHeader icon={<Settings2 />} title="Generation Defaults" />
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            <Field label="Default provider"><Dropdown value={app.provider} options={PROVIDERS} onChange={app.setProvider} renderOption={(v) => PROVIDER_LABEL[v]} /></Field>
            <Field label="Quality mode"><Dropdown value={app.settings.quality} options={['Fast', 'Standard', 'High Quality'] as const} onChange={(v) => app.setSettings({ quality: v })} /></Field>
            <Field label="Texture bake device"><BakeDevice /></Field>
            <Field label="AI review provider"><ReviewProvider /></Field>
            <Field label="Engine URL"><div className="panel-inset flex h-10 items-center px-3 font-mono text-[12.5px] text-ink-300">{ENGINE_URL}</div></Field>
            {desktop && (
              <Field label="Desktop app">
                <div className="flex gap-2">
                  <button onClick={() => desktop?.openDataFolder()} className="chip h-10 flex-1 px-3 text-[12.5px]">Open data folder</button>
                  <button onClick={async () => { toast({ title: 'Restarting engine…' }); const ok = await desktop?.restartEngine(); toast({ title: ok ? 'Engine restarted' : 'Engine did not come back', tone: ok ? 'info' : 'warn' }) }}
                    className="chip h-10 flex-1 px-3 text-[12.5px]">Restart engine</button>
                </div>
              </Field>
            )}
            <Field label="Export target"><div className="panel-inset flex h-10 items-center px-3 text-[13px] text-ink-200">{app.exportTarget}</div></Field>
          </div>
        </Panel>

        <div className="grid gap-4 sm:grid-cols-2">
          {[
            { icon: FolderOpen, title: 'Storage', body: info ? info.engine.data_dir : 'Asset and runtime data are stored outside the app source.' },
            { icon: Gauge, title: 'Hardware', body: info ? `${info.cpu_count} CPU threads · one Blender job at a time · ${info.disk_free_gb} GB free` : 'Concurrent job limits and render settings.' },
            { icon: BookOpen, title: 'Knowledge Base', body: 'Optional Obsidian vault integration (planned).' },
            { icon: Brush, title: 'Styles', body: 'Five built-in styles drive geometry, bevels, shading and materials.' },
          ].map((s, i) => (
            <Panel key={s.title} delay={0.12 + 0.04 * i} className="p-4">
              <s.icon size={20} className="text-forge-500" />
              <p className="mt-3 font-medium">{s.title}</p>
              <p className="mt-1 break-all text-[12.5px] leading-snug text-ink-400">{s.body}</p>
            </Panel>
          ))}
        </div>
      </div>
      )}
    </div>
  )
}

function ReviewProvider() {
  const { status, providers } = useEngine()
  const [value, setValue] = useState<string>('auto')
  useEffect(() => {
    if (status === 'online') api<{ review_provider: string | null }>('/settings').then((s) => setValue(s.review_provider ?? 'auto')).catch(() => {})
  }, [status])
  const vision = providers.filter((p) => p.capabilities.includes('image-understanding'))
  const options = ['auto', ...vision.map((p) => p.id)]
  const label = (v: string) => (v === 'auto' ? 'Automatic (first ready)' : `${providers.find((p) => p.id === v)?.name ?? v}${providers.find((p) => p.id === v)?.ready ? '' : ' (not ready)'}`)
  const change = async (v: string) => {
    setValue(v)
    try {
      await api('/settings', { method: 'PUT', body: JSON.stringify({ review_provider: v === 'auto' ? '' : v }) })
      toast({ title: 'AI review provider saved', body: label(v) })
    } catch (e) {
      toast({ title: 'Could not save setting', body: (e as EngineError).message, tone: 'warn' })
    }
  }
  return <Dropdown value={value} options={options} onChange={change} renderOption={label} />
}

function BakeDevice() {
  const { status } = useEngine()
  const [device, setDevice] = useState<'CPU' | 'GPU'>('CPU')
  useEffect(() => {
    if (status === 'online') api<{ render_device: 'CPU' | 'GPU' }>('/settings').then((s) => setDevice(s.render_device)).catch(() => {})
  }, [status])
  const change = async (v: 'CPU' | 'GPU') => {
    setDevice(v)
    try {
      await api('/settings', { method: 'PUT', body: JSON.stringify({ render_device: v }) })
      toast({ title: `Texture baking on ${v}`, body: v === 'GPU' ? 'Uses CUDA/OptiX when available, otherwise falls back to CPU (shown in the job log).' : undefined })
    } catch (e) {
      toast({ title: 'Could not save setting', body: (e as EngineError).message, tone: 'warn' })
    }
  }
  return <Dropdown value={device} options={['CPU', 'GPU'] as const} onChange={change} />
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="block"><span className="mb-1.5 block text-[12px] text-ink-300">{label}</span>{children}</label>
}
