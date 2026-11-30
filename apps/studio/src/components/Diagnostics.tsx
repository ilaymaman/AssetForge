import { motion } from 'motion/react'
import { CheckCircle2, ClipboardCopy, Info, Loader2, Stethoscope, TriangleAlert, XCircle } from 'lucide-react'
import { useState } from 'react'
import { api, desktop, EngineError } from '../lib/engine'
import { Panel, PanelHeader, toast } from './ui'

interface Check { id: string; label: string; status: 'pass' | 'warn' | 'fail' | 'info'; detail: string; fix: string | null }
interface Report { engine_version: string; platform: string; ran_at: number; seconds: number; summary: Record<string, number>; checks: Check[] }

const ICON = {
  pass: <CheckCircle2 size={15} className="text-emerald-400" aria-label="pass" />,
  warn: <TriangleAlert size={15} className="text-amber-300" aria-label="warning" />,
  fail: <XCircle size={15} className="text-rose-400" aria-label="failed" />,
  info: <Info size={15} className="text-sky-300" aria-label="info" />,
}

/** Installation diagnostics: every line is a real probe run by the engine. */
export function DiagnosticsPanel() {
  const [report, setReport] = useState<Report | null>(null)
  const [busy, setBusy] = useState(false)
  const run = async () => {
    setBusy(true)
    try { setReport(await api<Report>('/diagnostics')) } catch (e) { toast({ title: 'Diagnostics failed', body: (e as EngineError).message, tone: 'warn' }) } finally { setBusy(false) }
  }
  const copy = async () => {
    if (!report) return
    const log = desktop ? (await desktop.engineLog()).slice(-40).join('\n') : ''
    const text = [`AssetForge diagnostics — engine ${report.engine_version} — ${report.platform} — ${new Date(report.ran_at * 1000).toISOString()}`,
      ...report.checks.map((c) => `[${c.status.toUpperCase()}] ${c.label}: ${c.detail}${c.fix ? `  → ${c.fix}` : ''}`),
      ...(log ? ['', 'Engine log (last 40 lines):', log] : [])].join('\n')
    await navigator.clipboard.writeText(text)
    toast({ title: 'Diagnostics copied', body: 'Contains no API keys or tokens.' })
  }
  return (
    <Panel delay={0.18} className="p-4 lg:col-span-2">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <PanelHeader icon={<Stethoscope />} title="Installation diagnostics" subtitle="Python, packages, data folder, database, Blender, toolkit, providers, Roblox, network" />
        <div className="flex gap-2">
          {report && <button onClick={copy} className="chip flex h-9 items-center gap-1.5 px-3 text-[12.5px]"><ClipboardCopy size={14} /> Copy report</button>}
          <button onClick={run} disabled={busy} className="btn-forge flex h-9 items-center gap-1.5 px-4 text-[12.5px]">{busy && <Loader2 size={14} className="animate-spin" />} Run diagnostics</button>
        </div>
      </div>
      {report && (
        <>
          <p className="mt-3 text-[12px] text-ink-400" aria-live="polite">
            {report.summary.pass} passed · {report.summary.warn} warnings · {report.summary.fail} failed · {report.seconds}s
          </p>
          <ul className="mt-2 grid gap-1.5 md:grid-cols-2">
            {report.checks.map((c, i) => (
              <motion.li key={c.id} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.025 }}
                className="flex gap-2.5 rounded-lg border border-white/[0.06] bg-white/[0.02] p-2.5">
                <span className="mt-0.5">{ICON[c.status]}</span>
                <div className="min-w-0">
                  <p className="text-[12.5px] font-medium">{c.label}</p>
                  <p className="break-words text-[11.5px] text-ink-400">{c.detail}</p>
                  {c.fix && <p className="mt-0.5 text-[11.5px] text-forge-300">{c.fix}</p>}
                </div>
              </motion.li>
            ))}
          </ul>
        </>
      )}
    </Panel>
  )
}
