import { AnimatePresence, motion } from 'motion/react'
import { AlertTriangle, Download, Loader2, RefreshCw, Rocket, Terminal } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { desktop, type RuntimeState } from '../lib/engine'
import { ease } from './ui'

/** Desktop only: first-run runtime setup, engine start-up and crash states. Renders nothing once the engine is ready. */
export function SetupScreen() {
  const [rt, setRt] = useState<RuntimeState | null>(null)
  const [showLog, setShowLog] = useState(false)
  const logRef = useRef<HTMLPreElement>(null)

  useEffect(() => {
    if (!desktop?.runtime) return
    let alive = true
    const tick = async () => {
      const s = await desktop!.runtime!()
      if (!alive) return
      setRt(s)
      setTimeout(tick, s?.phase === 'ready' ? 4000 : 700)
    }
    tick()
    return () => { alive = false }
  }, [])
  useEffect(() => { logRef.current?.scrollTo({ top: logRef.current.scrollHeight }) }, [rt?.log.length, showLog])

  const visible = !!rt && rt.phase !== 'ready'
  const phase = rt?.phase
  const busy = phase === 'installing' || phase === 'starting' || phase === 'checking'

  return (
    <AnimatePresence>
      {visible && (
        <motion.div role="dialog" aria-modal="true" aria-labelledby="setup-title" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
          className="fixed inset-0 z-[120] grid place-items-center bg-[#0b0c10]/90 p-4 backdrop-blur-md">
          <motion.div initial={{ y: 14, scale: 0.98 }} animate={{ y: 0, scale: 1 }} transition={{ duration: 0.3, ease }} className="panel w-full max-w-xl p-6">
            <div className="flex items-center gap-3">
              <div className="grid size-11 place-items-center rounded-xl bg-forge-500/15 text-forge-400">
                {busy ? <Loader2 className="animate-spin" /> : phase === 'error' || phase === 'crashed' || phase === 'needs-python' ? <AlertTriangle /> : <Rocket />}
              </div>
              <div>
                <h2 id="setup-title" className="text-[18px] font-semibold">
                  {phase === 'needs-setup' && 'Finish setting up AssetForge'}
                  {phase === 'needs-python' && 'Python 3.11+ is required'}
                  {phase === 'installing' && 'Installing the engine runtime…'}
                  {(phase === 'starting' || phase === 'checking') && 'Starting the engine…'}
                  {phase === 'error' && 'Something went wrong'}
                  {phase === 'crashed' && 'The engine stopped'}
                </h2>
                <p className="text-[13px] text-ink-400" aria-live="polite">
                  {phase === 'needs-setup' && `Found Python ${rt?.pythonVersion}. AssetForge will create a private environment and download its engine packages (FastAPI, Uvicorn, Pydantic, HTTPX) from PyPI — about 30 MB, once.`}
                  {phase === 'needs-python' && 'AssetForge runs its local engine on Python. Install Python 3.11 or newer (tick “Add python.exe to PATH”), then check again.'}
                  {phase === 'installing' && 'This takes a minute. Nothing leaves your computer except the package downloads.'}
                  {(phase === 'starting' || phase === 'checking') && 'Interrupted jobs from a previous session are recovered automatically.'}
                  {(phase === 'error' || phase === 'crashed') && rt?.error}
                </p>
              </div>
            </div>

            <div className="mt-5 flex flex-wrap gap-2">
              {phase === 'needs-setup' && <button onClick={() => desktop?.setupRuntime?.()} className="btn-forge flex h-10 items-center gap-2 px-4 text-[13.5px]"><Download size={15} /> Install runtime</button>}
              {phase === 'needs-python' && <button onClick={() => desktop?.openPythonDownload?.()} className="btn-forge flex h-10 items-center gap-2 px-4 text-[13.5px]"><Download size={15} /> Get Python</button>}
              {(phase === 'needs-python' || phase === 'error') && <button onClick={async () => setRt(await desktop!.recheckRuntime!())} className="chip flex h-10 items-center gap-2 px-4 text-[13px]"><RefreshCw size={14} /> Check again</button>}
              {phase === 'error' && rt?.python && <button onClick={() => desktop?.setupRuntime?.()} className="chip h-10 px-4 text-[13px]">Retry install</button>}
              {phase === 'crashed' && <button onClick={() => desktop?.restartEngine()} className="btn-forge flex h-10 items-center gap-2 px-4 text-[13.5px]"><RefreshCw size={15} /> Restart engine</button>}
              {(rt?.log.length ?? 0) > 0 && <button onClick={() => setShowLog((v) => !v)} aria-expanded={showLog} className="chip flex h-10 items-center gap-2 px-3 text-[12.5px]"><Terminal size={14} /> {showLog ? 'Hide' : 'Show'} log</button>}
            </div>
            {phase === 'installing' && (
              <div className="mt-4 h-1.5 overflow-hidden rounded-full bg-white/[0.06]" role="progressbar" aria-label="Installing">
                <motion.div className="h-full w-1/3 rounded-full bg-forge-500" animate={{ x: ['-100%', '300%'] }} transition={{ repeat: Infinity, duration: 1.4, ease: 'easeInOut' }} />
              </div>
            )}
            {showLog && <pre ref={logRef} className="panel-inset mt-3 max-h-60 overflow-auto p-3 font-mono text-[11px] leading-relaxed text-ink-300">{rt?.log.join('\n')}</pre>}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
