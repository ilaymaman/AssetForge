import { AnimatePresence, motion } from 'motion/react'
import { Layers, Box, Sparkles } from 'lucide-react'
import { Panel, PanelHeader } from '../components/ui'
import { useEngine, type Asset } from '../lib/engine'
import { CreateAsset } from './CreateAsset'
import { AssetSettings, QualityReview, StylePresets, WorkflowPanel } from './SidePanels'
import { Viewport } from './Viewport'
import { AssetCard } from './AssetCard'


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
