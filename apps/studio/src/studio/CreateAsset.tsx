import { AnimatePresence, motion } from 'motion/react'
import { Sparkles, ImagePlus, X, Loader2, Square } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Panel, PanelHeader, toast } from '../components/ui'
import { api, EngineError, isBusy, useEngine } from '../lib/engine'
import { useApp } from '../lib/store'

const QUALITY = [
  { id: 'Fast', label: 'Fast', hint: 'No texture bake, single thumbnail — quickest previews' },
  { id: 'Standard', label: 'Standard', hint: '1024px baked PBR textures + 6 studio renders' },
  { id: 'High Quality', label: 'High', hint: '2048px textures, more samples, 1024px renders' },
] as const

const SIZES: Record<string, [number, number, number]> = { '1×1×1': [1, 1, 1], '2×2×2': [2, 2, 2], '4×4×4': [4, 4, 4], 'R15 Tool': [0.5, 0.5, 1.2] }

/** Asset Settings tiles → job constraints (Auto = unconstrained). */
export function settingsToConstraints(s: { triangles: string; materials: string; size: string }) {
  const out: { triangles?: number; materials?: number; size?: [number, number, number] } = {}
  if (s.triangles !== 'Auto') out.triangles = Number(s.triangles.replace(/,/g, ''))
  if (s.materials !== 'Auto') out.materials = Number(s.materials)
  if (SIZES[s.size]) out.size = SIZES[s.size]
  return out
}

export function useGenerate() {
  const app = useApp()
  const engine = useEngine()
  const [sending, setSending] = useState(false)
  const running = isBusy(engine.activeJob)
  const generate = async () => {
    if (running || sending) return
    if (!app.prompt.trim()) {
      toast({ title: 'Describe your asset first', body: 'Type what you want, e.g. “a stylized treasure chest with gold trim”.', tone: 'warn' })
      return
    }
    setSending(true)
    try {
      const references: string[] = []
      for (const r of app.references.slice(0, 6)) {
        const blob = await (await fetch(r.url)).blob()
        const data = await new Promise<string>((res) => { const fr = new FileReader(); fr.onload = () => res(String(fr.result)); fr.readAsDataURL(blob) })
        references.push((await api<{ id: string }>('/uploads', { method: 'POST', body: JSON.stringify({ name: r.name, data_base64: data }) })).id)
      }
      await engine.submit({ references, prompt: app.prompt.trim(), style: app.style, export_target: app.exportTarget, project: app.project, provider: app.provider, quality: app.settings.quality, ...settingsToConstraints(app.settings) })
    } catch (e) {
      const err = e as EngineError
      toast({ title: err.status === 422 ? 'Can’t plan that asset yet' : 'Generation failed to start', body: err.message, tone: 'warn' })
    } finally {
      setSending(false)
    }
  }
  const cancel = () => engine.activeJob && engine.cancel(engine.activeJob.id)
  return { generate, cancel, busy: sending, running }
}

export function CreateAsset() {
  const app = useApp()
  const { generate, cancel, busy, running } = useGenerate()
  const fileRef = useRef<HTMLInputElement>(null)
  const [drag, setDrag] = useState(false)
  const [focused, setFocused] = useState(false)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') generate() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  return (
    <Panel delay={0.05} className="p-4">
      <PanelHeader icon={<Sparkles />} title="Create Asset" subtitle="Generate game-ready 3D assets with AI for Roblox and other game platforms." />

      <div
        onDragOver={(e) => { e.preventDefault(); setDrag(true) }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); app.addReferences([...e.dataTransfer.files]) }}
        className={`panel-inset relative mt-3.5 transition-all duration-300 ${focused ? '!border-forge-500/50 shadow-[0_0_0_3px_rgba(245,165,36,0.12)]' : ''} ${drag ? '!border-forge-400 !bg-forge-500/10' : ''}`}
      >
        <textarea
          value={app.prompt}
          onChange={(e) => app.setPrompt(e.target.value)}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          placeholder="Describe the asset you want to create…"
          rows={4}
          maxLength={2000}
          className="block h-[92px] w-full resize-none bg-transparent px-4 py-3 text-[14px] leading-relaxed text-ink-100 outline-none placeholder:text-ink-400"
        />
        <div className="flex items-center justify-between px-3 pb-1.5 text-[11px] text-ink-500">
          <span>{drag ? 'Drop images to attach' : 'Drag images here'}</span>
          <span>{app.prompt.length}/2000</span>
        </div>
      </div>

      <AnimatePresence initial={false}>
        {app.references.length > 0 && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
            <div className="flex gap-2 overflow-x-auto pt-3">
              <AnimatePresence>
                {app.references.map((r) => (
                  <motion.div key={r.id} layout initial={{ scale: 0.6, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={{ scale: 0.6, opacity: 0 }} className="group relative size-14 shrink-0">
                    <img src={r.url} alt={r.name} className="size-full rounded-lg border border-white/10 object-cover" />
                    <button onClick={() => app.removeReference(r.id)} aria-label={`Remove ${r.name}`} className="absolute -right-1.5 -top-1.5 grid size-5 place-items-center rounded-full bg-ink-950 text-ink-200 opacity-0 ring-1 ring-white/20 transition-opacity group-hover:opacity-100">
                      <X size={11} />
                    </button>
                  </motion.div>
                ))}
              </AnimatePresence>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      <input ref={fileRef} type="file" accept="image/*" multiple hidden onChange={(e) => { app.addReferences([...(e.target.files ?? [])]); e.target.value = '' }} />
      <motion.button whileTap={{ scale: 0.98 }} onClick={() => fileRef.current?.click()} className="chip focus-ring mt-3 flex h-10 w-full items-center justify-center gap-2.5 text-[14px] text-ink-100">
        <ImagePlus size={18} className="text-ink-200" /> Upload Reference
      </motion.button>
      <div role="radiogroup" aria-label="Quality mode" className="panel-inset mt-3 grid grid-cols-3 gap-1 p-1">
        {QUALITY.map((q) => {
          const active = app.settings.quality === q.id
          return (
            <button key={q.id} role="radio" aria-checked={active} title={q.hint} onClick={() => app.setSettings({ quality: q.id })}
              className={`focus-ring relative h-8 rounded-md text-[12.5px] font-medium transition-colors ${active ? 'text-ink-100' : 'text-ink-400 hover:text-ink-200'}`}>
              {active && <motion.span layoutId="quality-pill" transition={{ type: 'spring', stiffness: 420, damping: 34 }} className="absolute inset-0 rounded-md border border-forge-500/40 bg-gradient-to-b from-forge-500/20 to-forge-500/5" />}
              <span className="relative">{q.label}</span>
            </button>
          )
        })}
      </div>
      {running ? (
        <button onClick={cancel} title="Cancel the running job" className="chip focus-ring mt-3 flex h-11 w-full items-center justify-center gap-2.5 !border-forge-500/50 text-[15px] text-forge-300">
          <Loader2 size={18} className="animate-spin" /> Generating… <span className="ml-1 flex items-center gap-1 text-[12.5px] text-ink-300"><Square size={11} fill="currentColor" /> Cancel</span>
        </button>
      ) : (
        <button onClick={generate} disabled={busy} title="Generate (Ctrl+Enter)" className="btn-forge focus-ring mt-3 flex h-11 w-full items-center justify-center gap-2.5 text-[15px]">
          {busy ? <Loader2 size={18} className="animate-spin" /> : <Sparkles size={18} />}
          {busy ? 'Planning…' : 'Generate'}
        </button>
      )}
    </Panel>
  )
}
