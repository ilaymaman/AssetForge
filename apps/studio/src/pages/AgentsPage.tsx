import { AnimatePresence, motion } from 'motion/react'
import { BookOpen, Bot, Download, History, Plus, RotateCcw, Save, Search, Trash2, Upload, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { Panel, PanelHeader, ease, toast } from '../components/ui'
import { api, EngineError, fileUrl, useEngine } from '../lib/engine'
import { PROVIDERS, PROVIDER_LABEL, useApp } from '../lib/store'

interface Agent {
  id: string; name: string; role: string; description: string; instructions: string; provider: string | null; model: string | null
  tools: string[]; skills: string[]; knowledge: { project: boolean; style: boolean; global: boolean }; permissions: string[]; retry_limit: number
  enabled: boolean; builtin: boolean; activity: { job_id: string; action: string; provider: string; ok: number; seconds: number; error: string; ts: number }[]
}
interface SkillInfo {
  id: string; name: string; version: string; description: string; categories: string[]; styles: string[]; tags: string[]; toolkit_ops: string[]
  enabled: boolean; builtin: boolean; modified: boolean; doc: string; manifest: Record<string, unknown>; history: { stamp: string; version: string; note: string }[]
}
const TOOLS = ['toolkit_ops', 'skill_library', 'style_references', 'project_knowledge', 'render_images', 'technical_report', 'image_generation']
const PERMS = ['plan_models', 'revise_models', 'review_assets', 'analyze_styles', 'write_knowledge', 'approve_assets', 'spend_paid_api']
const ROLES = ['art_director', 'concept_artist', '3d_artist', 'texture_artist', 'technical_artist', 'quality_inspector', 'knowledge_manager', 'workflow_supervisor', 'custom']
const IMPLEMENTED_ROLES: Record<string, string> = { '3d_artist': 'plans & revises models', quality_inspector: 'reviews renders', art_director: 'analyzes styles' }

function Drawer({ children, onClose }: { children: ReactNode; onClose: () => void }) {
  return (
    <motion.div className="fixed inset-0 z-[80] flex justify-end bg-black/50 backdrop-blur-sm" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onMouseDown={onClose}>
      <motion.aside onMouseDown={(e) => e.stopPropagation()} initial={{ x: 60, opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={{ x: 60, opacity: 0 }} transition={{ duration: 0.28, ease }}
        className="panel h-full w-full max-w-2xl overflow-y-auto rounded-none p-5">{children}</motion.aside>
    </motion.div>
  )
}
const L = ({ t, children }: { t: string; children: ReactNode }) => <div><p className="mb-1 text-[11px] uppercase tracking-wide text-ink-500">{t}</p>{children}</div>
const toggle = (list: string[], x: string) => (list.includes(x) ? list.filter((y) => y !== x) : [...list, x])
const Chips = ({ all, value, onChange }: { all: string[]; value: string[]; onChange: (v: string[]) => void }) => (
  <div className="flex flex-wrap gap-1">{all.map((x) => <button key={x} onClick={() => onChange(toggle(value, x))} className={`rounded-md border px-2 py-1 text-[11.5px] ${value.includes(x) ? 'border-forge-500/70 bg-forge-500/15 text-forge-200' : 'border-white/10 text-ink-400'}`}>{x.replace(/_/g, ' ')}</button>)}</div>
)

function AgentEditor({ agent, skills, onClose, onSaved }: { agent: Agent; skills: SkillInfo[]; onClose: () => void; onSaved: () => void }) {
  const [a, setA] = useState(agent)
  const set = <K extends keyof Agent>(k: K, v: Agent[K]) => setA((x) => ({ ...x, [k]: v }))
  const call = async (fn: () => Promise<unknown>, msg: string) => {
    try { await fn(); toast({ title: msg }); onSaved() } catch (e) { toast({ title: 'Failed', body: (e as EngineError).message, tone: 'warn' }) }
  }
  return (
    <Drawer onClose={onClose}>
      <div className="flex items-center gap-3">
        <Bot className="text-forge-500" />
        <input value={a.name} onChange={(e) => set('name', e.target.value)} className="flex-1 bg-transparent text-[19px] font-semibold outline-none" />
        <button onClick={onClose} className="chip grid size-9 place-items-center"><X size={15} /></button>
      </div>
      <p className="mt-1 text-[12px] text-ink-400">{a.builtin ? 'Default agent' : 'Custom agent'} · {IMPLEMENTED_ROLES[a.role] ? `Active in the pipeline: ${IMPLEMENTED_ROLES[a.role]}` : 'Not yet called by the pipeline (configuration is stored)'}</p>
      <div className="mt-4 flex flex-wrap gap-2">
        <button onClick={() => call(() => api(`/agents/${a.id}`, { method: 'PUT', body: JSON.stringify(a) }), 'Agent saved')} className="btn-forge flex h-9 items-center gap-2 px-4 text-[13px]"><Save size={14} /> Save</button>
        {a.builtin && <button onClick={() => call(() => api(`/agents/${a.id}/reset`, { method: 'POST' }), 'Reset to defaults')} className="chip flex h-9 items-center gap-2 px-3 text-[13px]"><RotateCcw size={14} /> Reset</button>}
        {!a.builtin && <button onClick={() => call(async () => { await api(`/agents/${a.id}`, { method: 'DELETE' }); onClose() }, 'Agent deleted')} className="chip flex h-9 items-center gap-2 px-3 text-[13px] text-rose-300"><Trash2 size={14} /> Delete</button>}
        <label className="ml-auto flex items-center gap-2 text-[12.5px]"><input type="checkbox" checked={a.enabled} onChange={(e) => set('enabled', e.target.checked)} className="accent-[#f5a524]" /> Enabled</label>
      </div>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <L t="Role"><select value={a.role} onChange={(e) => set('role', e.target.value)} className="panel-inset h-9 w-full px-2 text-[12.5px] outline-none">{ROLES.map((r) => <option key={r}>{r}</option>)}</select></L>
        <L t="Retry limit"><input type="number" min={1} max={5} value={a.retry_limit} onChange={(e) => set('retry_limit', Number(e.target.value))} className="panel-inset h-9 w-full px-2 text-[12.5px] outline-none" /></L>
        <L t="Provider override"><select value={a.provider ?? ''} onChange={(e) => set('provider', e.target.value || null)} className="panel-inset h-9 w-full px-2 text-[12.5px] outline-none"><option value="">(use the job's provider)</option>{PROVIDERS.filter((p) => p !== 'rule-based').map((p) => <option key={p} value={p}>{PROVIDER_LABEL[p]}</option>)}</select></L>
        <L t="Model override"><input value={a.model ?? ''} onChange={(e) => set('model', e.target.value || null)} placeholder="(provider default)" className="panel-inset h-9 w-full px-2 text-[12.5px] outline-none" /></L>
      </div>
      <div className="mt-3 space-y-3">
        <L t="Description"><textarea value={a.description} onChange={(e) => set('description', e.target.value)} rows={2} className="panel-inset w-full resize-y p-2 text-[12.5px] outline-none" /></L>
        <L t="System instructions"><textarea value={a.instructions} onChange={(e) => set('instructions', e.target.value)} rows={8} className="panel-inset w-full resize-y p-2 font-mono text-[11.5px] outline-none" /></L>
        <L t="Tools"><Chips all={TOOLS} value={a.tools} onChange={(v) => set('tools', v)} /></L>
        <L t="Assigned skills (always included)"><Chips all={skills.map((s) => s.id)} value={a.skills} onChange={(v) => set('skills', v)} /></L>
        <L t="Knowledge access">
          <div className="flex gap-4 text-[12.5px]">{(['project', 'style', 'global'] as const).map((k) => (
            <label key={k} className="flex items-center gap-1.5"><input type="checkbox" checked={a.knowledge[k]} onChange={(e) => set('knowledge', { ...a.knowledge, [k]: e.target.checked })} className="accent-[#f5a524]" /> {k}</label>
          ))}</div>
        </L>
        <L t="Permissions"><Chips all={PERMS} value={a.permissions} onChange={(v) => set('permissions', v)} /></L>
        <L t="Activity history">
          {a.activity.length ? (
            <div className="space-y-1">{a.activity.map((x, i) => (
              <div key={i} className="flex items-center gap-2 text-[11.5px]">
                <span className={`size-1.5 rounded-full ${x.ok ? 'bg-emerald-400' : 'bg-rose-400'}`} />
                <span className="w-16 text-ink-300">{x.action}</span><span className="w-24 truncate text-ink-400">{x.provider}</span>
                <span className="w-14 text-ink-500">{x.seconds}s</span><span className="flex-1 truncate text-ink-500" title={x.error}>{x.error || new Date(x.ts * 1000).toLocaleString()}</span>
              </div>
            ))}</div>
          ) : <p className="text-[12px] text-ink-500">No activity yet.</p>}
        </L>
      </div>
    </Drawer>
  )
}

function SkillEditor({ skill, onClose, onSaved }: { skill: SkillInfo | null; onClose: () => void; onSaved: () => void }) {
  const isNew = !skill
  const [id, setId] = useState(skill?.id ?? '')
  const [doc, setDoc] = useState(skill?.doc ?? '# New skill\n\nTechniques, steps and examples…\n')
  const [manifest, setManifest] = useState<Record<string, unknown>>(skill?.manifest ?? { name: '', description: '', categories: [], styles: ['*'], stages: ['plan'], tags: [] })
  const m = (k: string) => (Array.isArray(manifest[k]) ? (manifest[k] as string[]).join(', ') : String(manifest[k] ?? ''))
  const setList = (k: string, v: string) => setManifest((x) => ({ ...x, [k]: v.split(',').map((y) => y.trim()).filter(Boolean) }))
  const call = async (fn: () => Promise<unknown>, msg: string, close = false) => {
    try { await fn(); toast({ title: msg }); onSaved(); if (close) onClose() } catch (e) { toast({ title: 'Failed', body: (e as EngineError).message, tone: 'warn' }) }
  }
  return (
    <Drawer onClose={onClose}>
      <div className="flex items-center gap-3">
        <BookOpen className="text-forge-500" />
        <div className="flex-1">
          {isNew ? <input value={id} onChange={(e) => setId(e.target.value.toLowerCase())} placeholder="skill-id" className="bg-transparent font-mono text-[17px] outline-none" />
            : <p className="text-[18px] font-semibold">{String(manifest.name || skill.id)}</p>}
          {!isNew && <p className="text-[12px] text-ink-400">{skill.builtin ? (skill.modified ? 'Built-in · locally modified' : 'Built-in') : 'Custom'} · v{skill.version}</p>}
        </div>
        <button onClick={onClose} className="chip grid size-9 place-items-center"><X size={15} /></button>
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        <button onClick={() => call(() => api(`/skills/${isNew ? id : skill.id}`, { method: 'PUT', body: JSON.stringify({ manifest, doc, note: 'edited in UI' }) }), 'Skill saved (new version)', isNew)} className="btn-forge flex h-9 items-center gap-2 px-4 text-[13px]"><Save size={14} /> Save</button>
        {!isNew && <a href={fileUrl(`/skills/${skill.id}/export`)} className="chip flex h-9 items-center gap-2 px-3 text-[13px]"><Download size={14} /> Export</a>}
        {!isNew && skill.builtin && skill.modified && <button onClick={() => call(() => api(`/skills/${skill.id}/reset`, { method: 'POST' }), 'Restored built-in version', true)} className="chip flex h-9 items-center gap-2 px-3 text-[13px]"><RotateCcw size={14} /> Restore built-in</button>}
        {!isNew && !skill.builtin && <button onClick={() => call(() => api(`/skills/${skill.id}`, { method: 'DELETE' }), 'Skill deleted', true)} className="chip flex h-9 items-center gap-2 px-3 text-[13px] text-rose-300"><Trash2 size={14} /> Delete</button>}
      </div>
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        {['name', 'description'].map((k) => <L key={k} t={k}><input value={m(k)} onChange={(e) => setManifest((x) => ({ ...x, [k]: e.target.value }))} className="panel-inset h-9 w-full px-2 text-[12.5px] outline-none" /></L>)}
        {['categories', 'styles', 'tags', 'stages', 'toolkit_ops', 'use_cases', 'common_mistakes', 'validation_criteria'].map((k) => (
          <L key={k} t={`${k.replace('_', ' ')} (comma separated)`}><input value={m(k)} onChange={(e) => setList(k, e.target.value)} className="panel-inset h-9 w-full px-2 text-[12.5px] outline-none" /></L>
        ))}
      </div>
      <L t="Instructions (Markdown)"><textarea value={doc} onChange={(e) => setDoc(e.target.value)} rows={16} className="panel-inset mt-1 w-full resize-y p-3 font-mono text-[12px] leading-relaxed outline-none" /></L>
      {!isNew && skill.history.length > 0 && (
        <L t="Version history">
          <div className="space-y-1">{[...skill.history].reverse().map((h) => (
            <div key={h.stamp} className="flex items-center gap-2 text-[12px]">
              <History size={12} className="text-ink-500" /><span className="w-14 text-ink-300">v{h.version}</span><span className="flex-1 text-ink-400">{h.note} · {h.stamp}</span>
              <button onClick={() => call(() => api(`/skills/${skill.id}/rollback`, { method: 'POST', body: JSON.stringify({ stamp: h.stamp }) }), `Rolled back to v${h.version}`, true)} className="chip h-7 px-2 text-[11px]">Restore</button>
            </div>
          ))}</div>
        </L>
      )}
    </Drawer>
  )
}

export function AgentsPage() {
  const { status } = useEngine()
  const { style } = useApp()
  const [agents, setAgents] = useState<Agent[]>([])
  const [skills, setSkills] = useState<SkillInfo[]>([])
  const [editAgent, setEditAgent] = useState<Agent | null>(null)
  const [editSkill, setEditSkill] = useState<SkillInfo | null | 'new'>(null)
  const [q, setQ] = useState('stylized treasure chest with gold trim')
  const [picked, setPicked] = useState<Map<string, string[]>>(new Map())
  const importRef = useRef<HTMLInputElement>(null)
  const load = useCallback(async () => {
    const [a, s] = await Promise.all([api<Agent[]>('/agents'), api<SkillInfo[]>('/skills')])
    setAgents(a); setSkills(s)
  }, [])
  useEffect(() => { if (status === 'online') load().catch(() => {}) }, [status, load])
  useEffect(() => {
    if (status !== 'online' || !q.trim()) { setPicked(new Map()); return }
    const t = setTimeout(() => api<{ id: string; reasons: string[] }[]>(`/skills/retrieve?prompt=${encodeURIComponent(q)}&style=${style}`).then((r) => setPicked(new Map(r.map((x) => [x.id, x.reasons])))).catch(() => {}), 250)
    return () => clearTimeout(t)
  }, [q, style, status, skills])
  const newAgent = async () => {
    const a = await api<Agent>('/agents', { method: 'POST', body: JSON.stringify({ name: 'New agent', role: 'custom', description: '', instructions: '' }) })
    await load(); setEditAgent(a)
  }
  const importSkill = async (f: File | undefined) => {
    if (!f) return
    const data = await new Promise<string>((res) => { const r = new FileReader(); r.onload = () => res(String(r.result)); r.readAsDataURL(f) })
    try { await api('/skills/import', { method: 'POST', body: JSON.stringify({ data_base64: data }) }); toast({ title: 'Skill imported' }); load() } catch (e) { toast({ title: 'Import failed', body: (e as EngineError).message, tone: 'warn' }) }
  }

  return (
    <div className="space-y-4 p-4 md:p-6">
      <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[26px] font-semibold tracking-[-0.02em]">Agents</h1>
          <p className="mt-1 text-[14px] text-ink-300">Specialized AI agents with their own instructions, providers, skills, permissions and retry limits.</p>
        </div>
        <button onClick={newAgent} className="chip flex h-10 items-center gap-2 px-4 text-[13.5px]"><Plus size={15} /> New agent</button>
      </motion.div>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {agents.map((a, i) => (
          <Panel key={a.id} delay={0.03 * i} className={`group cursor-pointer p-4 transition-transform duration-300 hover:-translate-y-1 ${a.enabled ? '' : 'opacity-60'}`}>
            <div onClick={() => setEditAgent(a)}>
              <div className="flex items-center gap-3">
                <div className="grid size-10 place-items-center rounded-xl border border-forge-500/30 bg-forge-500/10 text-forge-400 transition-transform group-hover:scale-110"><Bot size={19} /></div>
                <div className="min-w-0">
                  <p className="truncate font-medium">{a.name}</p>
                  <p className="text-[11.5px] text-ink-400">{IMPLEMENTED_ROLES[a.role] ? `Active · ${IMPLEMENTED_ROLES[a.role]}` : 'Configured (not yet called)'}</p>
                </div>
              </div>
              <p className="mt-3 line-clamp-3 text-[12.5px] leading-snug text-ink-300">{a.description}</p>
              <p className="mt-2 text-[11px] text-ink-500">{a.provider ? PROVIDER_LABEL[a.provider as Provider] ?? a.provider : 'job provider'} · {a.skills.length} skills · {a.activity.length} recent runs</p>
            </div>
          </Panel>
        ))}
      </div>

      <Panel delay={0.2} className="p-4">
        <PanelHeader icon={<BookOpen />} title="Skill Library" subtitle={`${skills.length} skills · agents receive only the relevant ones for each request`}
          right={<div className="flex gap-2">
            <button onClick={() => importRef.current?.click()} className="chip flex h-8 items-center gap-1.5 px-2.5 text-[12px]"><Upload size={13} /> Import</button>
            <input ref={importRef} type="file" accept=".zip" hidden onChange={(e) => { importSkill(e.target.files?.[0]); e.target.value = '' }} />
            <button onClick={() => setEditSkill('new')} className="chip flex h-8 items-center gap-1.5 px-2.5 text-[12px]"><Plus size={13} /> New skill</button>
          </div>} />
        <label className="panel-inset mt-3 flex h-10 items-center gap-2 px-3">
          <Search size={15} className="text-ink-400" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Try a prompt to preview skill retrieval…" className="w-full bg-transparent text-[13px] outline-none placeholder:text-ink-500" />
          <span className="shrink-0 text-[11px] text-ink-500">style: {style}</span>
        </label>
        <div className="mt-3 grid gap-2.5 sm:grid-cols-2 xl:grid-cols-3">
          {skills.map((s) => {
            const reasons = picked.get(s.id)
            return (
              <motion.div key={s.id} layout className={`chip cursor-pointer p-3 transition-all ${reasons ? '!border-forge-500/60 shadow-[0_0_18px_-8px_rgba(245,165,36,0.7)]' : ''} ${s.enabled ? '' : 'opacity-40'}`} onClick={() => setEditSkill(s)}>
                <div className="flex items-center gap-2">
                  <p className="flex-1 truncate text-[13px] font-medium">{s.name}</p>
                  {s.modified && <span className="rounded bg-forge-500/15 px-1 text-[10px] text-forge-300">modified</span>}
                  {!s.builtin && <span className="rounded bg-white/[0.06] px-1 text-[10px] text-ink-300">custom</span>}
                  <span className="text-[10.5px] text-ink-500">v{s.version}</span>
                  <input type="checkbox" checked={s.enabled} title="Enabled" onClick={(e) => e.stopPropagation()}
                    onChange={async (e) => { await api(`/skills/${s.id}/enabled`, { method: 'POST', body: JSON.stringify({ enabled: e.target.checked }) }); load() }} className="accent-[#f5a524]" />
                </div>
                <p className="mt-1 line-clamp-2 text-[11.5px] leading-snug text-ink-400">{s.description}</p>
                {reasons && <p className="mt-1.5 truncate font-mono text-[10.5px] text-forge-300">✓ {reasons.join(' · ')}</p>}
              </motion.div>
            )
          })}
        </div>
      </Panel>
      <AnimatePresence>
        {editAgent && <AgentEditor key={editAgent.id} agent={editAgent} skills={skills} onClose={() => setEditAgent(null)} onSaved={load} />}
        {editSkill && <SkillEditor key={editSkill === 'new' ? 'new' : editSkill.id} skill={editSkill === 'new' ? null : editSkill} onClose={() => setEditSkill(null)} onSaved={load} />}
      </AnimatePresence>
    </div>
  )
}
type Provider = (typeof PROVIDERS)[number]
