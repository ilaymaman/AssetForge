import { AnimatePresence, motion } from 'motion/react'
import { Workflow, SlidersHorizontal, Triangle, Layers, Move3d, Gamepad2, Sparkles, ShieldCheck, Check, Minus, X, Loader2, AlertTriangle } from 'lucide-react'
import { Dropdown, Panel, PanelHeader, toast } from '../components/ui'
import { useEngine, type StageState } from '../lib/engine'
import { EXPORT_TARGETS, FEATURED_STYLES, STYLES, useApp } from '../lib/store'
import { StyleThumb } from './StyleThumbs'

const STAGES: { label: string; keys: string[] }[] = [
  { label: 'Plan', keys: ['plan'] },
  { label: 'Concept', keys: ['concept'] },
  { label: 'Model', keys: ['model'] },
  { label: 'Texture', keys: ['texture'] },
  { label: 'QA', keys: ['qa'] },
  { label: 'Export', keys: ['render', 'export'] },
  { label: 'Review', keys: ['review'] },
]

function combine(states: StageState[]): StageState {
  if (states.some((s) => s === 'failed')) return 'failed'
  if (states.some((s) => s === 'canceled')) return 'canceled'
  if (states.some((s) => s === 'running')) return 'running'
  if (states.every((s) => s === 'skipped')) return 'skipped'
  if (states.every((s) => s === 'done' || s === 'skipped')) return 'done'
  if (states.some((s) => s === 'done')) return 'running'
  return 'pending'
}

const LABEL: Record<StageState, string> = { pending: 'Waiting', running: 'Running', done: 'Done', skipped: 'Skipped', failed: 'Failed', canceled: 'Canceled' }

function StageDot({ state }: { state: StageState | 'idle' }) {
  const base = 'relative z-10 grid size-[21px] place-items-center rounded-full border-2 bg-ink-850 transition-all duration-300'
  if (state === 'running') return <span className={`${base} animate-pulse-ring border-forge-500`}><Loader2 size={11} className="animate-spin text-forge-400" /></span>
  if (state === 'done') return <motion.span initial={{ scale: 0.4 }} animate={{ scale: 1 }} className={`${base} border-forge-500 !bg-forge-500 text-ink-950`}><Check size={12} strokeWidth={3.5} /></motion.span>
  if (state === 'failed') return <span className={`${base} border-rose-400 text-rose-400`}><X size={11} strokeWidth={3} /></span>
  if (state === 'skipped' || state === 'canceled') return <span className={`${base} border-ink-500 text-ink-400`}><Minus size={11} strokeWidth={3} /></span>
  return <span className={`${base} border-ink-500`} />
}

export function WorkflowPanel() {
  const { activeJob: job, logs } = useEngine()
  const last = job ? [...logs].reverse().find((l) => l.job_id === job.id) : undefined
  const engine = useEngine()
  const ended = job && (job.status === 'failed' || job.status === 'canceled')
  const line = ended ? job.error : last?.message
  return (
    <Panel delay={0.12} className="p-4">
      <PanelHeader icon={<Workflow />} title="Workflow" subtitle={job ? `Job ${job.id} · ${job.status}` : 'Asset production pipeline'} />
      <ol className="relative mt-3 space-y-0.5">
        <span className="absolute bottom-4 left-[10px] top-4 w-px bg-gradient-to-b from-forge-500/60 via-white/10 to-white/10" />
        {STAGES.map((s, i) => {
          const state: StageState | 'idle' = job ? combine(s.keys.map((k) => job.stages[k] ?? 'pending')) : 'idle'
          const tone = state === 'running' ? 'text-forge-300' : state === 'failed' ? 'text-rose-300' : 'text-ink-400'
          return (
            <motion.li
              key={s.label}
              initial={{ opacity: 0, x: -8 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: 0.25 + i * 0.06 }}
              className="flex h-[29px] items-center gap-3"
              title={s.label === 'Concept' && state === 'skipped' ? 'Skipped: no image generation provider is configured yet' : undefined}
            >
              <StageDot state={state} />
              <span className={`flex-1 text-[14px] ${state === 'running' || state === 'done' ? 'text-ink-100' : 'text-ink-200'}`}>{s.label}</span>
              <span className={`text-[11.5px] ${tone}`}>{state === 'idle' ? 'Ready' : LABEL[state]}</span>
            </motion.li>
          )
        })}
      </ol>
      <AnimatePresence mode="wait">
        {line && (
          <motion.p
            key={line}
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            className={`mt-2.5 flex gap-1.5 rounded-lg border border-white/[0.05] bg-black/25 px-2.5 py-1.5 font-mono text-[10.5px] leading-snug ${job?.status === 'failed' ? 'text-rose-300' : 'text-ink-300'}`}
          >
            {job?.status === 'failed' && <AlertTriangle size={12} className="mt-px shrink-0" />}
            <span className="line-clamp-2">{line}</span>
          </motion.p>
        )}
      </AnimatePresence>
      {ended && job && (
        <button onClick={() => engine.retry(job.id).catch((e) => toast({ title: 'Could not retry', body: String(e?.message ?? e), tone: 'warn' }))}
          className="chip mt-2 h-8 w-full text-[12.5px] text-forge-200">Retry this job</button>
      )}
    </Panel>
  )
}

function SettingTile({ icon, label, value, options, onChange }: { icon: React.ReactNode; label: string; value: string; options: readonly string[]; onChange: (v: string) => void }) {
  const next = () => onChange(options[(options.indexOf(value) + 1) % options.length])
  return (
    <motion.button whileHover={{ y: -2 }} whileTap={{ scale: 0.98 }} onClick={next} title={`Click to cycle: ${options.join(' / ')}`} className="chip focus-ring flex h-[54px] items-center gap-3 px-3.5 text-left">
      <span className="text-ink-200 [&_svg]:size-5">{icon}</span>
      <span className="min-w-0">
        <span className="block text-[11.5px] text-ink-300">{label}</span>
        <motion.span key={value} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} className="block truncate text-[14px] text-ink-100">{value}</motion.span>
      </span>
    </motion.button>
  )
}

export function AssetSettings() {
  const app = useApp()
  const { settings, setSettings } = app
  return (
    <Panel delay={0.1} className="p-4">
      <PanelHeader icon={<SlidersHorizontal />} title="Asset Settings" subtitle="Configure and prepare for export." />
      <div className="mt-4 grid grid-cols-2 gap-2.5">
        <SettingTile icon={<Triangle />} label="Triangles" value={settings.triangles} options={['Auto', '2,000', '5,000', '10,000', '20,000']} onChange={(v) => setSettings({ triangles: v })} />
        <SettingTile icon={<Layers />} label="Materials" value={settings.materials} options={['Auto', '1', '2', '4', '8']} onChange={(v) => setSettings({ materials: v })} />
        <SettingTile icon={<Move3d />} label="Size (XYZ)" value={settings.size} options={['Auto', '1×1×1', '2×2×2', '4×4×4', 'R15 Tool']} onChange={(v) => setSettings({ size: v })} />
        <div className="relative">
          <span className="pointer-events-none absolute left-[46px] top-[9px] z-10 text-[11.5px] text-ink-300">Export Target</span>
          <Dropdown
            value={app.exportTarget}
            options={EXPORT_TARGETS}
            onChange={app.setExportTarget}
            icon={<Gamepad2 />}
            align="right"
            className="[&>button]:h-[54px] [&>button]:items-end [&>button]:pb-2"
          />
        </div>
      </div>
    </Panel>
  )
}

export function StylePresets() {
  const { style, setStyle, setPage } = useApp()
  const shown = FEATURED_STYLES.some((s) => s.id === style) ? FEATURED_STYLES : [...FEATURED_STYLES.slice(0, 4), STYLES.find((s) => s.id === style) ?? { id: style, label: 'Custom' }]
  return (
    <Panel delay={0.16} className="p-4">
      <PanelHeader icon={<Sparkles />} title="Style Presets" subtitle="Choose a visual style for your asset."
        right={<button onClick={() => setPage('styles')} className="text-[11.5px] text-forge-300 hover:underline">All {STYLES.length}+ styles →</button>} />
      <div className="mt-4 grid grid-cols-5 gap-2">
        {shown.map((s, i) => {
          const active = s.id === style
          return (
            <motion.button
              key={s.id}
              onClick={() => setStyle(s.id)}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.3 + i * 0.05 }}
              whileHover={{ y: -3 }}
              whileTap={{ scale: 0.96 }}
              className={`focus-ring group relative flex aspect-[0.86] flex-col items-center justify-center gap-1.5 rounded-xl border transition-colors duration-300 ${active ? 'border-forge-500 bg-gradient-to-b from-forge-500/15 to-forge-500/[0.03] shadow-[0_0_22px_-6px_rgba(245,165,36,0.6)]' : 'chip'}`}
            >
              {active && (
                <motion.span layoutId="style-check" transition={{ type: 'spring', stiffness: 400, damping: 26 }} className="absolute -right-1.5 -top-1.5 grid size-6 place-items-center rounded-full bg-gradient-to-b from-forge-400 to-forge-600 text-ink-950 shadow-lg">
                  <Check size={14} strokeWidth={3} />
                </motion.span>
              )}
              <span className="transition-transform duration-300 group-hover:-translate-y-0.5 group-hover:scale-110"><StyleThumb id={s.id} /></span>
              <span className={`text-[12px] sm:text-[13px] ${active ? 'text-ink-100' : 'text-ink-200'}`}>{s.label}</span>
            </motion.button>
          )
        })}
      </div>
    </Panel>
  )
}

const GROUPS = [
  { key: 'topology', label: 'Topology' },
  { key: 'uvs', label: 'UVs' },
  { key: 'materials', label: 'Materials' },
  { key: 'target', label: 'Ready' },
] as const

const ARC = 'M14 70a46 46 0 0 1 92 0'

export function QualityReview() {
  const { exportTarget } = useApp()
  const { selectedAsset } = useEngine()
  const report = selectedAsset?.report
  const score = report?.summary.technical_score
  const target = selectedAsset?.export_target ?? exportTarget
  const color = score == null ? '' : score >= 90 ? '#34d399' : score >= 70 ? '#f5a524' : '#fb7185'
  return (
    <Panel delay={0.22} className="p-4">
      <PanelHeader icon={<ShieldCheck />} title="Quality Review" subtitle={report ? `Measured technical checks · ${target}` : `Game-ready check for ${target}.`} />
      <div className="mt-3 flex items-center gap-3">
        <div className="relative grid w-[44%] shrink-0 place-items-center" title={report ? 'Technical score = (passed + 0.5 × warnings) ÷ total checks. Measured from the mesh, not AI-estimated.' : undefined}>
          <svg viewBox="0 0 120 80" className="w-full max-w-[170px]">
            <path d={ARC} fill="none" stroke="#2d2e36" strokeWidth="11" strokeLinecap="round" />
            {score != null && (
              <motion.path
                key={selectedAsset!.id}
                d={ARC}
                fill="none"
                stroke={color}
                strokeWidth="11"
                strokeLinecap="round"
                style={{ filter: `drop-shadow(0 0 6px ${color}88)` }}
                initial={{ pathLength: 0 }}
                animate={{ pathLength: score / 100 }}
                transition={{ duration: 1.2, ease: 'easeOut' }}
              />
            )}
          </svg>
          <div className="absolute inset-x-0 top-[40%] text-center">
            {score != null ? (
              <motion.p key={selectedAsset!.id} initial={{ opacity: 0, scale: 0.8 }} animate={{ opacity: 1, scale: 1 }} className="text-[24px] font-semibold leading-none tracking-tight">{score}</motion.p>
            ) : (
              <Minus className="mx-auto text-ink-100" size={22} strokeWidth={3} />
            )}
            <p className="mt-1 text-[12px] text-ink-300">{report ? `${report.summary.passed}/${report.summary.total} passed` : 'Not Run'}</p>
          </div>
        </div>
        <ul className="panel-inset flex-1 divide-y divide-white/[0.05]">
          {GROUPS.map((g, i) => {
            const st = report?.summary.groups[g.key]
            const details = report?.checks
              .filter((c) => c.group === g.key)
              .map((c) => `${c.status === 'pass' ? '✓' : c.status === 'warn' ? '!' : '✗'} ${c.label}: ${c.detail}`)
              .join('\n')
            return (
              <motion.li
                key={g.key}
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                transition={{ delay: 0.5 + i * 0.07 }}
                title={details}
                className="flex h-[31px] cursor-default items-center gap-2.5 px-3 text-[13px]"
              >
                {st === 'pass' ? <span className="grid size-4 place-items-center rounded-full bg-emerald-400 text-ink-950"><Check size={11} strokeWidth={3.5} /></span>
                  : st === 'warn' ? <span className="grid size-4 place-items-center rounded-full bg-forge-500 text-[10px] font-bold text-ink-950">!</span>
                  : st === 'fail' ? <span className="grid size-4 place-items-center rounded-full bg-rose-400 text-ink-950"><X size={11} strokeWidth={3.5} /></span>
                  : <span className="size-4 rounded-full border-2 border-ink-400" />}
                <span className="flex-1 truncate text-ink-100">{g.key === 'target' ? `${target} Ready` : g.label}</span>
                {st ? (
                  <span className={`text-[11px] ${st === 'pass' ? 'text-emerald-300' : st === 'warn' ? 'text-forge-300' : 'text-rose-300'}`}>{st === 'pass' ? 'Pass' : st === 'warn' ? 'Warn' : 'Fail'}</span>
                ) : (
                  <span className="h-px w-3 bg-ink-300" />
                )}
              </motion.li>
            )
          })}
        </ul>
      </div>
      {selectedAsset?.review && (
        <p className={`mt-2 truncate rounded-md border px-2.5 py-1.5 text-[11.5px] ${selectedAsset.review.verdict === 'pass' ? 'border-emerald-400/25 text-emerald-300' : 'border-forge-500/30 text-forge-300'}`}
          title={selectedAsset.review.summary}>
          AI review · {selectedAsset.review.verdict === 'pass' ? 'passed' : 'needs repair'} · {selectedAsset.review.estimate_avg}/10 est. — {selectedAsset.review.summary}
        </p>
      )}
    </Panel>
  )
}
