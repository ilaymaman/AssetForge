import { AnimatePresence, motion } from 'motion/react'
import { BookMarked, Check, History, Lightbulb, Plus, RefreshCw, Search, Trash2, Wand2, X } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Dropdown, Panel, PanelHeader, ease, toast } from '../components/ui'
import { api, EngineError, useEngine } from '../lib/engine'
import { useApp } from '../lib/store'

interface Entry {
  id: string; scope: string; type: string; title: string; body: string; tags: string[]; categories: string[]; styles: string[]
  status: 'active' | 'proposed' | 'archived'; source: string; version: number; meta: Record<string, unknown>; updated_at: number
  score?: number; reasons?: string[]
}
const TYPES = ['art_direction', 'technical_spec', 'technique', 'approved_asset', 'rejected_feedback', 'material_guideline', 'palette', 'naming',
  'export_settings', 'generation_preference', 'troubleshooting', 'workflow', 'tutorial', 'script', 'reference', 'report']
const pretty = (t: string) => t.replace(/_/g, ' ')

function Editor({ entry, scope, onClose, onSaved }: { entry: Entry | null; scope: string; onClose: () => void; onSaved: () => void }) {
  const [e, setE] = useState<Partial<Entry>>(entry ?? { scope, type: 'technique', title: '', body: '', tags: [], categories: [], styles: [] })
  const [history, setHistory] = useState<{ version: number; note: string; ts: number; title: string }[]>([])
  useEffect(() => { if (entry) api<typeof history>(`/knowledge/${entry.id}/history`).then(setHistory).catch(() => {}) }, [entry])
  const save = async () => {
    try {
      if (entry) await api(`/knowledge/${entry.id}`, { method: 'PUT', body: JSON.stringify(e) })
      else await api('/knowledge', { method: 'POST', body: JSON.stringify(e) })
      toast({ title: entry ? `Saved (v${entry.version + 1})` : 'Knowledge added' }); onSaved(); onClose()
    } catch (err) { toast({ title: 'Could not save', body: (err as EngineError).message, tone: 'warn' }) }
  }
  const list = (k: 'tags' | 'categories' | 'styles') => (
    <input value={(e[k] ?? []).join(', ')} onChange={(x) => setE({ ...e, [k]: x.target.value.split(',').map((y) => y.trim()).filter(Boolean) })} placeholder={k} className="panel-inset h-9 w-full px-2 text-[12.5px] outline-none" />
  )
  return (
    <motion.div className="fixed inset-0 z-[80] flex justify-end bg-black/50 backdrop-blur-sm" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onMouseDown={onClose}>
      <motion.aside onMouseDown={(x) => x.stopPropagation()} initial={{ x: 60, opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={{ x: 60, opacity: 0 }} transition={{ duration: 0.28, ease }}
        className="panel h-full w-full max-w-xl overflow-y-auto rounded-none p-5">
        <div className="flex items-center gap-3">
          <BookMarked className="text-forge-500" />
          <input value={e.title ?? ''} onChange={(x) => setE({ ...e, title: x.target.value })} placeholder="Title" className="flex-1 bg-transparent text-[18px] font-semibold outline-none" />
          <button onClick={onClose} className="chip grid size-9 place-items-center"><X size={15} /></button>
        </div>
        {entry && <p className="mt-1 text-[12px] text-ink-400">{entry.scope === 'global' ? 'Global' : `Project ${entry.scope}`} · v{entry.version} · source {entry.source} · {entry.status}</p>}
        <div className="mt-4 grid gap-2 sm:grid-cols-2">
          <select value={e.type} onChange={(x) => setE({ ...e, type: x.target.value })} className="panel-inset h-9 px-2 text-[12.5px] outline-none">{TYPES.map((t) => <option key={t} value={t}>{pretty(t)}</option>)}</select>
          <select value={e.scope} onChange={(x) => setE({ ...e, scope: x.target.value })} className="panel-inset h-9 px-2 text-[12.5px] outline-none">
            <option value={scope === 'global' ? 'global' : scope}>{scope === 'global' ? 'Global' : `Project: ${scope}`}</option>
            <option value="global">Global (all projects)</option>
          </select>
          {list('tags')}{list('categories')}{list('styles')}
        </div>
        <textarea value={e.body ?? ''} onChange={(x) => setE({ ...e, body: x.target.value })} rows={14} placeholder="Markdown: guidelines, technique, notes…" className="panel-inset mt-3 w-full resize-y p-3 font-mono text-[12.5px] leading-relaxed outline-none" />
        <button onClick={save} className="btn-forge mt-3 h-10 w-full text-[13.5px]">Save</button>
        {history.length > 0 && (
          <div className="mt-5">
            <p className="mb-1 text-[11px] uppercase tracking-wide text-ink-500">Version history</p>
            {history.map((h) => (
              <div key={h.version} className="flex items-center gap-2 py-1 text-[12px]">
                <History size={12} className="text-ink-500" /><span className="w-10">v{h.version}</span><span className="flex-1 truncate text-ink-400">{h.note} · {new Date(h.ts * 1000).toLocaleString()}</span>
                <button onClick={async () => { await api(`/knowledge/${entry!.id}/rollback`, { method: 'POST', body: JSON.stringify({ version: h.version }) }); toast({ title: `Restored v${h.version}` }); onSaved(); onClose() }} className="chip h-7 px-2 text-[11px]">Restore</button>
              </div>
            ))}
          </div>
        )}
      </motion.aside>
    </motion.div>
  )
}

export function KnowledgePage() {
  const { status } = useEngine()
  const { project, style } = useApp()
  const [scope, setScope] = useState<'project' | 'global'>('project')
  const [type, setType] = useState('All types')
  const [q, setQ] = useState('')
  const [entries, setEntries] = useState<Entry[]>([])
  const [proposals, setProposals] = useState<Entry[]>([])
  const [skills, setSkills] = useState<{ id: string; name: string }[]>([])
  const [edit, setEdit] = useState<Entry | null | 'new'>(null)
  const [preview, setPreview] = useState('a treasure chest')
  const [previewHits, setPreviewHits] = useState<Entry[]>([])
  const [vault, setVault] = useState('')
  const [lastSync, setLastSync] = useState<number | null>(null)
  const [syncing, setSyncing] = useState(false)
  const scopeName = scope === 'global' ? 'global' : project

  const load = useCallback(async () => {
    const qs = new URLSearchParams({ scope: scopeName, status: 'active', ...(type !== 'All types' ? { type } : {}), ...(q ? { q } : {}) })
    const [e, p, s, st] = await Promise.all([
      api<Entry[]>(`/knowledge?${qs}`), api<Entry[]>(`/knowledge?status=proposed`), api<{ id: string; name: string }[]>('/skills'),
      api<{ obsidian_vault: string | null; obsidian_last_sync: number | null }>('/settings'),
    ])
    setEntries(e); setProposals(p); setSkills(s); setVault(st.obsidian_vault ?? ''); setLastSync(st.obsidian_last_sync)
  }, [scopeName, type, q])
  useEffect(() => { if (status === 'online') load().catch(() => {}) }, [status, load])
  useEffect(() => {
    if (status !== 'online') return
    const t = setTimeout(() => api<Entry[]>(`/knowledge-retrieve?${new URLSearchParams({ project, prompt: preview, style })}`).then(setPreviewHits).catch(() => {}), 250)
    return () => clearTimeout(t)
  }, [preview, project, style, status, entries])

  const act = async (fn: () => Promise<unknown>, msg: string) => {
    try { await fn(); toast({ title: msg }); load() } catch (e) { toast({ title: 'Failed', body: (e as EngineError).message, tone: 'warn' }) }
  }
  const saveVault = () => act(() => api('/settings', { method: 'PUT', body: JSON.stringify({ obsidian_vault: vault }) }), vault ? 'Vault folder saved' : 'Obsidian disconnected')
  const sync = async () => {
    setSyncing(true)
    try { const r = await api<{ written: number; imported: number; folder: string }>('/knowledge/obsidian/sync', { method: 'POST' }); toast({ title: `Synced with Obsidian`, body: `${r.written} notes written, ${r.imported} imported from Inbox · ${r.folder}` }); load() }
    catch (e) { toast({ title: 'Sync failed', body: (e as EngineError).message, tone: 'warn' }) } finally { setSyncing(false) }
  }

  return (
    <div className="space-y-4 p-4 md:p-6">
      <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[26px] font-semibold tracking-[-0.02em]">Knowledge</h1>
          <p className="mt-1 text-[14px] text-ink-300">Persistent project and global knowledge. Agents receive only the relevant entries — never the whole library.</p>
        </div>
        <button onClick={() => setEdit('new')} className="btn-forge flex h-10 items-center gap-2 px-4 text-[13.5px]"><Plus size={15} /> Add knowledge</button>
      </motion.div>

      <AnimatePresence>
        {proposals.length > 0 && (
          <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }}>
            <Panel className="p-4">
              <PanelHeader icon={<Lightbulb />} title={`${proposals.length} proposal${proposals.length > 1 ? 's' : ''} from the Knowledge Manager`} subtitle="Nothing is used until you accept it. Promoting to a global skill is a separate, explicit step." />
              <div className="mt-3 space-y-2">
                {proposals.map((p) => (
                  <div key={p.id} className="rounded-lg border border-forge-500/30 bg-forge-500/[0.06] p-3">
                    <p className="text-[13px] font-medium">{p.title}</p>
                    <p className="mt-1 whitespace-pre-line text-[12px] text-ink-300">{p.body}</p>
                    <p className="mt-1 text-[11px] text-ink-500">{p.scope} · {p.source}{p.meta?.promote_to_global ? ' · suggests promoting to a global skill' : ''}</p>
                    <div className="mt-2 flex flex-wrap gap-2">
                      <button onClick={() => act(() => api(`/knowledge/${p.id}/accept`, { method: 'POST', body: '{}' }), 'Guideline accepted — future generations in this project will use it')} className="btn-forge flex h-8 items-center gap-1.5 px-3 text-[12px]"><Check size={13} /> Accept</button>
                      <button onClick={() => setEdit(p)} className="chip h-8 px-3 text-[12px]">Edit first</button>
                      <button onClick={() => act(() => api(`/knowledge/${p.id}/reject`, { method: 'POST' }), 'Proposal archived')} className="chip h-8 px-3 text-[12px] text-rose-300">Reject</button>
                    </div>
                  </div>
                ))}
              </div>
            </Panel>
          </motion.div>
        )}
      </AnimatePresence>

      <div className="grid gap-4 xl:grid-cols-[1fr_360px]">
        <Panel className="p-4">
          <div className="flex flex-wrap items-center gap-2">
            <div className="panel-inset flex p-1">
              {(['project', 'global'] as const).map((s) => (
                <button key={s} onClick={() => setScope(s)} className={`h-8 rounded-md px-3 text-[12.5px] ${scope === s ? 'bg-forge-500/20 text-forge-200' : 'text-ink-400'}`}>{s === 'project' ? `Project · ${project}` : 'Global'}</button>
              ))}
            </div>
            <Dropdown value={type} options={['All types', ...TYPES]} onChange={setType} renderOption={(v) => pretty(v)} className="w-[200px]" />
            <label className="panel-inset flex h-10 min-w-[180px] flex-1 items-center gap-2 px-3">
              <Search size={15} className="text-ink-400" /><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search…" className="w-full bg-transparent text-[13px] outline-none" />
            </label>
          </div>
          <div className="mt-3 space-y-2">
            {entries.map((e, i) => (
              <motion.div key={e.id} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(i, 10) * 0.02 }}
                onClick={() => setEdit(e)} className="chip group cursor-pointer p-3">
                <div className="flex items-center gap-2">
                  <span className="rounded bg-white/[0.06] px-1.5 py-0.5 text-[10.5px] capitalize text-ink-300">{pretty(e.type)}</span>
                  <p className="flex-1 truncate text-[13px] font-medium">{e.title}</p>
                  <span className="text-[10.5px] text-ink-500">v{e.version} · {e.source}</span>
                  {Boolean(e.meta?.promoted_to) && <span className="rounded bg-emerald-500/15 px-1.5 text-[10px] text-emerald-300">→ {String(e.meta.promoted_to)}</span>}
                  <button onClick={(x) => { x.stopPropagation(); if (window.confirm('Delete this entry?')) act(() => api(`/knowledge/${e.id}`, { method: 'DELETE' }), 'Deleted') }}
                    className="hidden text-ink-500 hover:text-rose-300 group-hover:block" aria-label="Delete"><Trash2 size={13} /></button>
                </div>
                <p className="mt-1 line-clamp-2 text-[12px] text-ink-400">{e.body}</p>
                {e.type === 'generation_preference' && !e.meta?.promoted_to && (
                  <div className="mt-2 flex items-center gap-2" onClick={(x) => x.stopPropagation()}>
                    <select id={`sk-${e.id}`} className="panel-inset h-7 px-2 text-[11.5px] outline-none" defaultValue={String(e.meta?.target_skill ?? '')}>
                      <option value="">Promote to skill…</option>{skills.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                    </select>
                    <button onClick={() => { const sid = (document.getElementById(`sk-${e.id}`) as HTMLSelectElement).value; if (sid) act(() => api(`/knowledge/${e.id}/promote`, { method: 'POST', body: JSON.stringify({ skill_id: sid }) }), `Promoted into ${sid} (new skill version)`) }}
                      className="chip flex h-7 items-center gap-1 px-2 text-[11px]"><Wand2 size={11} /> Promote</button>
                  </div>
                )}
              </motion.div>
            ))}
            {!entries.length && <p className="py-8 text-center text-[13px] text-ink-500">No knowledge here yet. Approve/reject assets, accept proposals, or add entries.</p>}
          </div>
        </Panel>

        <div className="space-y-4">
          <Panel delay={0.05} className="p-4">
            <PanelHeader icon={<Search />} title="What would agents see?" subtitle={`Retrieval preview · project ${project} · style ${style}`} />
            <input value={preview} onChange={(e) => setPreview(e.target.value)} className="panel-inset mt-3 h-9 w-full px-3 text-[12.5px] outline-none" />
            <div className="mt-2 space-y-1.5">
              {previewHits.map((h) => (
                <div key={h.id} className="rounded-md border border-white/[0.06] p-2 text-[11.5px]">
                  <p className="truncate font-medium text-ink-200">{h.title}</p>
                  <p className="truncate font-mono text-[10.5px] text-forge-300">{h.scope === 'global' ? 'global' : 'project'} · {h.reasons?.join(' · ')}</p>
                </div>
              ))}
              {!previewHits.length && <p className="text-[11.5px] text-ink-500">Nothing relevant — agents get no extra knowledge for this prompt.</p>}
            </div>
          </Panel>
          <Panel delay={0.1} className="p-4">
            <PanelHeader icon={<BookMarked />} title="Obsidian (optional)" subtitle="Two-way sync with an AssetForge folder in your vault. Not required." />
            <input value={vault} onChange={(e) => setVault(e.target.value)} placeholder="C:\Users\you\Documents\MyVault" className="panel-inset mt-3 h-9 w-full px-3 font-mono text-[12px] outline-none" />
            <div className="mt-2 flex gap-2">
              <button onClick={saveVault} className="chip h-9 flex-1 text-[12.5px]">Save folder</button>
              <button onClick={sync} disabled={syncing || !vault} className="btn-forge flex h-9 flex-1 items-center justify-center gap-1.5 text-[12.5px]"><RefreshCw size={13} className={syncing ? 'animate-spin' : ''} /> Sync now</button>
            </div>
            <p className="mt-2 text-[11px] text-ink-500">Writes notes + asset reports to <code>AssetForge/</code>; imports new notes from <code>AssetForge/Inbox</code>. {lastSync ? `Last sync ${new Date(lastSync * 1000).toLocaleString()}` : 'Never synced'}</p>
          </Panel>
        </div>
      </div>
      <AnimatePresence>{edit && <Editor key={edit === 'new' ? 'new' : edit.id} entry={edit === 'new' ? null : edit} scope={scopeName} onClose={() => setEdit(null)} onSaved={load} />}</AnimatePresence>
    </div>
  )
}
