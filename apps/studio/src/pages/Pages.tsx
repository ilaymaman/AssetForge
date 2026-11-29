import { AnimatePresence, motion } from 'motion/react'
import {
  Activity, Box, Bot, Brush, Cpu, FolderOpen, Gauge, Plus, Search, Settings2, Sparkles, Workflow, Server, BookOpen, Wand2, ArrowRight,
} from 'lucide-react'
import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Panel, PanelHeader, Dropdown, toast } from '../components/ui'
import { api, desktop, useEngine, useSystemInfo, ENGINE_URL, EngineError } from '../lib/engine'
import { STYLES, useApp, PROVIDERS, PROVIDER_LABEL } from '../lib/store'
import { StyleThumb } from '../studio/StyleThumbs'
import { AssetCard } from '../studio/StudioPage'
import { ProvidersPanel } from './ProvidersPanel'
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
  const { setPage, project } = useApp()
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
            <StatusRow label="Planner" value="Rule-based (AI planning not wired yet)" tone="idle" />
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
  const [batchOpen, setBatchOpen] = useState(false)
  const collections = useMemo(() => ['All collections', ...Array.from(new Set(assets.map((a) => a.collection).filter(Boolean) as string[])).sort()], [assets])
  const list = useMemo(() => {
    const needle = q.trim().toLowerCase()
    const out = assets.filter((a) =>
      (!needle || `${a.name} ${a.prompt} ${a.category} ${a.style}`.toLowerCase().includes(needle)) &&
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
  }, [assets, q, sort, style, favOnly, statusF, collectionF])

  return (
    <div className="flex flex-col gap-4 p-4 md:p-6">
      <PageHead title="Library" subtitle={`${assets.length} asset${assets.length === 1 ? '' : 's'} · click one to open it in the Studio`} action={
        <button onClick={() => setBatchOpen(true)} className="btn-forge flex h-10 items-center gap-2 px-4 text-[13.5px]"><Plus size={16} /> Batch generate</button>
      } />
      <BatchDialog open={batchOpen} onClose={() => setBatchOpen(false)} />
      <div className="flex flex-wrap gap-2.5">
        <label className="panel-inset flex h-10 min-w-[220px] flex-1 items-center gap-2 px-3">
          <Search size={16} className="text-ink-400" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search names, prompts, categories…" className="w-full bg-transparent text-[13.5px] outline-none placeholder:text-ink-500" />
        </label>
        <Dropdown value={style} options={['All styles', ...STYLES.map((s) => s.label)]} onChange={setStyleFilter} className="w-[160px]" />
        <Dropdown value={sort} options={['Newest', 'Name', 'Triangles', 'Score'] as const} onChange={setSort} label="Sort" className="w-[170px]" />
        <Dropdown value={statusF} options={['Any status', 'Draft', 'Approved', 'Rejected']} onChange={setStatusF} className="w-[150px]" />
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

const DEFAULT_PIPELINE = ['Text Prompt', 'Asset Planning', 'Concept Image', 'Human Approval', 'Blender Modeling', 'Materials', 'Render', 'Technical QA', 'Export']

export function WorkflowsPage() {
  const [sel, setSel] = useState(0)
  return (
    <div className="space-y-4 p-4 md:p-6">
      <PageHead title="Workflows" subtitle="Reusable node-based production pipelines" action={
        <button onClick={() => toast({ title: 'Workflow editor', body: 'The node editor (React Flow) is planned for Milestone 7.' })} className="chip flex h-10 items-center gap-2 px-4 text-[13.5px]"><Plus size={16} /> New Workflow</button>
      } />
      <Panel className="p-4">
        <PanelHeader icon={<Workflow />} title="Text-to-3D Prop" subtitle="Default template · preview of the pipeline graph" />
        <div className="grid-floor mt-4 overflow-x-auto rounded-xl border border-white/[0.05] p-6">
          <div className="flex min-w-max items-center">
            {DEFAULT_PIPELINE.map((n, i) => (
              <div key={n} className="flex items-center">
                <motion.button
                  initial={{ opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.06 * i }}
                  whileHover={{ y: -3 }}
                  onClick={() => setSel(i)}
                  className={`chip w-[132px] p-3 text-left ${sel === i ? '!border-forge-500/70 shadow-[0_0_20px_-6px_rgba(245,165,36,0.6)]' : ''}`}
                >
                  <span className="text-[10.5px] uppercase tracking-wider text-ink-400">Node {i + 1}</span>
                  <span className="mt-1 block text-[13px] font-medium">{n}</span>
                </motion.button>
                {i < DEFAULT_PIPELINE.length - 1 && (
                  <svg width="34" height="12" className="shrink-0"><motion.path d="M0 6h30" stroke="#f5a524" strokeOpacity=".5" strokeWidth="1.5" strokeDasharray="4 4" animate={{ strokeDashoffset: [8, 0] }} transition={{ repeat: Infinity, duration: 0.8, ease: 'linear' }} /><path d="M28 2l5 4-5 4" fill="none" stroke="#f5a524" strokeOpacity=".6" /></svg>
                )}
              </div>
            ))}
          </div>
        </div>
      </Panel>
    </div>
  )
}

const AGENTS = [
  { name: 'Art Director', role: 'Interprets intent, defines shape, color and material direction.' },
  { name: 'Concept Artist', role: 'Produces concepts, orthographic sheets and variations.' },
  { name: '3D Artist', role: 'Plans and executes Blender modeling with the toolkit.' },
  { name: 'Texture Artist', role: 'Materials, UVs, PBR maps and reskins.' },
  { name: 'Technical Artist', role: 'Topology, budgets, pivots, scale and export prep.' },
  { name: 'Quality Inspector', role: 'Reviews renders against concept and style.' },
  { name: 'Knowledge Manager', role: 'Records approved techniques and project knowledge.' },
  { name: 'Workflow Supervisor', role: 'Coordinates stages, approvals and retry limits.' },
]

export function AgentsPage() {
  return (
    <div className="space-y-4 p-4 md:p-6">
      <PageHead title="Agents" subtitle="Specialized AI production agents" />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {AGENTS.map((a, i) => (
          <Panel key={a.name} delay={0.04 * i} className="group p-4 transition-transform duration-300 hover:-translate-y-1">
            <div className="flex items-center gap-3">
              <div className="grid size-10 place-items-center rounded-xl border border-forge-500/30 bg-forge-500/10 text-forge-400 transition-transform group-hover:scale-110"><Bot size={19} /></div>
              <div>
                <p className="font-medium">{a.name}</p>
                <p className="text-[11.5px] text-ink-400">{a.name === '3D Artist' ? 'Active · Claude Code CLI planner' : 'Not implemented yet'}</p>
              </div>
            </div>
            <p className="mt-3 text-[13px] leading-snug text-ink-300">{a.role}</p>
          </Panel>
        ))}
      </div>
      <SkillLibrary />
    </div>
  )
}

interface SkillInfo { id: string; name: string; version: string; description: string; categories: string[]; styles: string[]; tags: string[]; toolkit_ops: string[] }

function SkillLibrary() {
  const { status } = useEngine()
  const { style } = useApp()
  const [skills, setSkills] = useState<SkillInfo[]>([])
  const [q, setQ] = useState('stylized treasure chest with gold trim')
  const [picked, setPicked] = useState<{ id: string; reasons: string[] }[]>([])
  useEffect(() => { if (status === 'online') api<SkillInfo[]>('/skills').then(setSkills).catch(() => {}) }, [status])
  useEffect(() => {
    if (status !== 'online' || !q.trim()) { setPicked([]); return }
    const t = setTimeout(() => {
      api<{ id: string; reasons: string[] }[]>(`/skills/retrieve?prompt=${encodeURIComponent(q)}&style=${style}`).then(setPicked).catch(() => {})
    }, 250)
    return () => clearTimeout(t)
  }, [q, style, status])
  const pickedIds = new Map(picked.map((p) => [p.id, p.reasons]))
  return (
    <Panel delay={0.2} className="p-4">
      <PanelHeader icon={<BookOpen />} title="Skill Library" subtitle={`${skills.length} skills · agents receive only the relevant ones for each request`} />
      <label className="panel-inset mt-3 flex h-10 items-center gap-2 px-3">
        <Search size={15} className="text-ink-400" />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Try a prompt to preview skill retrieval…" className="w-full bg-transparent text-[13px] outline-none placeholder:text-ink-500" />
        <span className="shrink-0 text-[11px] text-ink-500">style: {style}</span>
      </label>
      <div className="mt-3 grid gap-2.5 sm:grid-cols-2 xl:grid-cols-3">
        {skills.map((s) => {
          const reasons = pickedIds.get(s.id)
          return (
            <motion.div key={s.id} layout className={`chip p-3 transition-all ${reasons ? '!border-forge-500/60 shadow-[0_0_18px_-8px_rgba(245,165,36,0.7)]' : 'opacity-60'}`}>
              <div className="flex items-center gap-2">
                <p className="flex-1 truncate text-[13px] font-medium">{s.name}</p>
                <span className="text-[10.5px] text-ink-500">v{s.version}</span>
              </div>
              <p className="mt-1 line-clamp-2 text-[11.5px] leading-snug text-ink-400">{s.description}</p>
              {reasons && <p className="mt-1.5 truncate font-mono text-[10.5px] text-forge-300">✓ {reasons.join(' · ')}</p>}
            </motion.div>
          )
        })}
      </div>
    </Panel>
  )
}

const STYLE_INFO: Record<string, string> = {
  stylized: 'Chunky silhouettes, soft bevels, warm hand-tuned palettes.',
  lowpoly: 'Flat-shaded facets, strict triangle budgets, bold shapes.',
  studded: 'Classic Roblox studs, plastic materials, blocky forms.',
  realistic: 'PBR materials, measured proportions, surface wear.',
  simulator: 'Bright, readable, oversized props built for progression tiers.',
}

export function StylesPage() {
  const { style, setStyle } = useApp()
  return (
    <div className="space-y-4 p-4 md:p-6">
      <PageHead title="Styles" subtitle="Art direction that drives planning, geometry, materials and QA" action={
        <button onClick={() => toast({ title: 'Custom styles', body: 'The custom style editor is planned for Milestone 4.' })} className="chip flex h-10 items-center gap-2 px-4 text-[13.5px]"><Brush size={16} /> New Style</button>
      } />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {STYLES.map((s, i) => (
          <Panel key={s.id} delay={0.05 * i} className={`group cursor-pointer overflow-hidden transition-all duration-300 hover:-translate-y-1 ${style === s.id ? '!border-forge-500/60' : ''}`}>
            <button onClick={() => setStyle(s.id)} className="w-full text-left">
              <div className="grid-floor relative grid h-40 place-items-center border-b border-white/[0.05] bg-gradient-to-b from-ink-800 to-ink-900">
                <div className="absolute size-28 rounded-full bg-forge-500/10 blur-2xl transition-opacity group-hover:opacity-100" />
                <span className="relative transition-transform duration-500 group-hover:scale-110 group-hover:-rotate-3"><StyleThumb id={s.id} size={96} /></span>
              </div>
              <div className="p-4">
                <div className="flex items-center justify-between">
                  <p className="font-semibold">{s.label}</p>
                  {style === s.id && <span className="rounded-full bg-forge-500/15 px-2 py-0.5 text-[11px] text-forge-300">Active</span>}
                </div>
                <p className="mt-1 text-[13px] text-ink-300">{STYLE_INFO[s.id]}</p>
                <p className="mt-2 text-[11.5px] text-ink-500">Reference images: collection pending</p>
              </div>
            </button>
          </Panel>
        ))}
      </div>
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
