import { AnimatePresence, motion } from 'motion/react'
import {
  Home, Sparkles, Layers, Workflow, Bot, Brush, Settings, BookMarked, FileBox, Box, Gamepad2, Menu, X, Plus,
} from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { useApp, PROVIDERS, PROVIDER_LABEL, STYLES, EXPORT_TARGETS, type PageId, type StyleId } from '../lib/store'
import { api, useEngine, useEngineStatus } from '../lib/engine'
import { Dropdown, Tooltip, ease } from './ui'

export const NAV: { id: PageId; label: string; icon: typeof Home; key: string }[] = [
  { id: 'dashboard', label: 'Dashboard', icon: Home, key: '1' },
  { id: 'studio', label: 'Studio', icon: Sparkles, key: '2' },
  { id: 'library', label: 'Library', icon: Layers, key: '3' },
  { id: 'workflows', label: 'Workflows', icon: Workflow, key: '4' },
  { id: 'agents', label: 'Agents', icon: Bot, key: '5' },
  { id: 'styles', label: 'Styles', icon: Brush, key: '6' },
  { id: 'knowledge', label: 'Knowledge', icon: BookMarked, key: '7' },
  { id: 'settings', label: 'Settings', icon: Settings, key: '8' },
]

export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <motion.img
        src="/logo.svg"
        alt=""
        className="size-9 shrink-0 drop-shadow-[0_4px_14px_rgba(245,165,36,0.45)]"
        initial={{ rotate: -12, scale: 0.7, opacity: 0 }}
        animate={{ rotate: 0, scale: 1, opacity: 1 }}
        transition={{ type: 'spring', stiffness: 260, damping: 16 }}
      />
      {!compact && (
        <span className="whitespace-nowrap text-[21px] font-semibold tracking-[-0.02em]">
          AssetForge <span className="text-ink-200">AI</span>
        </span>
      )}
    </div>
  )
}

function EngineBadge() {
  const status = useEngineStatus()
  const map = {
    checking: { dot: 'bg-ink-400', text: 'Checking engine…' },
    online: { dot: 'bg-emerald-400 shadow-[0_0_10px_#34d399]', text: 'Engine online' },
    offline: { dot: 'bg-rose-400 shadow-[0_0_10px_#fb7185]', text: 'Engine offline' },
  }[status]
  return (
    <Tooltip label={status === 'offline' ? 'Start the AssetForge Engine on 127.0.0.1:8765' : map.text} side="bottom">
      <div className="chip flex h-10 items-center gap-2 px-3 text-[12.5px] text-ink-300">
        <span className="relative flex size-2">
          {status !== 'checking' && <span className={`absolute inset-0 animate-ping rounded-full opacity-60 ${map.dot}`} />}
          <span className={`relative size-2 rounded-full ${map.dot}`} />
        </span>
        <span className="hidden 2xl:inline">{map.text}</span>
      </div>
    </Tooltip>
  )
}

let customStyles: { id: string; name: string }[] = []
function StyleIcon({ id }: { id: StyleId }) {
  return <span className="text-ink-200">{STYLES.find((s) => s.id === id)?.label ?? customStyles.find((s) => s.id === id)?.name ?? 'Custom'}</span>
}

/** Provider / style / export-target pickers. Compact (icon-only below xl) in the top bar; stacked with labels in the mobile drawer. */
function GenerationSelectors({ compact = false, stacked = false }: { compact?: boolean; stacked?: boolean }) {
  const app = useApp()
  const { providers, status } = useEngine()
  const [, force] = useState(0)
  useEffect(() => {
    if (status !== 'online') return
    api<{ id: string; name: string; builtin: boolean }[]>('/styles').then((ss) => { customStyles = ss.filter((s) => !s.builtin); force((n) => n + 1) }).catch(() => {})
  }, [status, app.page])
  const providerLabel = (v: (typeof PROVIDERS)[number]) => {
    const info = providers.find((p) => p.id === v)
    const ready = v === 'rule-based' || info?.ready
    return <span className="flex items-center gap-2"><span className={`size-1.5 shrink-0 rounded-full ${ready ? 'bg-emerald-400' : 'bg-ink-500'}`} />{PROVIDER_LABEL[v]}</span>
  }
  const field = (label: string, node: ReactNode) => stacked ? <div className="space-y-1"><p className="text-[11px] uppercase tracking-wide text-ink-500">{label}</p>{node}</div> : node
  return (
    <>
      {field('Provider', <Dropdown label="Provider" icon={<Box />} value={app.provider} options={PROVIDERS} onChange={app.setProvider} renderOption={providerLabel} align={stacked ? 'left' : 'right'} compact={compact} up={stacked} className={stacked ? 'w-full' : 'xl:w-[236px] 2xl:w-[300px]'} />)}
      {field('Style', <Dropdown label="Style" icon={<Sparkles />} value={app.style} options={[...STYLES.map((s) => s.id), ...customStyles.map((s) => s.id)]} onChange={app.setStyle} renderOption={(v) => <StyleIcon id={v} />} align={stacked ? 'left' : 'right'} compact={compact} up={stacked} className={stacked ? 'w-full' : 'xl:w-[170px] 2xl:w-[218px]'} />)}
      {field('Export target', <Dropdown label="Export Target" icon={<Gamepad2 />} value={app.exportTarget} options={EXPORT_TARGETS} onChange={app.setExportTarget} align={stacked ? 'left' : 'right'} compact={compact} up={stacked} className={stacked ? 'w-full' : 'xl:w-[160px] 2xl:w-[270px]'} />)}
    </>
  )
}

export function TopBar({ onMenu }: { onMenu: () => void }) {
  const app = useApp()
  const [naming, setNaming] = useState(false)
  const [draft, setDraft] = useState('')
  return (
    <motion.header
      initial={{ opacity: 0, y: -12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, ease }}
      className="relative z-40 flex h-[70px] shrink-0 items-center gap-2 sm:gap-3 border-b border-white/[0.06] bg-ink-900/70 px-4 backdrop-blur-xl md:px-6"
    >
      <button aria-label="Open navigation" onClick={onMenu} className="chip grid size-10 place-items-center md:hidden">
        <Menu size={18} />
      </button>
      <div className="hidden md:block lg:w-[210px]"><Logo compact={false} /></div>
      <div className="shrink-0 md:hidden"><Logo compact /></div>
      <div className="hidden h-8 w-px bg-white/[0.08] lg:block" />

      {naming ? (
        <form
          className="flex w-[min(285px,40vw)] items-center"
          onSubmit={(e) => { e.preventDefault(); if (draft.trim()) app.addProject(draft.trim()); setNaming(false); setDraft('') }}
        >
          <input
            autoFocus
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onBlur={() => setNaming(false)}
            placeholder="New project name"
            className="panel-inset h-10 w-full px-3 text-[13.5px] outline-none focus:border-forge-500/60"
          />
        </form>
      ) : (
        <div className="flex items-center gap-1.5">
          <Dropdown
            className="w-[min(240px,40vw)] 2xl:w-[285px]"
            value={app.project}
            options={app.projects}
            onChange={app.setProject}
            icon={<FileBox />}
          />
          <Tooltip label="New project" side="bottom">
            <button onClick={() => setNaming(true)} aria-label="New project" className="chip hidden size-10 sm:grid place-items-center text-ink-300 hover:text-forge-400">
              <Plus size={16} />
            </button>
          </Tooltip>
        </div>
      )}

      <div className="ml-auto flex items-center gap-2 sm:gap-2.5">
        <div className="hidden items-center gap-2 md:flex xl:gap-2.5">
          <GenerationSelectors compact />
        </div>
        <EngineBadge />
        <motion.div whileHover={{ scale: 1.05 }} className="grid size-10 place-items-center rounded-full bg-gradient-to-br from-forge-400 to-forge-700 p-[2px]">
          <div className="grid size-full place-items-center rounded-full bg-ink-800 text-[13px] font-semibold text-forge-300">AF</div>
        </motion.div>
      </div>
    </motion.header>
  )
}

function NavList({ onPick }: { onPick?: () => void }) {
  const { page, setPage } = useApp()
  return (
    <nav className="flex flex-col gap-1.5">
      {NAV.map((n, i) => {
        const active = page === n.id
        const Icon = n.icon
        return (
          <motion.button
            key={n.id}
            initial={{ opacity: 0, x: -14 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.08 + i * 0.045, duration: 0.4, ease }}
            onClick={() => { setPage(n.id); onPick?.() }}
            title={`${n.label} (Ctrl+${n.key})`}
            className={`focus-ring group relative flex h-11 items-center gap-3.5 rounded-xl px-4 text-[14.5px] transition-colors ${active ? 'text-ink-100' : 'text-ink-300 hover:text-ink-100'}`}
          >
            {active && (
              <motion.span
                layoutId="nav-active"
                transition={{ type: 'spring', stiffness: 380, damping: 32 }}
                className="absolute inset-0 rounded-xl border border-forge-500/30 bg-gradient-to-r from-forge-600/45 via-forge-700/30 to-forge-700/10 shadow-[inset_0_1px_0_rgba(255,255,255,0.08),0_6px_20px_-8px_rgba(245,165,36,0.5)]"
              />
            )}
            {!active && <span className="absolute inset-0 rounded-xl bg-white/[0.04] opacity-0 transition-opacity group-hover:opacity-100" />}
            <Icon size={20} className={`relative transition-transform group-hover:scale-110 ${active ? 'text-forge-300' : ''}`} />
            <span className="relative lg:inline md:hidden">{n.label}</span>
          </motion.button>
        )
      })}
    </nav>
  )
}

export function Sidebar() {
  return (
    <aside className="relative hidden shrink-0 flex-col border-r border-white/[0.05] bg-gradient-to-b from-ink-900 to-ink-950 px-2.5 py-5 md:flex md:w-[76px] lg:w-[188px] lg:px-3">
      <NavList />
      <div className="mt-auto hidden rounded-xl border border-white/[0.06] bg-white/[0.02] p-3 text-[11.5px] leading-snug text-ink-400 lg:block">
        <p className="font-medium text-ink-300">Shortcuts</p>
        <p className="mt-1">Ctrl+1–8 switch pages</p>
        <p>Ctrl+Enter generate</p>
      </div>
      {/* warm ambient glow bottom-left like the concept */}
      <div className="pointer-events-none absolute -bottom-24 -left-24 size-72 rounded-full bg-forge-600/15 blur-3xl" />
    </aside>
  )
}

export function MobileNav({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm md:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose} />
          <motion.aside
            initial={{ x: '-100%' }}
            animate={{ x: 0 }}
            exit={{ x: '-100%' }}
            transition={{ duration: 0.35, ease }}
            className="fixed inset-y-0 left-0 z-50 flex w-[280px] flex-col gap-6 overflow-y-auto border-r border-white/10 bg-ink-900 p-4 md:hidden"
          >
            <div className="flex items-center justify-between">
              <Logo />
              <button aria-label="Close navigation" onClick={onClose} className="chip grid size-9 place-items-center"><X size={16} /></button>
            </div>
            <NavList onPick={onClose} />
            <div className="mt-auto space-y-3 border-t border-white/[0.06] pt-4">
              <GenerationSelectors stacked />
            </div>
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  )
}
