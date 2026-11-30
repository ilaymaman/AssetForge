import { motion } from 'motion/react'
import { ChevronDown, ChevronRight, CircleDollarSign, Coins, Cpu, Info, ReceiptText, Sparkles } from 'lucide-react'
import { Fragment, useEffect, useMemo, useState } from 'react'
import { api, EngineError, useEngine } from '../lib/engine'
import { PROVIDER_LABEL, PROVIDERS } from '../lib/store'
import { Panel, PanelHeader } from '../components/ui'

/* ------------------------------------------------------------------------------------------------ types */
type CostKind = 'billed' | 'api_equivalent' | 'subscription' | 'free' | 'unreported'
interface Totals { calls: number; failed: number; input_tokens: number; output_tokens: number; cached_tokens: number; cost_usd: number | null; billed_usd: number; seconds: number }
interface Day { date: string; cost_usd: number; tokens: number; calls: number }
interface ProviderUsage extends Totals { provider: string; models: string[]; cost_kinds: CostKind[]; generations: number; daily: Day[] }
interface Summary { days: number; dates: string[]; totals: Totals; providers: ProviderUsage[]; all_time_calls: number; tracking_since: number | null }
export interface UsageEntry {
  id: string; ts: number; provider: string; model: string | null; purpose: string; agent: string | null; job_id: string | null; ok: number
  duration_ms: number; input_tokens: number; output_tokens: number; cached_tokens: number; cost_usd: number | null; cost_kind: CostKind; error: string | null
}
interface Generation extends Totals { id: string; prompt: string; style: string; status: string; kind: string; asset_id: string | null; asset_name: string | null; created_at: number; providers: string[]; entries: UsageEntry[] }

type Metric = 'cost' | 'tokens' | 'calls'

/* ------------------------------------------------------------------------------------------------ encoding */
/** Fixed colour per provider (follows the entity, never its rank). Validated categorical slots for the dark surface #16171d. */
const SLOTS = ['#3987e5', '#d95926', '#199e70', '#c98500', '#d55181', '#0ca30c']
const AI_PROVIDERS = PROVIDERS.filter((p) => p !== 'rule-based')
export const providerColor = (id: string) => SLOTS[Math.max(0, AI_PROVIDERS.indexOf(id as never)) % SLOTS.length]
export const providerName = (id: string) => (PROVIDER_LABEL as Record<string, string>)[id] ?? id

const KIND: Record<CostKind, { label: string; note: string }> = {
  billed: { label: 'Billed', note: 'Charged to your account by the provider.' },
  api_equivalent: { label: 'API-equivalent', note: 'What the call would cost on the API. Your subscription is not charged per call.' },
  subscription: { label: 'Subscription', note: 'Included in your subscription. The CLI reports tokens but no price.' },
  free: { label: 'Free (local)', note: 'Runs on your own machine.' },
  unreported: { label: 'Not reported', note: 'The provider did not report a cost for these calls.' },
}
const PURPOSE: Record<string, string> = { plan: 'Plan', modify: 'Modify', repair: 'Repair', review: 'Review', style_analysis: 'Style analysis', knowledge: 'Knowledge', connection_test: 'Connection test' }

export const usd = (v: number | null | undefined) => (v == null ? '—' : v === 0 ? '$0.00' : v < 0.01 ? `$${v.toFixed(4)}` : `$${v.toFixed(2)}`)
export const num = (v: number) => (v >= 1e6 ? `${(v / 1e6).toFixed(1)}M` : v >= 1e4 ? `${(v / 1e3).toFixed(0)}k` : v >= 1e3 ? `${(v / 1e3).toFixed(1)}k` : String(v))
const metricOf = (d: Day, m: Metric) => (m === 'cost' ? d.cost_usd : m === 'tokens' ? d.tokens : d.calls)
const fmtMetric = (v: number, m: Metric) => (m === 'cost' ? usd(v) : m === 'tokens' ? `${num(v)} tokens` : `${v} call${v === 1 ? '' : 's'}`)
const shortDate = (d: string) => new Date(`${d}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
const niceMax = (v: number) => { if (v <= 0) return 1; const p = 10 ** Math.floor(Math.log10(v)); return [1, 2, 2.5, 5, 10].map((s) => s * p).find((s) => s >= v)! }

/* ------------------------------------------------------------------------------------------------ small pieces */
function Seg<T extends string>({ value, options, onChange, label }: { value: T; options: [T, string][]; onChange: (v: T) => void; label: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="panel-inset flex gap-1 p-1">
      {options.map(([v, l]) => (
        <button key={v} role="radio" aria-checked={value === v} onClick={() => onChange(v)}
          className={`h-8 rounded-md px-3 text-[12.5px] transition-colors ${value === v ? 'bg-forge-500/15 text-forge-200 ring-1 ring-forge-500/50' : 'text-ink-300 hover:text-ink-100'}`}>{l}</button>
      ))}
    </div>
  )
}

function Stat({ icon, label, value, sub }: { icon: React.ReactNode; label: string; value: string; sub?: string }) {
  return (
    <div className="panel p-4">
      <div className="flex items-center justify-between text-[12.5px] text-ink-300">{label}<span className="text-forge-500 [&_svg]:size-4">{icon}</span></div>
      <p className="mt-2 text-[28px] font-semibold tabular-nums tracking-[-0.02em] text-ink-100">{value}</p>
      {sub && <p className="mt-0.5 text-[11.5px] text-ink-400">{sub}</p>}
    </div>
  )
}

const Swatch = ({ id }: { id: string }) => <span className="inline-block size-2.5 shrink-0 rounded-[3px]" style={{ background: providerColor(id) }} />

/** Stacked (or single-series) daily bar chart with gridlines, sparse date labels and a per-day hover tooltip. */
function DailyBars({ dates, series, metric, height = 220, compact = false, max: forcedMax }: {
  dates: string[]; series: { id: string; daily: Day[] }[]; metric: Metric; height?: number; compact?: boolean; max?: number
}) {
  const [hover, setHover] = useState<number | null>(null)
  const totals = dates.map((_, i) => series.reduce((s, p) => s + metricOf(p.daily[i], metric), 0))
  const max = forcedMax ?? niceMax(Math.max(...totals, 0))
  const ticks = compact ? [max] : [max, max / 2]
  const labelIdx = compact ? [0, dates.length - 1] : [0, Math.floor((dates.length - 1) / 2), dates.length - 1]
  return (
    <div className="relative">
      <div className="flex">
        {!compact && (
          <div className="relative mr-2 w-14 shrink-0 text-right text-[11px] tabular-nums text-ink-400" style={{ height }}>
            {[...ticks, 0].map((t) => <span key={t} className="absolute right-0 -translate-y-1/2" style={{ top: `${(1 - t / max) * 100}%` }}>{metric === 'cost' ? usd(t) : num(t)}</span>)}
          </div>
        )}
        <div className="relative min-w-0 flex-1" style={{ height }} onMouseLeave={() => setHover(null)}>
          {[...ticks, 0].map((t) => <div key={t} className={`absolute inset-x-0 border-t ${t === 0 ? 'border-white/15' : 'border-dashed border-white/[0.06]'}`} style={{ top: `${(1 - t / max) * 100}%` }} />)}
          <div className="absolute inset-0 flex items-end" style={{ gap: dates.length > 45 ? 1 : 3 }}>
            {dates.map((d, i) => {
              const parts = series.map((p) => ({ id: p.id, v: metricOf(p.daily[i], metric) })).filter((p) => p.v > 0)
              return (
                <div key={d} className="relative flex h-full min-w-0 flex-1 cursor-default flex-col justify-end" onMouseEnter={() => setHover(i)}>
                  {hover === i && <div className="absolute inset-x-[-1px] inset-y-0 rounded-sm bg-white/[0.04]" />}
                  <div className="relative flex flex-col-reverse gap-[2px]" style={{ height: `${(totals[i] / max) * 100}%` }}>
                    {parts.map((p, k) => (
                      <div key={p.id} style={{ flexGrow: p.v / totals[i], flexBasis: 0, minHeight: 2, background: providerColor(p.id), borderRadius: k === parts.length - 1 ? '4px 4px 0 0' : 0 }} />
                    ))}
                  </div>
                </div>
              )
            })}
          </div>
          {hover !== null && (
            <div className="pointer-events-none absolute z-10 min-w-44 rounded-lg border border-white/10 bg-[#0f1014]/95 px-3 py-2 text-[12px] shadow-xl"
              style={{ left: `${((hover + 0.5) / dates.length) * 100}%`, top: 4, transform: `translateX(${hover > dates.length / 2 ? 'calc(-100% - 10px)' : '10px'})` }}>
              <p className="font-medium text-ink-100">{shortDate(dates[hover])}</p>
              {series.map((p) => ({ id: p.id, v: metricOf(p.daily[hover], metric) })).filter((p) => p.v > 0 || series.length === 1).map((p) => (
                <p key={p.id} className="mt-1 flex items-center gap-2 text-ink-300"><Swatch id={p.id} /><span className="flex-1">{providerName(p.id)}</span><span className="tabular-nums text-ink-100">{fmtMetric(p.v, metric)}</span></p>
              ))}
              {series.length > 1 && <p className="mt-1.5 flex justify-between border-t border-white/10 pt-1.5 text-ink-300">Total <span className="tabular-nums text-ink-100">{fmtMetric(totals[hover], metric)}</span></p>}
              {totals[hover] === 0 && <p className="mt-1 text-ink-400">No AI usage</p>}
            </div>
          )}
        </div>
      </div>
      <div className={`relative mt-1.5 h-4 text-[11px] text-ink-400 ${compact ? '' : 'ml-16'}`}>
        {labelIdx.map((i, k) => (
          <span key={i} className="absolute whitespace-nowrap" style={{ left: `${((i + 0.5) / dates.length) * 100}%`, transform: k === 0 ? 'translateX(-20%)' : k === labelIdx.length - 1 ? 'translateX(-80%)' : 'translateX(-50%)' }}>{shortDate(dates[i])}</span>
        ))}
      </div>
    </div>
  )
}

/** One row per AI call (used in the generation table and on the asset's Report tab). */
export function UsageCalls({ entries }: { entries: UsageEntry[] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-left text-[12px]">
        <thead className="text-ink-400">
          <tr className="[&>th]:px-2 [&>th]:py-1.5 [&>th]:font-medium">
            <th>Step</th><th>Provider · model</th><th className="text-right">Tokens in / out</th><th className="text-right">Cached</th><th className="text-right">Time</th><th className="text-right">Cost</th>
          </tr>
        </thead>
        <tbody>
          {entries.map((e) => (
            <tr key={e.id} className="border-t border-white/[0.06] text-ink-200 [&>td]:px-2 [&>td]:py-1.5">
              <td>{PURPOSE[e.purpose] ?? e.purpose}{!e.ok && <span className="ml-1.5 text-rose-300" title={e.error ?? ''}>failed</span>}</td>
              <td><span className="inline-flex items-center gap-1.5"><Swatch id={e.provider} />{providerName(e.provider)}{e.model && <span className="font-mono text-[11px] text-ink-400">{e.model}</span>}</span></td>
              <td className="text-right tabular-nums">{num(e.input_tokens)} / {num(e.output_tokens)}</td>
              <td className="text-right tabular-nums text-ink-400">{e.cached_tokens ? num(e.cached_tokens) : '—'}</td>
              <td className="text-right tabular-nums text-ink-400">{(e.duration_ms / 1000).toFixed(1)} s</td>
              <td className="text-right tabular-nums" title={KIND[e.cost_kind]?.note}>{usd(e.cost_usd)} <span className="text-[10.5px] text-ink-400">{KIND[e.cost_kind]?.label}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/* ------------------------------------------------------------------------------------------------ page */
export function BillingView() {
  const { status } = useEngine()
  const [days, setDays] = useState<'7' | '30' | '90'>(() => { try { return (localStorage.getItem('af.billing.days') as '7' | '30' | '90') || '30' } catch { return '30' } })
  const [metric, setMetric] = useState<Metric>('cost')
  const [summary, setSummary] = useState<Summary | null>(null)
  const [gens, setGens] = useState<Generation[]>([])
  const [other, setOther] = useState<UsageEntry[]>([])
  const [error, setError] = useState<string | null>(null)
  const [open, setOpen] = useState<string | null>(null)

  useEffect(() => {
    if (status !== 'online') return
    try { localStorage.setItem('af.billing.days', days) } catch { /* private mode */ }
    let alive = true
    Promise.all([api<Summary>(`/billing/summary?days=${days}`), api<Generation[]>('/billing/generations?limit=100'), api<UsageEntry[]>('/billing/other?limit=50')])
      .then(([s, g, o]) => { if (alive) { setSummary(s); setGens(g); setOther(o); setError(null) } })
      .catch((e) => alive && setError((e as EngineError).message))
    return () => { alive = false }
  }, [status, days])

  const providers = useMemo(() => (summary?.providers ?? []).slice().sort((a, b) => AI_PROVIDERS.indexOf(a.provider as never) - AI_PROVIDERS.indexOf(b.provider as never)), [summary])
  const sharedMax = useMemo(() => niceMax(Math.max(0, ...providers.flatMap((p) => p.daily.map((d) => metricOf(d, metric))))), [providers, metric])

  if (error) return <Panel className="p-4 text-[13px] text-rose-300">Could not load billing: {error}</Panel>
  if (!summary) return <Panel className="p-4 text-[13px] text-ink-400">{status === 'online' ? 'Loading usage…' : 'Engine offline.'}</Panel>
  const t = summary.totals
  const empty = summary.all_time_calls === 0

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="flex items-center gap-1.5 text-[12.5px] text-ink-400"><Info size={14} />
          {summary.tracking_since ? `Usage tracked since ${new Date(summary.tracking_since * 1000).toLocaleDateString()}. ` : ''}Costs are exactly what each provider reports. Nothing is estimated.
        </p>
        <div className="flex flex-wrap gap-2">
          <Seg label="Measure" value={metric} onChange={setMetric} options={[['cost', 'Cost'], ['tokens', 'Tokens'], ['calls', 'Calls']]} />
          <Seg label="Time range" value={days} onChange={setDays} options={[['7', '7 days'], ['30', '30 days'], ['90', '90 days']]} />
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Stat icon={<CircleDollarSign />} label="Reported cost" value={usd(t.cost_usd ?? 0)} sub="Billed + API-equivalent" />
        <Stat icon={<ReceiptText />} label="Actually billed" value={usd(t.billed_usd)} sub="Pay-per-use providers (OpenRouter)" />
        <Stat icon={<Coins />} label="Tokens" value={num(t.input_tokens + t.output_tokens)} sub={`${num(t.input_tokens)} in · ${num(t.output_tokens)} out · ${num(t.cached_tokens)} cached`} />
        <Stat icon={<Sparkles />} label="AI calls" value={String(t.calls)} sub={`${gens.filter((g) => g.created_at * 1000 > Date.now() - Number(days) * 864e5).length} generations · ${t.failed} failed`} />
      </div>

      <Panel className="p-4">
        <PanelHeader icon={<CircleDollarSign />} title="All providers" subtitle={`${metric === 'cost' ? 'Reported cost' : metric === 'tokens' ? 'Tokens' : 'AI calls'} per day, stacked by provider`} />
        {empty ? (
          <p className="mt-6 pb-4 text-center text-[13px] text-ink-400">No AI calls recorded yet. Generate an asset with an AI provider and its usage appears here. Offline (rule-based) generations cost nothing.</p>
        ) : (
          <>
            <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-ink-300">
              {providers.map((p) => <span key={p.provider} className="inline-flex items-center gap-1.5"><Swatch id={p.provider} />{providerName(p.provider)}</span>)}
            </div>
            <div className="mt-4"><DailyBars dates={summary.dates} series={providers.map((p) => ({ id: p.provider, daily: p.daily }))} metric={metric} /></div>
          </>
        )}
      </Panel>

      {providers.length > 0 && (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {providers.map((p, i) => {
            const kind = p.cost_kinds.includes('billed') ? 'billed' : p.cost_kinds[0] ?? 'unreported'
            return (
              <Panel key={p.provider} delay={0.04 * i} className="p-4">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="flex items-center gap-2 text-[15px] font-semibold text-ink-100"><Swatch id={p.provider} />{providerName(p.provider)}</p>
                    <p className="mt-0.5 truncate font-mono text-[11px] text-ink-400" title={p.models.join(', ')}>{p.models.join(', ') || 'default model'}</p>
                  </div>
                  <span className="chip shrink-0 px-2 py-0.5 text-[11px] text-ink-200" title={KIND[kind].note}>{KIND[kind].label}</span>
                </div>
                <div className="mt-3 grid grid-cols-3 gap-2 text-[11.5px] text-ink-400">
                  <div><p className="text-[18px] font-semibold tabular-nums text-ink-100">{usd(p.cost_usd)}</p>cost</div>
                  <div><p className="text-[18px] font-semibold tabular-nums text-ink-100">{num(p.input_tokens + p.output_tokens)}</p>tokens</div>
                  <div><p className="text-[18px] font-semibold tabular-nums text-ink-100">{p.calls}</p>calls · {p.generations} gen.</div>
                </div>
                <div className="mt-3"><DailyBars dates={summary.dates} series={[{ id: p.provider, daily: p.daily }]} metric={metric} height={90} compact max={sharedMax} /></div>
                <p className="mt-2 text-[11px] text-ink-400">{KIND[kind].note}{p.generations && p.cost_usd != null ? ` · avg ${usd(p.cost_usd / p.generations)} per generation` : ''}</p>
              </Panel>
            )
          })}
        </div>
      )}

      <Panel className="p-4">
        <PanelHeader icon={<Cpu />} title="Per generation" subtitle="Every job that used AI: plan, review, repair and modify calls with their tokens and cost" />
        {gens.length === 0 ? (
          <p className="mt-4 text-[13px] text-ink-400">No AI generations yet.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-[12.5px]">
              <thead className="text-ink-400">
                <tr className="[&>th]:px-2 [&>th]:py-2 [&>th]:font-medium"><th className="w-6" /><th>Asset</th><th>When</th><th>Providers</th><th className="text-right">Calls</th><th className="text-right">Tokens</th><th className="text-right">Cost</th></tr>
              </thead>
              <tbody>
                {gens.map((g) => {
                  const isOpen = open === g.id
                  const kinds = [...new Set(g.entries.map((e) => e.cost_kind))]
                  return (
                    <Fragment key={g.id}>
                      <tr onClick={() => setOpen(isOpen ? null : g.id)} className="cursor-pointer border-t border-white/[0.06] text-ink-200 hover:bg-white/[0.03] [&>td]:px-2 [&>td]:py-2">
                        <td className="text-ink-400">{isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}</td>
                        <td className="max-w-[320px]">
                          <p className="truncate font-medium text-ink-100">{g.asset_name || g.prompt}</p>
                          <p className="truncate text-[11px] text-ink-400">{g.kind} · {g.style} · {g.status}</p>
                        </td>
                        <td className="whitespace-nowrap text-ink-300">{new Date(g.created_at * 1000).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}</td>
                        <td><span className="flex flex-wrap gap-1.5">{g.providers.map((p) => <span key={p} className="inline-flex items-center gap-1 text-ink-300"><Swatch id={p} />{providerName(p)}</span>)}</span></td>
                        <td className="text-right tabular-nums">{g.calls}</td>
                        <td className="text-right tabular-nums">{num(g.input_tokens + g.output_tokens)}</td>
                        <td className="text-right tabular-nums">
                          <span className="font-medium text-ink-100">{usd(g.cost_usd)}</span>
                          <span className="block text-[10.5px] text-ink-400">{kinds.map((k) => KIND[k]?.label).join(' · ')}</span>
                        </td>
                      </tr>
                      {isOpen && (
                        <tr><td colSpan={7} className="pb-3">
                          <motion.div initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} className="panel-inset mx-2 p-2"><UsageCalls entries={g.entries} /></motion.div>
                        </td></tr>
                      )}
                    </Fragment>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      {other.length > 0 && (
        <Panel className="p-4">
          <PanelHeader icon={<Sparkles />} title="Other AI usage" subtitle="Calls outside generations: style analysis, knowledge proposals, connection tests" />
          <div className="mt-3"><UsageCalls entries={other} /></div>
        </Panel>
      )}
    </div>
  )
}
