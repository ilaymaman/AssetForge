import { AnimatePresence, motion } from 'motion/react'
import { Check, Copy, Download, Gamepad2, Layers3, MoreHorizontal, Tag, Trash2, Wand2, X } from 'lucide-react'
import { RobloxUploadBody } from '../components/Roblox'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Tooltip, ease, toast } from '../components/ui'
import { api, EngineError, fileUrl, isBusy, useEngine, type Asset } from '../lib/engine'
import { PROVIDER_LABEL, useApp, type Provider } from '../lib/store'

function Popover({ open, onClose, children, width = 320 }: { open: boolean; onClose: () => void; children: ReactNode; width?: number }) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) onClose() }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    setTimeout(() => window.addEventListener('mousedown', close))
    window.addEventListener('keydown', esc)
    return () => { window.removeEventListener('mousedown', close); window.removeEventListener('keydown', esc) }
  }, [open, onClose])
  return (
    <AnimatePresence>
      {open && (
        <motion.div ref={ref} initial={{ opacity: 0, y: 8, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 6, scale: 0.98 }}
          transition={{ duration: 0.16, ease }} style={{ width }} className="panel absolute bottom-full left-0 z-30 mb-2 origin-bottom-left p-3">
          {children}
        </motion.div>
      )}
    </AnimatePresence>
  )
}

function Btn({ label, onClick, children, active, tone }: { label: string; onClick: () => void; children: ReactNode; active?: boolean; tone?: 'ok' | 'bad' }) {
  const toneCls = active ? (tone === 'ok' ? '!border-emerald-400/60 text-emerald-300' : tone === 'bad' ? '!border-rose-400/60 text-rose-300' : '!border-forge-500/60 text-forge-300') : 'text-ink-200'
  return (
    <Tooltip label={label}>
      <motion.button whileTap={{ scale: 0.92 }} onClick={onClick} aria-label={label} className={`chip grid size-9 place-items-center hover:text-forge-300 ${toneCls}`}>
        {children}
      </motion.button>
    </Tooltip>
  )
}

export function AssetToolbar({ asset }: { asset: Asset }) {
  const engine = useEngine()
  const app = useApp()
  const [open, setOpen] = useState<null | 'modify' | 'reskin' | 'reject' | 'more' | 'roblox' | 'tags'>(null)
  const [instruction, setInstruction] = useState('')
  const [feedback, setFeedback] = useState(asset.feedback ?? '')
  const [variants, setVariants] = useState<string[]>([])
  const [picked, setPicked] = useState<string[]>(['Iron', 'Gold', 'Diamond'])
  const busy = isBusy(engine.activeJob)
  const aiProvider: Provider = app.provider === 'rule-based' ? 'claude-code' : app.provider
  const aiReady = engine.providers.find((p) => p.id === aiProvider)?.ready

  useEffect(() => { setFeedback(asset.feedback ?? '') }, [asset.id, asset.feedback])
  useEffect(() => { if (open === 'reskin' && !variants.length) api<string[]>('/variants').then(setVariants).catch(() => {}) }, [open, variants.length])

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    try {
      await fn()
      toast({ title: ok })
      setOpen(null)
    } catch (e) {
      toast({ title: 'Action failed', body: (e as EngineError).message, tone: 'warn' })
    }
  }

  const close = () => setOpen(null)
  return (
    <div className="flex items-center gap-1.5">
      <Btn label="Approve" active={asset.status === 'approved'} tone="ok"
        onClick={() => run(() => engine.patchAsset(asset.id, { status: asset.status === 'approved' ? 'draft' : 'approved' }), asset.status === 'approved' ? 'Approval removed' : 'Asset approved')}>
        <Check size={16} />
      </Btn>
      <div className="relative">
        <Btn label="Reject with feedback" active={asset.status === 'rejected'} tone="bad" onClick={() => setOpen(open === 'reject' ? null : 'reject')}><X size={16} /></Btn>
        <Popover open={open === 'reject'} onClose={close}>
          <p className="text-[13px] font-medium">Reject this asset</p>
          <p className="mt-0.5 text-[11.5px] text-ink-400">Feedback is stored with the asset for future project guidelines.</p>
          <div className="mt-2 flex flex-wrap gap-1">
            {['Incorrect proportions', 'Too realistic', 'Not enough detail', 'Excessive polygon count', 'Incorrect materials', 'Wrong silhouette', 'Inconsistent style'].map((f) => (
              <button key={f} onClick={() => setFeedback((x) => (x ? `${x}; ${f}` : f))} className="rounded-md border border-white/10 px-1.5 py-0.5 text-[11px] text-ink-300 hover:border-forge-500/50 hover:text-ink-100">{f}</button>
            ))}
          </div>
          <textarea value={feedback} onChange={(e) => setFeedback(e.target.value)} rows={3} placeholder="What is wrong?" className="panel-inset mt-2 w-full resize-none p-2 text-[12.5px] outline-none" />
          <button onClick={() => run(() => engine.patchAsset(asset.id, { status: 'rejected', feedback }), 'Asset rejected — feedback saved')} className="btn-forge mt-2 h-9 w-full text-[13px]">Reject</button>
        </Popover>
      </div>
      <span className="mx-0.5 h-6 w-px bg-white/10" />
      <div className="relative">
        <Btn label="Modify with words" onClick={() => setOpen(open === 'modify' ? null : 'modify')}><Wand2 size={16} /></Btn>
        <Popover open={open === 'modify'} onClose={close} width={360}>
          <p className="text-[13px] font-medium">Modify asset</p>
          <p className="mt-0.5 text-[11.5px] text-ink-400">Creates a new version with {PROVIDER_LABEL[aiProvider]}. Unaffected parts are preserved; previous versions stay restorable.</p>
          <textarea autoFocus value={instruction} onChange={(e) => setInstruction(e.target.value)} rows={3} placeholder="e.g. make the handle longer and add a metal border"
            className="panel-inset mt-2 w-full resize-none p-2 text-[12.5px] outline-none" />
          {!aiReady && <p className="mt-1 text-[11.5px] text-rose-300">{PROVIDER_LABEL[aiProvider]} is not ready — pick a ready provider in the top bar.</p>}
          <button disabled={busy || !aiReady || instruction.trim().length < 3}
            onClick={() => run(() => engine.modify(asset.id, instruction.trim(), aiProvider, app.settings.quality), 'Modification queued')}
            className="btn-forge mt-2 h-9 w-full text-[13px]">Apply change</button>
        </Popover>
      </div>
      <div className="relative">
        <Btn label="Material variants (geometry locked)" onClick={() => setOpen(open === 'reskin' ? null : 'reskin')}><Layers3 size={16} /></Btn>
        <Popover open={open === 'reskin'} onClose={close} width={340}>
          <p className="text-[13px] font-medium">Geometry-locked reskins</p>
          <p className="mt-0.5 text-[11.5px] text-ink-400">Same mesh, topology and UVs — only materials change. Each variant becomes its own asset; hashes prove the lock.</p>
          <div className="mt-2 grid grid-cols-3 gap-1.5">
            {variants.map((v) => {
              const on = picked.includes(v)
              return (
                <button key={v} onClick={() => setPicked((p) => (on ? p.filter((x) => x !== v) : [...p, v]))}
                  className={`h-8 rounded-md border text-[12px] transition-colors ${on ? 'border-forge-500/70 bg-forge-500/15 text-forge-200' : 'border-white/10 text-ink-300 hover:text-ink-100'}`}>{v}</button>
              )
            })}
          </div>
          <button disabled={busy || !picked.length} onClick={() => run(() => engine.reskin(asset.id, picked, app.settings.quality), `${picked.length} variant${picked.length > 1 ? 's' : ''} queued`)}
            className="btn-forge mt-2 h-9 w-full text-[13px]">Create {picked.length} variant{picked.length === 1 ? '' : 's'}</button>
        </Popover>
      </div>
      <div className="relative">
        <Btn label="Tags" active={(asset.tags?.length ?? 0) > 0} onClick={() => setOpen(open === 'tags' ? null : 'tags')}><Tag size={16} /></Btn>
        <Popover open={open === 'tags'} onClose={close} width={300}>
          <TagEditor asset={asset} />
        </Popover>
      </div>
      <div className="relative">
        <Btn label="Send to Roblox" onClick={() => setOpen(open === 'roblox' ? null : 'roblox')}><Gamepad2 size={16} /></Btn>
        <Popover open={open === 'roblox'} onClose={close} width={330}>
          <RobloxUploadBody asset={asset} onDone={close} />
        </Popover>
      </div>
      <div className="relative">
        <Btn label="More" onClick={() => setOpen(open === 'more' ? null : 'more')}><MoreHorizontal size={16} /></Btn>
        <Popover open={open === 'more'} onClose={close} width={220}>
          <div className="flex flex-col gap-0.5 text-[12.5px]">
            {(['glb', 'fbx', 'blend'] as const).map((k) => asset.files[k] && (
              <a key={k} href={fileUrl(asset.files[k])} download className="flex items-center gap-2 rounded-md px-2 py-1.5 text-ink-200 hover:bg-white/[0.06]"><Download size={14} /> Download .{k}</a>
            ))}
            {(asset.report?.lods ?? []).map((l) => asset.files[`lod${l.level}`] && (
              <a key={l.level} href={fileUrl(asset.files[`lod${l.level}`])} download className="flex items-center gap-2 rounded-md px-2 py-1.5 text-ink-200 hover:bg-white/[0.06]">
                <Download size={14} /> LOD{l.level} .glb <span className="ml-auto text-[11px] text-ink-500">{l.triangles.toLocaleString()} tris</span>
              </a>
            ))}
            {asset.maps && Object.keys(asset.maps).length > 0 && (
              <p className="px-2 pt-1 text-[11px] text-ink-500">Texture PNGs: Textures tab</p>
            )}
            <button onClick={() => run(() => engine.duplicate(asset.id), 'Asset duplicated')} className="flex items-center gap-2 rounded-md px-2 py-1.5 text-left text-ink-200 hover:bg-white/[0.06]"><Copy size={14} /> Duplicate</button>
            <button onClick={() => { if (window.confirm(`Delete "${asset.name}" and all its versions? This cannot be undone.`)) run(() => engine.remove(asset.id), 'Asset deleted') }}
              className="flex items-center gap-2 rounded-md px-2 py-1.5 text-left text-rose-300 hover:bg-rose-500/10"><Trash2 size={14} /> Delete…</button>
          </div>
        </Popover>
      </div>
    </div>
  )
}

/** Add / remove tags on an asset (saved immediately; searchable and filterable in the Library). */
function TagEditor({ asset }: { asset: Asset }) {
  const engine = useEngine()
  const [draft, setDraft] = useState('')
  const tags = asset.tags ?? []
  const save = (next: string[]) => engine.patchAsset(asset.id, { tags: next }).catch((e) => toast({ title: 'Could not save tags', body: (e as EngineError).message, tone: 'warn' }))
  const add = () => {
    const t = draft.trim().toLowerCase().replace(/^#/, '').replace(/\s+/g, '-').slice(0, 30)
    setDraft('')
    if (t && !tags.includes(t) && tags.length < 20) save([...tags, t])
  }
  return (
    <div>
      <p className="text-[13px] font-medium">Tags</p>
      <p className="mt-0.5 text-[11.5px] text-ink-400">Organise and find assets in the Library. Press Enter to add.</p>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {tags.map((t) => (
          <span key={t} className="flex items-center gap-1 rounded-md border border-forge-500/30 bg-forge-500/10 py-0.5 pl-2 pr-1 text-[12px] text-forge-200">
            #{t}
            <button onClick={() => save(tags.filter((x) => x !== t))} aria-label={`Remove tag ${t}`} className="grid size-4 place-items-center rounded text-forge-300 hover:bg-white/10"><X size={11} /></button>
          </span>
        ))}
        {!tags.length && <span className="text-[11.5px] text-ink-500">No tags yet</span>}
      </div>
      <form onSubmit={(e) => { e.preventDefault(); add() }} className="mt-2 flex gap-1.5">
        <input value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="e.g. dungeon, tier-1" maxLength={30} className="panel-inset h-8 min-w-0 flex-1 px-2 text-[12.5px] outline-none" />
        <button type="submit" disabled={!draft.trim()} className="btn-forge h-8 px-3 text-[12px]">Add</button>
      </form>
    </div>
  )
}
