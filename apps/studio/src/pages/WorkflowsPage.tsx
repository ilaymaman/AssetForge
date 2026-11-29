import '@xyflow/react/dist/style.css'
import {
  addEdge, Background, Controls, Handle, MiniMap, Position, ReactFlow, ReactFlowProvider, useEdgesState, useNodesState, useReactFlow,
  type Connection, type Edge, type Node, type NodeProps,
} from '@xyflow/react'
import { AnimatePresence, motion } from 'motion/react'
import { CheckCircle2, Copy, Download, FilePlus2, LayoutTemplate, Loader2, Play, Save, ShieldCheck, Trash2, Upload, Workflow, XCircle } from 'lucide-react'
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { Dropdown, Panel, PanelHeader, toast } from '../components/ui'
import { api, EngineError, isBusy, useEngine, type Job } from '../lib/engine'
import { PROVIDERS, PROVIDER_LABEL, STYLES, useApp } from '../lib/store'

interface ParamSpec { type: string; default: unknown; choices?: unknown[]; min?: number; max?: number }
interface NodeType { label: string; group: string; inputs: Record<string, string>; outputs: Record<string, string>; params: Record<string, ParamSpec>; doc: string; required?: string[]; available?: boolean }
interface Graph { nodes: { id: string; type: string; params?: Record<string, unknown>; position?: { x: number; y: number } }[]; edges: { id: string; source: string; sourceHandle?: string | null; target: string; targetHandle?: string | null }[] }
interface WorkflowDoc { id: string; name: string; description: string; graph: Graph; version: number; errors: string[]; runs: { id: string; status: string; created_at: number; error: string | null }[] }
interface Template { name: string; description: string; requires: string; limitations: string; graph: Graph; errors: string[] }

const TYPE_COLOR: Record<string, string> = { text: '#9a9ba6', images: '#3ec1ff', spec: '#b05cff', asset: '#f5a524', assets: '#ff8a3d', review: '#34d399', flow: '#fb7185' }
const STATUS_RING: Record<string, string> = { running: 'ring-2 ring-forge-400 shadow-[0_0_24px_-4px_rgba(245,165,36,0.8)]', done: 'ring-1 ring-emerald-400/70', failed: 'ring-2 ring-rose-400', skipped: 'opacity-50' }

const RegistryCtx = createContext<{ registry: Record<string, NodeType>; status: Record<string, string> }>({ registry: {}, status: {} })

type FlowNodeData = { type: string; params: Record<string, unknown> }

function FlowNode({ id, data, selected }: NodeProps<Node<FlowNodeData>>) {
  const { registry, status } = useContext(RegistryCtx)
  const spec = registry[data.type]
  if (!spec) return <div className="panel p-2 text-[11px] text-rose-300">Unknown node {data.type}</div>
  const ins = Object.entries(spec.inputs)
  const outs = Object.entries(spec.outputs)
  const st = status[`node:${id}`]
  const rows = Math.max(ins.length, outs.length, 1)
  return (
    <div className={`panel min-w-[190px] !rounded-xl transition-shadow ${selected ? '!border-forge-500/70' : ''} ${st ? STATUS_RING[st] ?? '' : ''} ${spec.available === false ? 'opacity-60' : ''}`}>
      <div className="flex items-center gap-2 border-b border-white/[0.06] px-3 py-2">
        <span className="text-[10px] uppercase tracking-wide text-ink-500">{spec.group}</span>
        <span className="flex-1 truncate text-[12.5px] font-semibold text-ink-100">{spec.label}</span>
        {st === 'running' && <Loader2 size={12} className="animate-spin text-forge-400" />}
        {st === 'done' && <CheckCircle2 size={12} className="text-emerald-400" />}
        {st === 'failed' && <XCircle size={12} className="text-rose-400" />}
      </div>
      <div className="relative px-3 py-2" style={{ height: rows * 22 + 8 }}>
        {ins.map(([port, t], i) => (
          <div key={port} className="absolute left-0 flex items-center" style={{ top: 8 + i * 22 }}>
            <Handle type="target" position={Position.Left} id={port} style={{ background: TYPE_COLOR[t], width: 9, height: 9, border: '2px solid #121318' }} />
            <span className="ml-3 text-[10.5px] text-ink-300">{port}{spec.required?.includes(port) ? '*' : ''}</span>
          </div>
        ))}
        {outs.map(([port, t], i) => (
          <div key={port} className="absolute right-0 flex items-center" style={{ top: 8 + i * 22 }}>
            <span className="mr-3 text-[10.5px] text-ink-300">{port}</span>
            <Handle type="source" position={Position.Right} id={port} style={{ background: TYPE_COLOR[t], width: 9, height: 9, border: '2px solid #121318' }} />
          </div>
        ))}
      </div>
    </div>
  )
}

const nodeTypes = { af: FlowNode }

function toFlow(g: Graph): { nodes: Node<FlowNodeData>[]; edges: Edge[] } {
  return {
    nodes: g.nodes.map((n, i) => ({ id: n.id, type: 'af', position: n.position ?? { x: 60 + (i % 5) * 240, y: 60 + Math.floor(i / 5) * 160 }, data: { type: n.type, params: n.params ?? {} } })),
    edges: g.edges.map((e) => ({ ...e, sourceHandle: e.sourceHandle ?? undefined, targetHandle: e.targetHandle ?? undefined, animated: true, style: { stroke: '#f5a52499', strokeWidth: 1.6 } })),
  }
}
function fromFlow(nodes: Node<FlowNodeData>[], edges: Edge[]): Graph {
  return {
    nodes: nodes.map((n) => ({ id: n.id, type: n.data.type, params: n.data.params, position: { x: Math.round(n.position.x), y: Math.round(n.position.y) } })),
    edges: edges.map((e) => ({ id: e.id, source: e.source, sourceHandle: e.sourceHandle ?? null, target: e.target, targetHandle: e.targetHandle ?? null })),
  }
}

function ParamEditor({ name, spec, value, onChange, variants, assets }: { name: string; spec: ParamSpec; value: unknown; onChange: (v: unknown) => void; variants: string[]; assets: { id: string; name: string }[] }) {
  const v = value ?? spec.default
  const cls = 'panel-inset h-9 w-full px-2.5 text-[12.5px] outline-none focus:border-forge-500/50'
  switch (spec.type) {
    case 'bool':
      return <label className="flex items-center gap-2 text-[12.5px]"><input type="checkbox" checked={Boolean(v)} onChange={(e) => onChange(e.target.checked)} className="accent-[#f5a524]" /> {name}</label>
    case 'int': case 'number':
      return <input type="number" value={Number(v)} min={spec.min} max={spec.max} onChange={(e) => onChange(Number(e.target.value))} className={cls} />
    case 'enum':
      return <select value={String(v)} onChange={(e) => onChange(typeof spec.default === 'number' ? Number(e.target.value) : e.target.value)} className={cls}>{(spec.choices ?? []).map((c) => <option key={String(c)} value={String(c)}>{String(c)}</option>)}</select>
    case 'style':
      return <select value={String(v)} onChange={(e) => onChange(e.target.value)} className={cls}><option value="">(prompt's style)</option>{STYLES.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}</select>
    case 'provider':
      return <select value={String(v)} onChange={(e) => onChange(e.target.value)} className={cls}><option value="">(automatic)</option>{PROVIDERS.map((p) => <option key={p} value={p}>{PROVIDER_LABEL[p]}</option>)}</select>
    case 'lines':
      return <textarea value={(v as string[] ?? []).join('\n')} rows={4} onChange={(e) => onChange(e.target.value.split('\n').map((x) => x.trim()).filter(Boolean))} className="panel-inset w-full resize-y p-2 text-[12.5px] outline-none" />
    case 'variants':
      return (
        <div className="flex flex-wrap gap-1">{variants.map((x) => {
          const on = (v as string[] ?? []).includes(x)
          return <button key={x} onClick={() => onChange(on ? (v as string[]).filter((y) => y !== x) : [...(v as string[] ?? []), x])} className={`rounded-md border px-2 py-1 text-[11.5px] ${on ? 'border-forge-500/70 bg-forge-500/15 text-forge-200' : 'border-white/10 text-ink-300'}`}>{x}</button>
        })}</div>
      )
    case 'formats':
      return (
        <div className="flex gap-3">{['glb', 'fbx', 'blend'].map((f) => {
          const on = (v as string[] ?? []).includes(f)
          return <label key={f} className="flex items-center gap-1.5 text-[12.5px]"><input type="checkbox" checked={on} onChange={() => onChange(on ? (v as string[]).filter((y) => y !== f) : [...(v as string[] ?? []), f])} className="accent-[#f5a524]" />.{f}</label>
        })}</div>
      )
    case 'asset':
      return <select value={String(v)} onChange={(e) => onChange(e.target.value)} className={cls}><option value="">(choose when running)</option>{assets.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select>
    case 'uploads':
      return <p className="text-[11.5px] text-ink-400">Reference uploads are attached when you run the workflow.</p>
    default:
      return <textarea value={String(v ?? '')} rows={2} onChange={(e) => onChange(e.target.value)} className="panel-inset w-full resize-y p-2 text-[12.5px] outline-none" />
  }
}

function Editor({ doc, registry, onSaved, onDeleted }: { doc: WorkflowDoc; registry: Record<string, NodeType>; onSaved: (d: WorkflowDoc) => void; onDeleted: () => void }) {
  const init = useMemo(() => toFlow(doc.graph), [doc.id])  // eslint-disable-line react-hooks/exhaustive-deps
  const [nodes, setNodes, onNodesChange] = useNodesState<Node<FlowNodeData>>(init.nodes)
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>(init.edges)
  const [name, setName] = useState(doc.name)
  const [errors, setErrors] = useState<string[]>(doc.errors)
  const [selected, setSelected] = useState<string | null>(null)
  const [variants, setVariants] = useState<string[]>([])
  const [runOpen, setRunOpen] = useState(false)
  const [runJob, setRunJob] = useState<string | null>(doc.runs[0]?.id ?? null)
  const engine = useEngine()
  const app = useApp()
  const rf = useReactFlow()
  const importRef = useRef<HTMLInputElement>(null)
  useEffect(() => { api<string[]>('/variants').then(setVariants).catch(() => {}) }, [])
  useEffect(() => { const f = toFlow(doc.graph); setNodes(f.nodes); setEdges(f.edges); setName(doc.name); setErrors(doc.errors); setRunJob(doc.runs[0]?.id ?? null) }, [doc.id])  // eslint-disable-line react-hooks/exhaustive-deps

  const job: Job | undefined = engine.jobs.find((j) => j.id === runJob)
  const status = (job?.stages ?? {}) as Record<string, string>

  const isValidConnection = useCallback((c: Connection | Edge) => {
    const s = nodes.find((n) => n.id === c.source), t = nodes.find((n) => n.id === c.target)
    if (!s || !t || s.id === t.id) return false
    const so = registry[s.data.type]?.outputs[c.sourceHandle ?? ''], ti = registry[t.data.type]?.inputs[c.targetHandle ?? '']
    return !!so && !!ti && (so === ti || (so === 'asset' && ti === 'assets') || (so === 'assets' && ti === 'asset') || (so === 'flow' && ti === 'asset'))
  }, [nodes, registry])

  const onConnect = useCallback((c: Connection) => setEdges((es) => addEdge({ ...c, id: `e${Date.now()}`, animated: true, style: { stroke: '#f5a52499', strokeWidth: 1.6 } }, es)), [setEdges])

  const graph = () => fromFlow(nodes, edges)
  const save = async () => {
    try {
      const d = await api<WorkflowDoc>(`/workflows/${doc.id}`, { method: 'PUT', body: JSON.stringify({ name, description: doc.description, graph: graph() }) })
      setErrors(d.errors)
      onSaved(d)
      toast({ title: `Saved (version ${d.version})`, body: d.errors.length ? `${d.errors.length} validation issue(s) — see the list` : 'Workflow is valid', tone: d.errors.length ? 'warn' : 'info' })
    } catch (e) { toast({ title: 'Save failed', body: (e as EngineError).message, tone: 'warn' }) }
  }
  const addNode = (type: string) => {
    const id = `${type.split('_')[0]}_${Math.random().toString(36).slice(2, 6)}`
    const params = Object.fromEntries(Object.entries(registry[type].params).map(([k, s]) => [k, s.default]))
    const center = rf.screenToFlowPosition({ x: window.innerWidth / 2, y: window.innerHeight / 2 })
    setNodes((ns) => [...ns, { id, type: 'af', position: { x: center.x + Math.random() * 40, y: center.y + Math.random() * 40 }, data: { type, params } }])
    setSelected(id)
  }
  const sel = nodes.find((n) => n.id === selected)
  const setParam = (k: string, v: unknown) => setNodes((ns) => ns.map((n) => (n.id === selected ? { ...n, data: { ...n.data, params: { ...n.data.params, [k]: v } } } : n)))
  const groups = useMemo(() => Object.entries(registry).reduce<Record<string, [string, NodeType][]>>((acc, [k, v]) => { (acc[v.group] ??= []).push([k, v]); return acc }, {}), [registry])

  const exportJson = () => {
    const blob = new Blob([JSON.stringify({ name, description: doc.description, graph: graph() }, null, 2)], { type: 'application/json' })
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `${name.replace(/[^a-z0-9-_]+/gi, '_')}.afworkflow.json`; a.click()
  }
  const importJson = async (f: File | undefined) => {
    if (!f) return
    try {
      const d = JSON.parse(await f.text())
      const fl = toFlow(d.graph); setNodes(fl.nodes); setEdges(fl.edges); setName(d.name ?? name)
      toast({ title: 'Workflow imported — save to keep it' })
    } catch { toast({ title: 'Not a workflow file', tone: 'warn' }) }
  }
  const remove = async () => {
    if (!window.confirm(`Delete workflow "${name}"?`)) return
    await api(`/workflows/${doc.id}`, { method: 'DELETE' }); onDeleted()
  }
  const duplicate = async () => { onSaved(await api<WorkflowDoc>(`/workflows/${doc.id}/duplicate`, { method: 'POST' })); toast({ title: 'Duplicated' }) }

  return (
    <RegistryCtx.Provider value={{ registry, status }}>
      <div className="flex min-h-0 flex-1 flex-col gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <input value={name} onChange={(e) => setName(e.target.value)} className="panel-inset h-10 min-w-[200px] flex-1 px-3 text-[14px] font-medium outline-none" />
          <button onClick={save} className="chip flex h-10 items-center gap-2 px-3 text-[13px]"><Save size={15} /> Save</button>
          <button onClick={() => setRunOpen(true)} disabled={isBusy(job ?? null)} className="btn-forge flex h-10 items-center gap-2 px-4 text-[13px]"><Play size={15} /> Run</button>
          <button onClick={duplicate} className="chip grid size-10 place-items-center" title="Duplicate"><Copy size={15} /></button>
          <button onClick={exportJson} className="chip grid size-10 place-items-center" title="Export JSON"><Download size={15} /></button>
          <button onClick={() => importRef.current?.click()} className="chip grid size-10 place-items-center" title="Import JSON"><Upload size={15} /></button>
          <input ref={importRef} type="file" accept=".json" hidden onChange={(e) => { importJson(e.target.files?.[0]); e.target.value = '' }} />
          <button onClick={remove} className="chip grid size-10 place-items-center text-rose-300" title="Delete"><Trash2 size={15} /></button>
        </div>
        {job?.status === 'waiting' && (
          <motion.div initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} className="flex flex-wrap items-center gap-3 rounded-xl border border-forge-500/40 bg-forge-500/10 px-4 py-2.5">
            <ShieldCheck size={18} className="text-forge-300" />
            <p className="flex-1 text-[13px]">Run is waiting for your approval{job.asset_id ? ' — open the asset in the Studio to inspect it' : ''}.</p>
            <button onClick={async () => { await api(`/jobs/${job.id}/approval`, { method: 'POST', body: JSON.stringify({ approve: true }) }); toast({ title: 'Approved' }) }} className="btn-forge h-9 px-4 text-[13px]">Approve</button>
            <button onClick={async () => { const note = window.prompt('Why reject?') ?? ''; await api(`/jobs/${job.id}/approval`, { method: 'POST', body: JSON.stringify({ approve: false, note }) }) }} className="chip h-9 px-4 text-[13px] text-rose-300">Reject</button>
          </motion.div>
        )}
        <div className="grid min-h-[560px] flex-1 gap-3 xl:grid-cols-[160px_1fr_250px]">
          <Panel className="max-h-[70vh] overflow-y-auto p-3">
            {Object.entries(groups).map(([g, items]) => (
              <div key={g} className="mb-3">
                <p className="mb-1 text-[10.5px] uppercase tracking-wide text-ink-500">{g}</p>
                {items.map(([k, v]) => (
                  <button key={k} onClick={() => addNode(k)} title={v.doc} disabled={v.available === false}
                    className="mb-1 w-full rounded-md border border-white/[0.06] px-2 py-1.5 text-left text-[12px] text-ink-200 hover:border-forge-500/40 hover:text-ink-100 disabled:opacity-40">+ {v.label}</button>
                ))}
              </div>
            ))}
          </Panel>
          <div className="panel relative overflow-hidden" style={{ minHeight: 520 }}>
            <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} onNodesChange={onNodesChange} onEdgesChange={onEdgesChange} onConnect={onConnect}
              isValidConnection={isValidConnection} onNodeClick={(_, n) => setSelected(n.id)} onPaneClick={() => setSelected(null)} fitView
              defaultEdgeOptions={{ animated: true }} deleteKeyCode={['Backspace', 'Delete']} proOptions={{ hideAttribution: true }}>
              <Background color="#2a2b33" gap={22} />
              <Controls />
              <MiniMap pannable zoomable nodeColor={() => '#f5a524'} maskColor="rgba(8,9,12,0.7)" style={{ background: '#121318' }} />
            </ReactFlow>
          </div>
          <Panel className="max-h-[70vh] overflow-y-auto p-3">
            {sel ? (
              <>
                <p className="text-[13.5px] font-semibold">{registry[sel.data.type]?.label}</p>
                <p className="mt-0.5 text-[11.5px] leading-snug text-ink-400">{registry[sel.data.type]?.doc}</p>
                <p className="mt-1 font-mono text-[10.5px] text-ink-500">{sel.id}</p>
                <div className="mt-3 space-y-3">
                  {Object.entries(registry[sel.data.type]?.params ?? {}).map(([k, s]) => (
                    <div key={k}>
                      {s.type !== 'bool' && <p className="mb-1 text-[11px] uppercase tracking-wide text-ink-500">{k.replace('_', ' ')}</p>}
                      <ParamEditor name={k} spec={s} value={sel.data.params[k]} onChange={(v) => setParam(k, v)} variants={variants} assets={engine.assets} />
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <>
                <p className="text-[13px] font-semibold">Validation</p>
                {errors.length ? <ul className="mt-2 space-y-1.5 text-[11.5px] text-rose-300">{errors.map((e) => <li key={e}>• {e}</li>)}</ul>
                  : <p className="mt-2 flex items-center gap-1.5 text-[12px] text-emerald-300"><CheckCircle2 size={14} /> Valid (as of last save)</p>}
                <p className="mt-4 text-[13px] font-semibold">Runs</p>
                <div className="mt-2 space-y-1">
                  {doc.runs.length ? doc.runs.map((r) => (
                    <button key={r.id} onClick={() => setRunJob(r.id)} className={`flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-[11.5px] hover:bg-white/[0.04] ${runJob === r.id ? 'bg-white/[0.05]' : ''}`}>
                      <span className={`size-1.5 rounded-full ${r.status === 'succeeded' ? 'bg-emerald-400' : r.status === 'failed' ? 'bg-rose-400' : 'bg-forge-400'}`} />
                      <span className="flex-1 truncate">{new Date(r.created_at * 1000).toLocaleString()}</span><span className="text-ink-500">{r.status}</span>
                    </button>
                  )) : <p className="text-[11.5px] text-ink-500">No runs yet.</p>}
                </div>
                {job?.error && <p className="mt-2 text-[11.5px] text-rose-300">{job.error}</p>}
                <p className="mt-4 text-[11px] text-ink-500">Port colors: {Object.entries(TYPE_COLOR).map(([t, c]) => <span key={t} className="mr-2 whitespace-nowrap"><span className="mr-1 inline-block size-2 rounded-full" style={{ background: c }} />{t}</span>)}</p>
              </>
            )}
          </Panel>
        </div>
      </div>
      <RunDialog open={runOpen} onClose={() => setRunOpen(false)} needsAsset={nodes.some((n) => n.data.type === 'asset_input' && !n.data.params.asset_id)}
        onRun={async (body) => {
          await save()
          try {
            const j = await api<Job>(`/workflows/${doc.id}/run`, { method: 'POST', body: JSON.stringify({ ...body, project: app.project, provider: app.provider === 'rule-based' ? 'claude-code' : app.provider }) })
            setRunJob(j.id); setRunOpen(false); await engine.refresh()
            toast({ title: 'Workflow started', body: 'Node status updates live on the canvas.' })
          } catch (e) { toast({ title: 'Cannot run', body: (e as EngineError).message, tone: 'warn' }) }
        }} />
    </RegistryCtx.Provider>
  )
}

function RunDialog({ open, onClose, onRun, needsAsset }: { open: boolean; onClose: () => void; needsAsset: boolean; onRun: (b: Record<string, unknown>) => void }) {
  const app = useApp()
  const { assets } = useEngine()
  const [prompt, setPrompt] = useState(app.prompt)
  const [assetId, setAssetId] = useState('')
  const [quality, setQuality] = useState<'Fast' | 'Standard' | 'High Quality'>(app.settings.quality)
  return (
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-[90] grid place-items-center bg-black/60 p-4 backdrop-blur-sm" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onMouseDown={onClose}>
          <motion.div onMouseDown={(e) => e.stopPropagation()} initial={{ y: 14, opacity: 0 }} animate={{ y: 0, opacity: 1 }} className="panel w-full max-w-md p-5">
            <h2 className="text-[17px] font-semibold">Run workflow</h2>
            <p className="mt-0.5 text-[12px] text-ink-400">Style {app.style} · provider {PROVIDER_LABEL[app.provider]} · project {app.project}</p>
            <textarea value={prompt} onChange={(e) => setPrompt(e.target.value)} rows={3} placeholder="Prompt (used by Text prompt nodes with empty text)" className="panel-inset mt-3 w-full resize-none p-2.5 text-[13px] outline-none" />
            {needsAsset && (
              <select value={assetId} onChange={(e) => setAssetId(e.target.value)} className="panel-inset mt-2 h-10 w-full px-2.5 text-[13px] outline-none">
                <option value="">Choose the input asset…</option>{assets.map((a) => <option key={a.id} value={a.id}>{a.name} (v{a.current_version})</option>)}
              </select>
            )}
            <div className="mt-2"><Dropdown value={quality} options={['Fast', 'Standard', 'High Quality'] as const} onChange={setQuality} label="Quality" /></div>
            <button onClick={() => onRun({ prompt, style: app.style, asset_id: assetId || null, quality })} disabled={needsAsset && !assetId} className="btn-forge mt-3 h-11 w-full text-[14px]">Start</button>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

export function WorkflowsPage() {
  const { status } = useEngine()
  const [registry, setRegistry] = useState<Record<string, NodeType>>({})
  const [docs, setDocs] = useState<WorkflowDoc[]>([])
  const [tpls, setTpls] = useState<Template[]>([])
  const [current, setCurrent] = useState<string | null>(null)
  const load = useCallback(async () => {
    const [r, d, t] = await Promise.all([api<Record<string, NodeType>>('/workflow-nodes'), api<WorkflowDoc[]>('/workflows'), api<Template[]>('/workflow-templates')])
    setRegistry(r); setDocs(d); setTpls(t)
    setCurrent((c) => c ?? d[0]?.id ?? null)
  }, [])
  useEffect(() => { if (status === 'online') load().catch(() => {}) }, [status, load])
  // refresh run history/validation when any job changes state (finished, waiting for approval, …)
  const { jobs } = useEngine()
  const jobSig = jobs.slice(0, 20).map((j) => `${j.id}:${j.status}`).join('|')
  useEffect(() => {
    if (status !== 'online') return
    const t = setTimeout(() => { api<WorkflowDoc[]>('/workflows').then(setDocs).catch(() => {}) }, 300)
    return () => clearTimeout(t)
  }, [jobSig, status])
  const create = async (t?: Template) => {
    const d = await api<WorkflowDoc>('/workflows', { method: 'POST', body: JSON.stringify(t ? { name: t.name, description: t.description, graph: t.graph } : { name: 'New workflow', graph: { nodes: [{ id: 'prompt', type: 'prompt', params: { text: '', style: 'stylized' }, position: { x: 80, y: 120 } }], edges: [] } }) })
    setDocs((ds) => [d, ...ds]); setCurrent(d.id)
  }
  const doc = docs.find((d) => d.id === current)
  return (
    <div className="flex h-full min-h-0 flex-col gap-4 p-4 md:p-6">
      <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[26px] font-semibold tracking-[-0.02em]">Workflow Builder</h1>
          <p className="mt-1 text-[14px] text-ink-300">Typed node pipelines: AI planning, Blender, validation, review, repair, approvals, reskins and export.</p>
        </div>
        <button onClick={() => create()} className="chip flex h-10 items-center gap-2 px-4 text-[13.5px]"><FilePlus2 size={15} /> New workflow</button>
      </motion.div>
      <div className="grid min-h-0 flex-1 gap-4 2xl:grid-cols-[220px_1fr]">
        <Panel className="max-h-[78vh] overflow-y-auto p-3">
          <PanelHeader icon={<Workflow />} title="My workflows" />
          <div className="mt-2 space-y-1">
            {docs.map((d) => (
              <button key={d.id} onClick={() => setCurrent(d.id)} className={`w-full rounded-lg px-2.5 py-2 text-left text-[12.5px] transition-colors ${d.id === current ? 'bg-forge-500/15 text-ink-100' : 'text-ink-300 hover:bg-white/[0.04]'}`}>
                <p className="truncate font-medium">{d.name}</p>
                <p className="text-[10.5px] text-ink-500">v{d.version} · {d.errors.length ? `${d.errors.length} issue(s)` : 'valid'} · {d.runs.length} runs</p>
              </button>
            ))}
            {!docs.length && <p className="px-1 text-[12px] text-ink-500">None yet — start from a template.</p>}
          </div>
          <p className="mt-4 flex items-center gap-1.5 text-[11px] uppercase tracking-wide text-ink-500"><LayoutTemplate size={12} /> Templates</p>
          <div className="mt-1 space-y-1">
            {tpls.map((t) => (
              <button key={t.name} onClick={() => create(t)} title={`${t.description}\nRequires: ${t.requires}${t.limitations ? `\nLimitations: ${t.limitations}` : ''}`}
                className="w-full rounded-lg px-2.5 py-1.5 text-left text-[12px] text-ink-300 hover:bg-white/[0.04] hover:text-ink-100">+ {t.name}</button>
            ))}
          </div>
        </Panel>
        {doc && Object.keys(registry).length ? (
          <ReactFlowProvider>
            <Editor key={doc.id} doc={doc} registry={registry} onSaved={(d) => { setDocs((ds) => [d, ...ds.filter((x) => x.id !== d.id)]); setCurrent(d.id) }}
              onDeleted={() => { setDocs((ds) => ds.filter((x) => x.id !== doc.id)); setCurrent(null) }} />
          </ReactFlowProvider>
        ) : (
          <Panel className="grid place-items-center p-10 text-[13px] text-ink-400">{status === 'online' ? 'Create a workflow or start from a template.' : 'Engine offline.'}</Panel>
        )}
      </div>
    </div>
  )
}
