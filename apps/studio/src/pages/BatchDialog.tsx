import { AnimatePresence, motion } from 'motion/react'
import { ListPlus, X } from 'lucide-react'
import { useState } from 'react'
import { ease, toast } from '../components/ui'
import { api, EngineError, useEngine, type Job } from '../lib/engine'
import { PROVIDER_LABEL, STYLES, useApp } from '../lib/store'

/** Batch production: one prompt per line, shared style/target/provider/quality/collection; each job validated individually. */
export function BatchDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const app = useApp()
  const { refresh } = useEngine()
  const [text, setText] = useState('wooden crate\nsmall barrel\nstylized treasure chest with gold trim\nred potion')
  const [collection, setCollection] = useState('')
  const [sending, setSending] = useState(false)
  const prompts = text.split('\n').map((l) => l.trim()).filter(Boolean)

  const submit = async () => {
    setSending(true)
    try {
      const r = await api<{ jobs: Job[]; errors: { index: number; prompt: string; error: string }[] }>('/batch', {
        method: 'POST',
        body: JSON.stringify({ prompts, style: app.style, export_target: app.exportTarget, project: app.project, provider: app.provider, quality: app.settings.quality, collection: collection.trim() || null }),
      })
      await refresh()
      toast({ title: `${r.jobs.length} job${r.jobs.length === 1 ? '' : 's'} queued`, body: r.errors.length ? `${r.errors.length} skipped: ${r.errors.map((e) => `"${e.prompt}" — ${e.error}`).join('; ')}` : 'They run one at a time; progress shows on the Dashboard.', tone: r.errors.length ? 'warn' : 'info' })
      onClose()
    } catch (e) {
      toast({ title: 'Batch failed', body: (e as EngineError).message, tone: 'warn' })
    } finally {
      setSending(false)
    }
  }

  return (
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-[90] grid place-items-center bg-black/60 p-4 backdrop-blur-sm" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onMouseDown={onClose}>
          <motion.div onMouseDown={(e) => e.stopPropagation()} initial={{ opacity: 0, y: 16, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 10 }} transition={{ duration: 0.25, ease }}
            className="panel w-full max-w-lg p-5">
            <div className="flex items-start gap-3">
              <ListPlus size={22} className="mt-0.5 text-forge-500" />
              <div className="flex-1">
                <h2 className="text-[17px] font-semibold">Batch generation</h2>
                <p className="text-[12.5px] text-ink-400">One asset per line. Shared: {STYLES.find((s) => s.id === app.style)?.label} style · {app.exportTarget} · {PROVIDER_LABEL[app.provider]} · {app.settings.quality}.</p>
              </div>
              <button onClick={onClose} aria-label="Close" className="chip grid size-8 place-items-center"><X size={15} /></button>
            </div>
            <textarea value={text} onChange={(e) => setText(e.target.value)} rows={8} className="panel-inset mt-4 w-full resize-y p-3 font-mono text-[12.5px] leading-relaxed outline-none focus:border-forge-500/50" />
            <input value={collection} onChange={(e) => setCollection(e.target.value)} placeholder="Collection name (optional)" className="panel-inset mt-2 h-10 w-full px-3 text-[13px] outline-none" />
            <button disabled={sending || !prompts.length || prompts.length > 50} onClick={submit} className="btn-forge mt-3 h-11 w-full text-[14px]">
              {sending ? 'Queuing…' : `Queue ${prompts.length} asset${prompts.length === 1 ? '' : 's'}`}
            </button>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
