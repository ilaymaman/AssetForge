import { motion } from 'motion/react'
import { AlertTriangle, ArrowRightLeft, Check, CircleDollarSign, History, RotateCcw, ShieldCheck, Sparkles, X } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { toast } from '../components/ui'
import { num, providerColor, providerName, usd, type UsageEntry } from '../pages/Billing'
import { api, EngineError, fileUrl, useAssetDetail, useEngine, type Asset, type AssetVersion } from '../lib/engine'

const GROUP_LABEL: Record<string, string> = { topology: 'Topology', uvs: 'UVs', materials: 'Materials', target: 'Target ready' }
const SEV: Record<string, string> = { high: 'bg-rose-500/15 text-rose-300 border-rose-400/30', medium: 'bg-forge-500/15 text-forge-300 border-forge-500/30', low: 'bg-white/[0.05] text-ink-300 border-white/10' }

function StatusIcon({ s }: { s: 'pass' | 'warn' | 'fail' }) {
  if (s === 'pass') return <span className="grid size-4 shrink-0 place-items-center rounded-full bg-emerald-400 text-ink-950"><Check size={11} strokeWidth={3.5} /></span>
  if (s === 'warn') return <span className="grid size-4 shrink-0 place-items-center rounded-full bg-forge-500 text-[10px] font-bold text-ink-950">!</span>
  return <span className="grid size-4 shrink-0 place-items-center rounded-full bg-rose-400 text-ink-950"><X size={11} strokeWidth={3.5} /></span>
}

/** Quality Report tab: AI visual review (labelled estimates) next to the deterministic technical checks. */
export function ReviewTab({ asset }: { asset: Asset }) {
  const r = asset.review
  const report = asset.report
  return (
    <div className="grid max-h-full w-full max-w-3xl gap-4 overflow-auto md:grid-cols-2">
      <div>
        <p className="mb-2 flex items-center gap-1.5 text-[12px] font-medium text-ink-200"><Sparkles size={14} className="text-forge-400" /> AI visual review <span className="font-normal text-ink-500">· estimates, not measurements</span></p>
        {r ? (
          <div className="space-y-2.5">
            <div className={`rounded-lg border p-3 ${r.verdict === 'pass' ? 'border-emerald-400/30 bg-emerald-500/5' : 'border-forge-500/30 bg-forge-500/5'}`}>
              <p className={`text-[13px] font-medium ${r.verdict === 'pass' ? 'text-emerald-300' : 'text-forge-300'}`}>{r.verdict === 'pass' ? 'Passed review' : 'Needs repair'} · {r.estimate_avg}/10</p>
              <p className="mt-1 text-[12px] leading-snug text-ink-300">{r.summary}</p>
              <p className="mt-1 text-[10.5px] text-ink-500">by {r.provider} in {r.seconds}s</p>
            </div>
            <div className="space-y-1">
              {Object.entries(r.scores).map(([k, v], i) => (
                <div key={k} className="flex items-center gap-2 text-[11.5px]">
                  <span className="w-28 shrink-0 capitalize text-ink-300">{k.replace('_', ' ')}</span>
                  <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-white/[0.06]">
                    <motion.div initial={{ width: 0 }} animate={{ width: `${v * 10}%` }} transition={{ delay: i * 0.04, duration: 0.6 }}
                      className={`h-full rounded-full ${v >= 7 ? 'bg-emerald-400' : v >= 5 ? 'bg-forge-400' : 'bg-rose-400'}`} />
                  </div>
                  <span className="w-6 text-right font-mono text-ink-200">{v}</span>
                </div>
              ))}
            </div>
            {r.issues.map((i, n) => (
              <div key={n} className="rounded-lg border border-white/[0.06] bg-black/20 p-2.5 text-[12px]">
                <p className="flex items-center gap-1.5"><span className={`rounded border px-1.5 py-px text-[10px] uppercase ${SEV[i.severity]}`}>{i.severity}</span><span className="font-medium text-ink-100">{i.area}</span></p>
                <p className="mt-1 text-ink-300">{i.observation}</p>
                <p className="mt-0.5 text-ink-400">Fix: {i.fix}</p>
              </div>
            ))}
          </div>
        ) : (
          <p className="rounded-lg border border-white/[0.06] p-3 text-[12px] text-ink-400">Not reviewed. Reviews run in Standard/High quality when an image-capable AI provider is ready.</p>
        )}
        <AssetUsage assetId={asset.id} version={asset.current_version} />
      </div>
      <div>
        <p className="mb-2 flex items-center gap-1.5 text-[12px] font-medium text-ink-200"><ShieldCheck size={14} className="text-forge-400" /> Technical validation <span className="font-normal text-ink-500">· measured in Blender</span></p>
        {report && (
          <div className="space-y-3">
            {Object.keys(GROUP_LABEL).map((g) => {
              const checks = report.checks.filter((c) => c.group === g)
              if (!checks.length) return null
              return (
                <div key={g}>
                  <p className="mb-1 text-[11px] uppercase tracking-wide text-ink-500">{GROUP_LABEL[g]}</p>
                  {checks.map((c) => (
                    <div key={c.id} className="flex items-start gap-2 py-1 text-[12px]">
                      <StatusIcon s={c.status} />
                      <div className="min-w-0">
                        <p className="text-ink-100">{c.label}</p>
                        <p className="break-words text-[11px] text-ink-400">{c.detail}</p>
                      </div>
                    </div>
                  ))}
                </div>
              )
            })}
            <p className="text-[11px] text-ink-500">Score {report.summary.technical_score} = (passed + 0.5 × warnings) ÷ {report.summary.total} checks · Blender {report.blender_version}</p>
          </div>
        )}
      </div>
    </div>
  )
}

/** AI usage for this asset across all its jobs (generation, modify, repair, review), as reported by the providers. */
function AssetUsage({ assetId, version }: { assetId: string; version: number }) {
  const [u, setU] = useState<{ entries: (UsageEntry & { job_kind?: string })[]; calls: number; cost_usd: number | null; input_tokens: number; output_tokens: number } | null>(null)
  useEffect(() => { let alive = true; api<typeof u>(`/assets/${assetId}/usage`).then((r) => alive && setU(r)).catch(() => alive && setU(null)); return () => { alive = false } }, [assetId, version])
  if (!u) return null
  return (
    <div className="mt-4">
      <p className="mb-2 flex items-center gap-1.5 text-[12px] font-medium text-ink-200"><CircleDollarSign size={14} className="text-forge-400" /> AI usage <span className="font-normal text-ink-500">· as reported by the provider</span></p>
      {u.calls === 0 ? (
        <p className="rounded-lg border border-white/[0.06] p-3 text-[12px] text-ink-400">No AI calls for this asset (offline planner, or made before usage tracking): $0.00.</p>
      ) : (
        <div className="rounded-lg border border-white/[0.06] p-3">
          <p className="text-[13px] text-ink-100"><span className="text-[18px] font-semibold tabular-nums">{usd(u.cost_usd)}</span> <span className="text-ink-400">· {u.calls} calls · {num(u.input_tokens + u.output_tokens)} tokens</span></p>
          <div className="mt-2 space-y-1">
            {u.entries.map((e) => (
              <div key={e.id} className="flex items-center gap-2 text-[11.5px] text-ink-300">
                <span className="size-2 shrink-0 rounded-[3px]" style={{ background: providerColor(e.provider) }} />
                <span className="flex-1 truncate">{e.purpose}{e.job_kind && e.job_kind !== 'generate' ? ` (${e.job_kind})` : ''} · {providerName(e.provider)}{!e.ok ? ' · failed' : ''}</span>
                <span className="tabular-nums text-ink-400">{num(e.input_tokens + e.output_tokens)} tok</span>
                <span className="w-16 text-right tabular-nums text-ink-100">{usd(e.cost_usd)}</span>
              </div>
            ))}
          </div>
          <p className="mt-2 text-[10.5px] text-ink-500">Full breakdown in Settings → Billing.</p>
        </div>
      )}
    </div>
  )
}

const KIND: Record<string, string> = { generate: 'Generated', repair: 'AI repair', modify: 'Modified', reskin: 'Reskin', duplicate: 'Duplicate' }

/** Versions tab: history, restore and side-by-side comparison. */
export function VersionsTab({ asset }: { asset: Asset }) {
  const detail = useAssetDetail(asset.id)
  const { restore } = useEngine()
  const versions = detail?.versions ?? []
  const [a, setA] = useState<number | null>(null)
  const [b, setB] = useState<number | null>(null)
  useEffect(() => {
    if (versions.length) {
      setB(asset.current_version)
      setA(versions.length > 1 ? versions[Math.max(0, versions.findIndex((v) => v.version === asset.current_version) - 1)].version : null)
    }
  }, [detail?.id, versions.length, asset.current_version])  // eslint-disable-line react-hooks/exhaustive-deps
  const va = useMemo(() => versions.find((v) => v.version === a), [versions, a])
  const vb = useMemo(() => versions.find((v) => v.version === b), [versions, b])

  const doRestore = async (v: number) => {
    try {
      await restore(asset.id, v)
      toast({ title: `Restored v${v}`, body: 'Newer versions are kept; you can switch back any time.' })
    } catch (e) {
      toast({ title: 'Restore failed', body: (e as EngineError).message, tone: 'warn' })
    }
  }

  if (!detail) return <p className="text-[12.5px] text-ink-400">Loading versions…</p>
  return (
    <div className="max-h-full w-full max-w-3xl overflow-auto">
      <p className="mb-2 flex items-center gap-1.5 text-[12px] text-ink-400"><History size={14} /> {versions.length} version{versions.length === 1 ? '' : 's'} · click two to compare</p>
      <div className="flex gap-2 overflow-x-auto pb-2">
        {versions.map((v, i) => {
          const role = v.version === a ? 'A' : v.version === b ? 'B' : null
          return (
            <motion.button key={v.version} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.04 }}
              onClick={() => { if (v.version === b) return; setA(b); setB(v.version) }}
              className={`relative w-[132px] shrink-0 overflow-hidden rounded-lg border text-left transition-colors ${role ? 'border-forge-500/70' : 'border-white/10 hover:border-white/20'}`}>
              <img src={fileUrl(v.thumbnail)} alt="" className="h-[84px] w-full bg-gradient-to-b from-ink-700 to-ink-850 object-contain" />
              {role && <span className="absolute left-1.5 top-1.5 grid size-5 place-items-center rounded-md bg-forge-500 text-[11px] font-bold text-ink-950">{role}</span>}
              {v.version === asset.current_version && <span className="absolute right-1.5 top-1.5 rounded bg-black/60 px-1 text-[10px] text-emerald-300">current</span>}
              <div className="p-1.5">
                <p className="text-[12px] font-medium">v{v.version} · {KIND[v.kind] ?? v.kind}</p>
                <p className="text-[10.5px] text-ink-400">{v.triangles.toLocaleString()} tris · {v.technical_score}{v.review ? ` · AI ${v.review.estimate_avg}` : ''}</p>
              </div>
            </motion.button>
          )
        })}
      </div>
      {va && vb ? (
        <div className="mt-2 grid grid-cols-2 gap-3">
          {[va, vb].map((v, i) => <VersionCard key={v.version} v={v} label={i ? 'B' : 'A'} current={v.version === asset.current_version} onRestore={() => doRestore(v.version)} />)}
          <div className="col-span-2 flex flex-wrap items-center gap-x-4 gap-y-1 rounded-lg border border-white/[0.06] bg-black/20 px-3 py-2 text-[11.5px] text-ink-300">
            <ArrowRightLeft size={13} className="text-forge-400" />
            <span>Triangles {delta(va.triangles, vb.triangles)}</span>
            <span>Technical {delta(va.technical_score, vb.technical_score)}</span>
            {va.review && vb.review && <span>AI estimate {delta(va.review.estimate_avg, vb.review.estimate_avg)}</span>}
            <span>Geometry {va.geometry_hash === vb.geometry_hash ? 'identical' : 'changed'}</span>
          </div>
        </div>
      ) : vb ? (
        <VersionCard v={vb} label="B" current onRestore={() => {}} />
      ) : null}
    </div>
  )
}

function delta(x: number, y: number) {
  const d = Math.round((y - x) * 10) / 10
  return <b className={d > 0 ? 'text-emerald-300' : d < 0 ? 'text-rose-300' : 'text-ink-200'}>{x.toLocaleString()} → {y.toLocaleString()}</b>
}

function VersionCard({ v, label, current, onRestore }: { v: AssetVersion; label: string; current: boolean; onRestore: () => void }) {
  return (
    <div className="rounded-lg border border-white/[0.08] bg-black/20 p-2.5">
      <img src={fileUrl(v.thumbnail)} alt="" className="aspect-square w-full rounded-md bg-gradient-to-b from-ink-700 to-ink-850 object-contain" />
      <div className="mt-2 flex items-center gap-2">
        <span className="grid size-5 place-items-center rounded bg-forge-500 text-[11px] font-bold text-ink-950">{label}</span>
        <p className="flex-1 text-[12.5px] font-medium">v{v.version} · {KIND[v.kind] ?? v.kind}</p>
        {!current && <button onClick={onRestore} className="chip flex h-7 items-center gap-1 px-2 text-[11.5px]"><RotateCcw size={12} /> Restore</button>}
      </div>
      {v.change_summary && <p className="mt-1 text-[11.5px] leading-snug text-ink-300">{v.change_summary}</p>}
      {v.review && v.review.verdict !== 'pass' && (
        <p className="mt-1 flex gap-1 text-[11px] text-forge-300"><AlertTriangle size={12} className="mt-px shrink-0" /> {v.review.issues.length} review issue{v.review.issues.length === 1 ? '' : 's'}</p>
      )}
    </div>
  )
}
