import { AnimatePresence, MotionConfig, motion } from 'motion/react'
import { Suspense, lazy, useEffect, useState, type ComponentType } from 'react'
import { MobileNav, NAV, Sidebar, TopBar } from './components/Shell'
import { Toaster } from './components/ui'
import { UpdateNotifier } from './components/Updates'
import { EngineProvider } from './lib/engine'
import { AppProvider, useApp, type PageId } from './lib/store'
import { DashboardPage, LibraryPage, SettingsPage } from './pages/Pages'
import { RobloxApprovals } from './components/Roblox'
import { SetupScreen } from './components/SetupScreen'

// Heavy pages (Three.js viewport, React Flow) are code-split and prefetched when the browser is idle.
const loaders = {
  studio: () => import('./studio/StudioPage').then((m) => ({ default: m.StudioPage })),
  workflows: () => import('./pages/WorkflowsPage').then((m) => ({ default: m.WorkflowsPage })),
  agents: () => import('./pages/AgentsPage').then((m) => ({ default: m.AgentsPage })),
  styles: () => import('./pages/StylesPage').then((m) => ({ default: m.StylesPage })),
  knowledge: () => import('./pages/KnowledgePage').then((m) => ({ default: m.KnowledgePage })),
}
const StudioPage = lazy(loaders.studio)
const WorkflowsPage = lazy(loaders.workflows)
const AgentsPage = lazy(loaders.agents)
const StylesPage = lazy(loaders.styles)
const KnowledgePage = lazy(loaders.knowledge)
const prefetch = () => Object.values(loaders).forEach((l) => l().catch(() => {}))
if (typeof window !== 'undefined') {
  const ric = (window as unknown as { requestIdleCallback?: (cb: () => void) => void }).requestIdleCallback
  if (ric) ric(prefetch)
  else setTimeout(prefetch, 1500)
}

const PAGES: Record<PageId, ComponentType> = {
  dashboard: DashboardPage,
  studio: StudioPage,
  library: LibraryPage,
  workflows: WorkflowsPage,
  agents: AgentsPage,
  styles: StylesPage,
  knowledge: KnowledgePage,
  settings: SettingsPage,
}

function Layout() {
  const { page, setPage } = useApp()
  const [menu, setMenu] = useState(false)
  const Page = PAGES[page]

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey)) return
      const n = NAV.find((x) => x.key === e.key)
      if (n) { e.preventDefault(); setPage(n.id) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [setPage])

  return (
    <div className="relative flex h-full flex-col overflow-hidden">
      {/* ambient background glows */}
      <div className="pointer-events-none fixed -left-40 bottom-[-10rem] size-[34rem] animate-drift rounded-full bg-forge-600/[0.09] blur-[110px]" />
      <div className="pointer-events-none fixed right-[-12rem] top-[-14rem] size-[30rem] rounded-full bg-indigo-500/[0.05] blur-[120px]" />

      <TopBar onMenu={() => setMenu(true)} />
      <MobileNav open={menu} onClose={() => setMenu(false)} />
      <div className="flex min-h-0 flex-1">
        <Sidebar />
        <main className="relative min-w-0 flex-1 overflow-y-auto">
          <AnimatePresence mode="wait">
            <motion.div
              key={page}
              className="h-full"
              initial={{ opacity: 0, y: 10, filter: 'blur(4px)' }}
              animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
              exit={{ opacity: 0, y: -6, filter: 'blur(4px)' }}
              transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
            >
              <Suspense fallback={<div className="grid h-full place-items-center text-[13px] text-ink-500" role="status">Loading…</div>}>
                <Page />
              </Suspense>
            </motion.div>
          </AnimatePresence>
        </main>
      </div>
      <Toaster />
      <UpdateNotifier />
      <RobloxApprovals />
      <SetupScreen />
    </div>
  )
}

export default function App() {
  return (
    <MotionConfig reducedMotion="user">
    <AppProvider>
      <EngineProvider>
        <Layout />
      </EngineProvider>
    </AppProvider>
    </MotionConfig>
  )
}
