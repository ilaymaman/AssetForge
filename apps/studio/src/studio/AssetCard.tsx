import { motion } from 'motion/react'
import { Box, Star } from 'lucide-react'
import { fileUrl, useEngine, type Asset } from '../lib/engine'
import { STYLES } from '../lib/store'

const STYLE_LABEL: Record<string, string> = Object.fromEntries(STYLES.map((s) => [s.id, s.label]))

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
