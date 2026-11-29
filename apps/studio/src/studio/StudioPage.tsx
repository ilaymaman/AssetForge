import { AnimatePresence, motion } from 'motion/react'
import { Layers, Box, Sparkles, Star } from 'lucide-react'
import { Panel, PanelHeader } from '../components/ui'
import { fileUrl, useEngine, type Asset } from '../lib/engine'
import { CreateAsset } from './CreateAsset'
import { AssetSettings, QualityReview, StylePresets, WorkflowPanel } from './SidePanels'
import { Viewport } from './Viewport'

const STYLE_LABEL: Record<string, string> = { stylized: 'Stylized', lowpoly: 'Low Poly', studded: 'Studded', realistic: 'Realistic', simulator: 'Simulator' }

export function AssetCard({ a, i }: { a: Asset; i: number }) {
  const { selectedAsset, selectAsset, toggleFavorite } = useEngine()
  const active = selectedAsset?.id === a.id
  const score = a.report?.summary.technical_score
  return (
    <motion.div
      layout
      initial={{ opacity: 0, scale: 0.9, y: 10 }}
      animate={{ opacity: 1, scale: 1, y: 0 }}
      exit={{ opacity: 0, scale: 0.9 }}
      transition={{ delay: Math.min(i, 8) * 0.04, duration: 0.35 }}
      whileHover={{ y: -4 }}
      className={`group relative w-[168px] shrink-0 cursor-pointer overflow-hidden rounded-xl border transition-colors ${active ? 'border-forge-500 shadow-[0_0_24px_-8px_rgba(245,165,36,0.7)]' : 'border-white/[0.07] hover:border-white/15'}`}
      onClick={() => selectAsset(a.id)}
    >
      <div className="relative grid h-[112px] place-items-center bg-gradient-to-b from-ink-700 to-ink-850">
        <div className="absolute size-20 rounded-full bg-forge-500/10 opacity-0 blur-2xl transition-opacity group-hover:opacity-100" />
        {a.files.thumbnail ? (
          <img src={fileUrl(a.files.thumbnail)} alt="" className="relative h-[100px] w-[100px] object-contain transition-transform duration-500 group-hover:scale-110" />
        ) : (
          <Box size={40} className="text-ink-500" />
        )}
        <button
          aria-label={a.favorite ? 'Remove from favorites' : 'Add to favorites'}
          onClick={(e) => { e.stopPropagation(); toggleFavorite(a) }}
          className={`absolute right-2 top-2 grid size-7 place-items-center rounded-lg bg-black/40 backdrop-blur transition-opacity ${a.favorite ? 'text-forge-400' : 'text-ink-300 opacity-0 group-hover:opacity-100'}`}
        >
          <Star size={14} fill={a.favorite ? 'currentColor' : 'none'} />
        </button>
        {a.status && a.status !== 'draft' && (
          <span className={`absolute bottom-2 right-2 rounded-md px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide ${a.status === 'approved' ? 'bg-emerald-500/20 text-emerald-300' : 'bg-rose-500/20 text-rose-300'}`}>{a.status}</span>
        )}
        {a.current_version > 1 && <span className="absolute bottom-2 left-2 rounded-md bg-black/50 px-1.5 py-0.5 font-mono text-[10px] text-ink-300">v{a.current_version}</span>}
        {score != null && (
          <span className={`absolute left-2 top-2 rounded-md bg-black/50 px-1.5 py-0.5 font-mono text-[10.5px] ${score >= 90 ? 'text-emerald-300' : score >= 70 ? 'text-forge-300' : 'text-rose-300'}`} title="Technical score (measured)">
            {score}
          </span>
        )}
      </div>
      <div className="bg-ink-850/80 px-3 py-2">
        <p className="truncate text-[12.5px] font-medium text-ink-100" title={a.name}>{a.name}</p>
        <p className="mt-0.5 truncate text-[11px] text-ink-400">
          {a.variant ? `${a.variant} · ` : ''}{STYLE_LABEL[a.style] ?? a.style} · {a.report?.stats.triangles.toLocaleString() ?? '—'} tris
        </p>
      </div>
    </motion.div>
  )
}

export function AssetLibraryPanel({ delay = 0.28, filter }: { delay?: number; filter?: (a: Asset) => boolean }) {
  const { assets, status } = useEngine()
  const list = filter ? assets.filter(filter) : assets
  return (
    <Panel delay={delay} className="flex min-h-[200px] flex-col p-4">
      <PanelHeader
        icon={<Layers />}
        title="Asset Library"
        subtitle={assets.length ? `${assets.length} generated asset${assets.length === 1 ? '' : 's'}` : 'Your generated assets'}
      />
      {list.length ? (
        <div className="-mx-1 mt-3 flex gap-3 overflow-x-auto px-1 pb-1 pt-1">
          <AnimatePresence initial={false}>
            {list.map((a, i) => <AssetCard key={a.id} a={a} i={i} />)}
          </AnimatePresence>
        </div>
      ) : (
        <div className="flex flex-1 flex-col items-center justify-center pb-1 text-center">
          <motion.div animate={{ y: [0, -7, 0], rotate: [0, 4, 0] }} transition={{ duration: 5, repeat: Infinity, ease: 'easeInOut' }}>
            <Box size={54} strokeWidth={1.1} className="text-ink-300" />
          </motion.div>
          <p className="mt-2 text-[18px] font-semibold">{assets.length ? 'No matching assets' : 'No assets yet'}</p>
          <p className="mt-1 text-[14px] text-ink-300">
            {status === 'offline' ? 'Start the AssetForge Engine to load your library.' : 'Create your first asset to get started.'}
          </p>
          <motion.button
            whileHover={{ scale: 1.02 }}
            whileTap={{ scale: 0.98 }}
            onClick={() => document.querySelector<HTMLTextAreaElement>('textarea')?.focus()}
            className="btn-outline-forge focus-ring mt-3.5 flex h-10 items-center gap-2.5 px-12 text-[14.5px] font-medium"
          >
            <Sparkles size={17} /> Generate Your First Asset
          </motion.button>
        </div>
      )}
    </Panel>
  )
}

export function StudioPage() {
  return (
    <div className="grid gap-4 p-4 md:p-4
      grid-cols-1
      lg:grid-cols-[minmax(270px,310px)_1fr]
      2xl:h-full 2xl:min-h-[760px] 2xl:grid-rows-[minmax(0,1fr)_auto] 2xl:grid-cols-[minmax(280px,310px)_minmax(0,1fr)_minmax(380px,460px)]">
      {/* left column */}
      <div className="flex flex-col gap-4 2xl:min-h-0 2xl:overflow-y-auto">
        <CreateAsset />
        <WorkflowPanel />
      </div>

      {/* viewport */}
      <motion.div
        initial={{ opacity: 0, scale: 0.98 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ duration: 0.7, delay: 0.08, ease: [0.22, 1, 0.36, 1] }}
        className="order-first h-[52vh] min-h-[340px] lg:order-none lg:h-auto lg:min-h-[560px] 2xl:min-h-0"
      >
        <Viewport />
      </motion.div>

      {/* right column — moves below on smaller desktop widths */}
      <div className="grid gap-4 md:grid-cols-2 lg:col-span-2 lg:grid-cols-3 2xl:col-span-1 2xl:flex 2xl:min-h-0 2xl:flex-col 2xl:overflow-y-auto">
        <AssetSettings />
        <StylePresets />
        <QualityReview />
      </div>

      <div className="lg:col-span-2 2xl:col-span-3">
        <AssetLibraryPanel />
      </div>
    </div>
  )
}
