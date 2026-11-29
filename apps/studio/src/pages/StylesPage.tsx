import { AnimatePresence, motion } from 'motion/react'
import { ArrowLeftRight, Brush, Copy, Download, ImagePlus, Loader2, Palette, Sparkles, Trash2, Upload, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { Panel, PanelHeader, ease, toast } from '../components/ui'
import { api, EngineError, fileUrl, useEngine } from '../lib/engine'
import { useApp } from '../lib/store'

export interface StyleRef { file: string; url: string; category: string; tags?: string[]; source: string; license: string }
export interface StyleDef {
  id: string; name: string; builtin: boolean; base?: string; version: string; description: string; artistic_direction: string
  shape_language: string; silhouette: string; proportions: string; geometry: string; bevels: string; surface_complexity: string
  materials: string; textures: string; palette: string[]; lighting: string; rendering: string; positive: string[]; negative: string[]
  common_mistakes: string[]; skills?: string[]; categories: string[]; platforms: string[]; strength?: number
  triangle_budget: { recommended: number; roblox_max: number }; texture_resolution: Record<string, number>; references: StyleRef[]
  approved_examples?: string[]; rejected_examples?: string[]
}

export function useStyles() {
  const { status } = useEngine()
  const [styles, setStyles] = useState<StyleDef[]>([])
  const reload = useCallback(async () => { setStyles(await api<StyleDef[]>('/styles')) }, [])
  useEffect(() => { if (status === 'online') reload().catch(() => {}) }, [status, reload])
  return { styles, reload }
}

const toB64 = (f: File) => new Promise<string>((res, rej) => { const r = new FileReader(); r.onload = () => res(String(r.result)); r.onerror = rej; r.readAsDataURL(f) })

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <div><p className="mb-1 text-[11px] uppercase tracking-wide text-ink-500">{label}</p>{children}</div>
}

const TEXT_FIELDS: [keyof StyleDef, string][] = [
  ['artistic_direction', 'Artistic direction'], ['shape_language', 'Shape language'], ['silhouette', 'Silhouette'], ['proportions', 'Proportions'],
  ['geometry', 'Geometry'], ['bevels', 'Bevels & edges'], ['surface_complexity', 'Surface complexity'], ['materials', 'Materials'],
  ['textures', 'Textures'], ['lighting', 'Lighting'], ['rendering', 'Rendering'],
]
const LIST_FIELDS: [keyof StyleDef, string][] = [['positive', 'Do'], ['negative', 'Avoid'], ['common_mistakes', 'Common mistakes'], ['categories', 'Suitable categories']]

function StyleDetail({ style, onClose, onChanged, onUse }: { style: StyleDef; onClose: () => void; onChanged: (s: StyleDef | null) => void; onUse: () => void }) {
  const [draft, setDraft] = useState<StyleDef>(style)
  const [busy, setBusy] = useState<string | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const [refCat, setRefCat] = useState('general')
  useEffect(() => setDraft(style), [style])
  const editable = !style.builtin
  const dirty = JSON.stringify(draft) !== JSON.stringify(style)

  const call = async (label: string, fn: () => Promise<StyleDef | null | void>, msg: string) => {
    setBusy(label)
    try {
      const r = await fn()
      if (r !== undefined) onChanged(r)
      toast({ title: msg })
    } catch (e) {
      toast({ title: `${label} failed`, body: (e as EngineError).message, tone: 'warn' })
    } finally {
      setBusy(null)
    }
  }
  const save = () => call('Save', () => api<StyleDef>(`/styles/${style.id}`, {
    method: 'PATCH',
    body: JSON.stringify(Object.fromEntries([...TEXT_FIELDS, ...LIST_FIELDS, ['palette'], ['strength'], ['name'], ['description']].map(([k]) => [k, draft[k as keyof StyleDef]]))),
  }), `Saved ${draft.name}`)
  const duplicate = () => call('Duplicate', () => api<StyleDef>('/styles', { method: 'POST', body: JSON.stringify({ base: style.id, name: `${style.name} (custom)` }) }), 'Custom style created — you can edit it now')
  const analyze = () => call('Analyze', async () => (await api<{ style: StyleDef }>(`/styles/${style.id}/analyze`, { method: 'POST', body: JSON.stringify({ apply: true }) })).style, 'AI analysis applied to this style')
  const addRefs = async (files: FileList | null) => {
    for (const f of Array.from(files ?? [])) {
      await call('Upload', async () => api<StyleDef>(`/styles/${style.id}/references`, { method: 'POST', body: JSON.stringify({ data_base64: await toB64(f), category: refCat }) }), `Added ${f.name}`)
    }
  }

  const set = <K extends keyof StyleDef>(k: K, v: StyleDef[K]) => setDraft((d) => ({ ...d, [k]: v }))
  return (
    <motion.div className="fixed inset-0 z-[80] flex justify-end bg-black/50 backdrop-blur-sm" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onMouseDown={onClose}>
      <motion.aside onMouseDown={(e) => e.stopPropagation()} initial={{ x: 60, opacity: 0 }} animate={{ x: 0, opacity: 1 }} exit={{ x: 60, opacity: 0 }} transition={{ duration: 0.3, ease }}
        className="panel h-full w-full max-w-3xl overflow-y-auto rounded-none p-5">
        <div className="flex items-start gap-3">
          <Brush className="mt-1 text-forge-500" size={22} />
          <div className="min-w-0 flex-1">
            {editable ? <input value={draft.name} onChange={(e) => set('name', e.target.value)} className="w-full bg-transparent text-[20px] font-semibold outline-none" />
              : <h2 className="text-[20px] font-semibold">{style.name}</h2>}
            <p className="text-[12px] text-ink-400">{style.builtin ? 'Built-in style · read-only' : `Custom style based on ${style.base}`} · v{style.version} · budget {style.triangle_budget?.recommended?.toLocaleString()} tris</p>
          </div>
          <button onClick={onClose} className="chip grid size-9 place-items-center" aria-label="Close"><X size={16} /></button>
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          <button onClick={onUse} className="btn-forge flex h-9 items-center gap-2 px-4 text-[13px]"><Sparkles size={15} /> Use for generation</button>
          <button disabled={!!busy} onClick={duplicate} className="chip flex h-9 items-center gap-2 px-3 text-[13px]"><Copy size={14} /> Duplicate as custom</button>
          <a href={fileUrl(`/styles/${style.id}/export`)} className="chip flex h-9 items-center gap-2 px-3 text-[13px]"><Download size={14} /> Export package</a>
          {editable && <button disabled={!!busy} onClick={analyze} className="chip flex h-9 items-center gap-2 px-3 text-[13px]">{busy === 'Analyze' ? <Loader2 size={14} className="animate-spin" /> : <Sparkles size={14} />} Analyze references with AI</button>}
          {editable && <button disabled={!dirty || !!busy} onClick={save} className="chip flex h-9 items-center gap-2 px-3 text-[13px] !border-forge-500/50 text-forge-300 disabled:opacity-40">Save changes</button>}
          {editable && <button onClick={() => { if (window.confirm(`Delete style "${style.name}"?`)) call('Delete', async () => { await api(`/styles/${style.id}`, { method: 'DELETE' }); return null }, 'Style deleted') }}
            className="chip flex h-9 items-center gap-2 px-3 text-[13px] text-rose-300"><Trash2 size={14} /> Delete</button>}
        </div>

        <p className="mt-4 text-[13.5px] text-ink-200">{style.description}</p>
        <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {style.references.map((r, i) => (
            <motion.figure key={r.file} initial={{ opacity: 0, scale: 0.95 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: i * 0.03 }} className="group relative">
              <img src={fileUrl(r.url)} alt={r.category} className="aspect-square w-full rounded-lg border border-white/10 bg-gradient-to-b from-ink-700 to-ink-850 object-cover" />
              <figcaption className="absolute bottom-1.5 left-1.5 rounded bg-black/60 px-1.5 text-[10.5px] capitalize text-ink-200">{r.category}</figcaption>
              <span title={`${r.source} · ${r.license}`} className="absolute right-1.5 top-1.5 rounded bg-black/60 px-1 text-[9.5px] text-ink-300">{r.license}</span>
              {editable && (
                <button onClick={() => call('Remove', () => api<StyleDef>(`/styles/${style.id}/references/${r.file}`, { method: 'DELETE' }), 'Reference removed')}
                  className="absolute right-1.5 bottom-1.5 hidden rounded bg-rose-500/80 p-1 text-white group-hover:block" aria-label="Remove reference"><Trash2 size={11} /></button>
              )}
            </motion.figure>
          ))}
          {editable && (
            <div className="flex aspect-square flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-white/15 p-2 text-center">
              <input value={refCat} onChange={(e) => setRefCat(e.target.value)} placeholder="category" className="panel-inset h-7 w-full px-2 text-[11.5px] outline-none" />
              <button onClick={() => fileRef.current?.click()} className="chip flex h-8 items-center gap-1.5 px-2 text-[12px]">{busy === 'Upload' ? <Loader2 size={13} className="animate-spin" /> : <ImagePlus size={13} />} Add images</button>
              <input ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp" multiple hidden onChange={(e) => { addRefs(e.target.files); e.target.value = '' }} />
            </div>
          )}
        </div>

        <div className="mt-5 grid gap-4 sm:grid-cols-2">
          <Field label="Palette">
            <div className="flex flex-wrap items-center gap-1.5">
              {(draft.palette ?? []).map((c, i) => (
                <label key={i} className="relative size-8 cursor-pointer overflow-hidden rounded-md border border-white/15" style={{ background: c }} title={c}>
                  {editable && <input type="color" value={c} onChange={(e) => set('palette', draft.palette.map((x, j) => (j === i ? e.target.value : x)))} className="absolute inset-0 cursor-pointer opacity-0" />}
                </label>
              ))}
              {editable && draft.palette.length < 8 && <button onClick={() => set('palette', [...draft.palette, '#888888'])} className="chip size-8 text-[14px]">+</button>}
              {editable && draft.palette.length > 1 && <button onClick={() => set('palette', draft.palette.slice(0, -1))} className="chip size-8 text-[14px]">−</button>}
            </div>
          </Field>
          {editable && (
            <Field label={`Style strength · ${Math.round((draft.strength ?? 1) * 100)}%`}>
              <input type="range" min={0} max={1} step={0.05} value={draft.strength ?? 1} onChange={(e) => set('strength', Number(e.target.value))} className="w-full accent-[#f5a524]" />
            </Field>
          )}
          {TEXT_FIELDS.map(([k, label]) => (
            <Field key={k} label={label}>
              {editable ? <textarea value={String(draft[k] ?? '')} onChange={(e) => set(k, e.target.value as never)} rows={2} className="panel-inset w-full resize-y p-2 text-[12.5px] outline-none focus:border-forge-500/50" />
                : <p className="text-[12.5px] leading-snug text-ink-300">{String(style[k] ?? '—')}</p>}
            </Field>
          ))}
          {LIST_FIELDS.map(([k, label]) => (
            <Field key={k} label={label}>
              {editable ? <textarea value={((draft[k] as string[]) ?? []).join('\n')} onChange={(e) => set(k, e.target.value.split('\n').map((x) => x.trim()).filter(Boolean) as never)} rows={3}
                className="panel-inset w-full resize-y p-2 text-[12.5px] outline-none focus:border-forge-500/50" placeholder="one per line" />
                : <ul className="list-disc pl-4 text-[12.5px] text-ink-300">{((style[k] as string[]) ?? []).map((x) => <li key={x}>{x}</li>)}</ul>}
            </Field>
          ))}
          <Field label="Platforms"><p className="text-[12.5px] text-ink-300">{style.platforms?.join(', ')}</p></Field>
          <Field label="Texture resolution"><p className="text-[12.5px] text-ink-300">Standard {style.texture_resolution?.standard}px · High {style.texture_resolution?.high}px</p></Field>
        </div>
      </motion.aside>
    </motion.div>
  )
}

function ArtDirection() {
  const { project } = useApp()
  const [guidelines, setGuidelines] = useState('')
  const [palette, setPalette] = useState<string[]>([])
  const [budget, setBudget] = useState('')
  useEffect(() => {
    api<{ name: string; art_direction: { guidelines?: string; palette?: string[]; triangle_budget?: number } }[]>('/projects').then((ps) => {
      const ad = ps.find((p) => p.name === project)?.art_direction ?? {}
      setGuidelines(ad.guidelines ?? ''); setPalette(ad.palette ?? []); setBudget(ad.triangle_budget ? String(ad.triangle_budget) : '')
    }).catch(() => {})
  }, [project])
  const save = async () => {
    try {
      await api(`/projects/${encodeURIComponent(project)}`, { method: 'PUT', body: JSON.stringify({ art_direction: { guidelines, palette, ...(budget ? { triangle_budget: Number(budget) } : {}) } }) })
      toast({ title: `Art direction saved for ${project}`, body: 'Every new asset in this project receives it.' })
    } catch (e) {
      toast({ title: 'Could not save', body: (e as EngineError).message, tone: 'warn' })
    }
  }
  return (
    <Panel delay={0.1} className="p-4">
      <PanelHeader icon={<Palette />} title={`Project art direction · ${project}`} subtitle="Shared visual identity applied to every asset generated in this project" />
      <div className="mt-3 grid gap-3 md:grid-cols-[1fr_260px]">
        <textarea value={guidelines} onChange={(e) => setGuidelines(e.target.value)} rows={4} placeholder="e.g. Chunky silhouettes, plastic-like materials, 2 cm bevels, equipment tiers wood → iron → gold → diamond…"
          className="panel-inset w-full resize-y p-3 text-[13px] outline-none focus:border-forge-500/50" />
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-1.5">
            {palette.map((c, i) => (
              <label key={i} className="relative size-8 cursor-pointer overflow-hidden rounded-md border border-white/15" style={{ background: c }}>
                <input type="color" value={c} onChange={(e) => setPalette(palette.map((x, j) => (j === i ? e.target.value : x)))} className="absolute inset-0 opacity-0" />
              </label>
            ))}
            {palette.length < 6 && <button onClick={() => setPalette([...palette, '#d4a72c'])} className="chip size-8">+</button>}
            {palette.length > 0 && <button onClick={() => setPalette(palette.slice(0, -1))} className="chip size-8">−</button>}
          </div>
          <input value={budget} onChange={(e) => setBudget(e.target.value.replace(/\D/g, ''))} placeholder="Triangle budget (optional)" className="panel-inset h-9 w-full px-3 text-[12.5px] outline-none" />
          <button onClick={save} className="btn-forge h-9 w-full text-[13px]">Save art direction</button>
        </div>
      </div>
    </Panel>
  )
}

export function StylesPage() {
  const { styles, reload } = useStyles()
  const app = useApp()
  const [open, setOpen] = useState<StyleDef | null>(null)
  const [compare, setCompare] = useState<string[]>([])
  const importRef = useRef<HTMLInputElement>(null)
  const builtin = styles.filter((s) => s.builtin)
  const custom = styles.filter((s) => !s.builtin)

  const doImport = async (f: File | undefined) => {
    if (!f) return
    try {
      const s = await api<StyleDef>('/styles/import', { method: 'POST', body: JSON.stringify({ data_base64: await toB64(f) }) })
      await reload()
      setOpen(s)
      toast({ title: `Imported ${s.name}` })
    } catch (e) {
      toast({ title: 'Import failed', body: (e as EngineError).message, tone: 'warn' })
    }
  }
  const pair = compare.map((id) => styles.find((s) => s.id === id)).filter(Boolean) as StyleDef[]

  const card = (s: StyleDef, i: number) => {
    const active = app.style === s.id
    const cmp = compare.includes(s.id)
    return (
      <Panel key={s.id} delay={0.03 * i} className={`group cursor-pointer overflow-hidden transition-all duration-300 hover:-translate-y-1 ${active ? '!border-forge-500/60' : ''}`}>
        <div onClick={() => setOpen(s)}>
          <div className="grid h-40 grid-cols-3 grid-rows-2 gap-px overflow-hidden bg-ink-850">
            {s.references.slice(0, 5).map((r, j) => (
              <img key={r.file} src={fileUrl(r.url)} alt="" className={`h-full w-full bg-gradient-to-b from-ink-700 to-ink-850 object-cover transition-transform duration-500 group-hover:scale-105 ${j === 0 ? 'row-span-2' : ''}`} />
            ))}
            {!s.references.length && <div className="col-span-3 row-span-2 grid place-items-center text-[12px] text-ink-500">No references yet</div>}
          </div>
          <div className="p-3.5">
            <div className="flex items-center gap-2">
              <p className="flex-1 truncate font-semibold">{s.name}</p>
              {active && <span className="rounded-full bg-forge-500/15 px-2 py-0.5 text-[11px] text-forge-300">Active</span>}
              {!s.builtin && <span className="rounded-full bg-white/[0.06] px-2 py-0.5 text-[11px] text-ink-300">Custom</span>}
            </div>
            <p className="mt-1 line-clamp-2 text-[12.5px] text-ink-300">{s.description}</p>
            <div className="mt-2 flex items-center gap-1">
              {(s.palette ?? []).slice(0, 6).map((c) => <span key={c} className="size-3.5 rounded-sm border border-white/10" style={{ background: c }} />)}
              <span className="ml-auto text-[11px] text-ink-500">{s.references.length} refs</span>
            </div>
          </div>
        </div>
        <button onClick={() => setCompare((c) => (cmp ? c.filter((x) => x !== s.id) : [...c, s.id].slice(-2)))}
          className={`absolute right-2 top-2 flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[10.5px] backdrop-blur ${cmp ? 'bg-forge-500 text-ink-950' : 'bg-black/50 text-ink-200 opacity-0 group-hover:opacity-100'}`}>
          <ArrowLeftRight size={11} /> Compare
        </button>
      </Panel>
    )
  }

  return (
    <div className="space-y-4 p-4 md:p-6">
      <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[26px] font-semibold tracking-[-0.02em]">Style Library</h1>
          <p className="mt-1 text-[14px] text-ink-300">Styles drive planning, geometry, materials, textures and review — not just prompt words.</p>
        </div>
        <div className="flex gap-2">
          <button onClick={() => importRef.current?.click()} className="chip flex h-10 items-center gap-2 px-4 text-[13.5px]"><Upload size={15} /> Import package</button>
          <input ref={importRef} type="file" accept=".zip" hidden onChange={(e) => { doImport(e.target.files?.[0]); e.target.value = '' }} />
        </div>
      </motion.div>

      <AnimatePresence>
        {pair.length === 2 && (
          <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }}>
            <Panel className="p-4">
              <PanelHeader icon={<ArrowLeftRight />} title={`${pair[0].name} vs ${pair[1].name}`} subtitle="Same reference categories, side by side" right={<button onClick={() => setCompare([])} className="chip grid size-8 place-items-center"><X size={14} /></button>} />
              <div className="mt-3 grid gap-3 md:grid-cols-2">
                {pair.map((s) => (
                  <div key={s.id}>
                    <div className="grid grid-cols-5 gap-1">{s.references.slice(0, 5).map((r) => <img key={r.file} src={fileUrl(r.url)} alt="" className="aspect-square w-full rounded-md bg-ink-800 object-cover" />)}</div>
                    <dl className="mt-2 space-y-1 text-[12px]">
                      {(['shape_language', 'bevels', 'materials', 'textures'] as const).map((k) => <div key={k}><dt className="inline text-ink-500 capitalize">{k.replace('_', ' ')}: </dt><dd className="inline text-ink-300">{s[k]}</dd></div>)}
                      <div><dt className="inline text-ink-500">Budget: </dt><dd className="inline text-ink-300">{s.triangle_budget?.recommended?.toLocaleString()} tris</dd></div>
                    </dl>
                  </div>
                ))}
              </div>
            </Panel>
          </motion.div>
        )}
      </AnimatePresence>

      <ArtDirection />
      <p className="pt-2 text-[12px] uppercase tracking-wide text-ink-500">Built-in styles · {builtin.length}</p>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{builtin.map(card)}</div>
      <p className="pt-2 text-[12px] uppercase tracking-wide text-ink-500">Custom styles · {custom.length}</p>
      {custom.length ? <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{custom.map(card)}</div>
        : <p className="text-[13px] text-ink-400">Open any style and choose “Duplicate as custom” to create your own, then add reference images.</p>}

      <AnimatePresence>
        {open && (
          <StyleDetail style={open} onClose={() => setOpen(null)} onUse={() => { app.setStyle(open.id); toast({ title: `${open.name} selected` }) }}
            onChanged={async (s) => { await reload(); setOpen(s) }} />
        )}
      </AnimatePresence>
    </div>
  )
}
