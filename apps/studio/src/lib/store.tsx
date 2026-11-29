import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'

export type PageId = 'dashboard' | 'studio' | 'library' | 'workflows' | 'agents' | 'styles' | 'knowledge' | 'settings'
export type StyleId = string  // built-in id or custom_xxxxxxxx
export type ExportTarget = 'Roblox' | 'Unity' | 'Unreal Engine' | 'Godot' | 'Blender'
export type Provider = 'claude-code' | 'antigravity' | 'codex' | 'openrouter' | 'ollama' | 'gemini' | 'rule-based'
export type QualityMode = 'Fast' | 'Standard' | 'High Quality'

export const STYLES: { id: StyleId; label: string }[] = [
  { id: 'stylized', label: 'Stylized' },
  { id: 'lowpoly', label: 'Low Poly' },
  { id: 'studded', label: 'Studded' },
  { id: 'realistic', label: 'Realistic' },
  { id: 'simulator', label: 'Simulator' },
  { id: 'cartoon', label: 'Cartoon' },
  { id: 'stylized_realism', label: 'Stylized Realism' },
  { id: 'scifi', label: 'Sci-Fi' },
  { id: 'handpainted', label: 'Hand-Painted' },
  { id: 'voxel', label: 'Voxel' },
]
export const FEATURED_STYLES = STYLES.slice(0, 5)
export const EXPORT_TARGETS: ExportTarget[] = ['Roblox', 'Unity', 'Unreal Engine', 'Godot', 'Blender']
export const PROVIDERS: Provider[] = ['claude-code', 'antigravity', 'codex', 'openrouter', 'ollama', 'gemini', 'rule-based']
export const PROVIDER_LABEL: Record<Provider, string> = {
  'claude-code': 'Claude Code CLI', antigravity: 'Antigravity (Gemini)', codex: 'OpenAI Codex CLI', openrouter: 'OpenRouter',
  ollama: 'Ollama (local)', gemini: 'Gemini CLI (legacy)', 'rule-based': 'Rule-based (offline)',
}

export interface Reference { id: string; name: string; url: string }

interface Settings {
  triangles: string
  materials: string
  size: string
  quality: QualityMode
}

interface AppState {
  page: PageId
  setPage: (p: PageId) => void
  project: string
  setProject: (p: string) => void
  projects: string[]
  addProject: (p: string) => void
  provider: Provider
  setProvider: (p: Provider) => void
  style: StyleId
  setStyle: (s: StyleId) => void
  exportTarget: ExportTarget
  setExportTarget: (t: ExportTarget) => void
  prompt: string
  setPrompt: (p: string) => void
  references: Reference[]
  addReferences: (files: File[]) => void
  removeReference: (id: string) => void
  settings: Settings
  setSettings: (s: Partial<Settings>) => void
}

const Ctx = createContext<AppState | null>(null)
const KEY = 'assetforge.studio.v1'

function load<T>(fallback: T): T {
  try {
    const raw = localStorage.getItem(KEY)
    return raw ? { ...fallback, ...JSON.parse(raw) } : fallback
  } catch {
    return fallback
  }
}

export function AppProvider({ children }: { children: ReactNode }) {
  const initial = load({
    page: 'studio' as PageId,
    project: 'Untitled Project',
    projects: ['Untitled Project'],
    provider: 'claude-code' as Provider,
    style: 'stylized' as StyleId,
    exportTarget: 'Roblox' as ExportTarget,
    settings: { triangles: 'Auto', materials: 'Auto', size: 'Auto', quality: 'Standard' as QualityMode },
  })
  const [page, setPage] = useState(initial.page)
  const [project, setProject] = useState(initial.project)
  const [projects, setProjects] = useState(initial.projects)
  const [provider, setProvider] = useState<Provider>(PROVIDERS.includes(initial.provider) ? initial.provider : 'claude-code')
  const [style, setStyle] = useState(initial.style)
  const [exportTarget, setExportTarget] = useState(initial.exportTarget)
  const [settings, setSettingsState] = useState(initial.settings)
  const [prompt, setPrompt] = useState('')
  const [references, setReferences] = useState<Reference[]>([])

  useEffect(() => {
    try {
      localStorage.setItem(KEY, JSON.stringify({ page, project, projects, provider, style, exportTarget, settings }))
    } catch { /* storage unavailable */ }
  }, [page, project, projects, provider, style, exportTarget, settings])

  const value = useMemo<AppState>(() => ({
    page, setPage, project, setProject, projects,
    addProject: (p) => { setProjects((ps) => (ps.includes(p) ? ps : [...ps, p])); setProject(p) },
    provider, setProvider, style, setStyle, exportTarget, setExportTarget,
    prompt, setPrompt, references,
    addReferences: (files) =>
      setReferences((rs) => [
        ...rs,
        ...files.filter((f) => f.type.startsWith('image/')).map((f) => ({ id: crypto.randomUUID(), name: f.name, url: URL.createObjectURL(f) })),
      ]),
    removeReference: (id) => setReferences((rs) => {
      const r = rs.find((x) => x.id === id)
      if (r) URL.revokeObjectURL(r.url)
      return rs.filter((x) => x.id !== id)
    }),
    settings,
    setSettings: (s) => setSettingsState((prev) => ({ ...prev, ...s })),
  }), [page, project, projects, provider, style, exportTarget, prompt, references, settings])

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useApp() {
  const v = useContext(Ctx)
  if (!v) throw new Error('useApp must be used inside AppProvider')
  return v
}
