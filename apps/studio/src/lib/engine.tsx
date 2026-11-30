import { toast } from '../components/ui'
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'

/** Local AssetForge Engine (FastAPI). Bound to localhost only. */
interface DesktopBridge {
  desktop: true
  engineUrl: string | null
  token: string | null
  version: string | null
  engineLog: () => Promise<string[]>
  openDataFolder: () => Promise<boolean>
  restartEngine: () => Promise<boolean>
  runtime?: () => Promise<RuntimeState | null>
  setupRuntime?: () => Promise<boolean>
  recheckRuntime?: () => Promise<RuntimeState | null>
  openPythonDownload?: () => Promise<boolean>
  updateStatus?: () => Promise<UpdateState | null>
  checkForUpdates?: () => Promise<boolean>
  installUpdate?: () => Promise<boolean>
}
export interface UpdateState {
  status: 'disabled' | 'idle' | 'checking' | 'downloading' | 'none' | 'ready' | 'error'
  version: string | null; percent: number; error: string | null; checkedAt: number | null; current: string
}
export interface RuntimeState {
  phase: 'checking' | 'needs-python' | 'needs-setup' | 'installing' | 'starting' | 'ready' | 'crashed' | 'error'
  python: string | null; pythonVersion: string | null; log: string[]; error: string | null
}
/** Present only inside the Electron app (preload bridge); the browser dev build runs without it. */
export const desktop: DesktopBridge | undefined = (window as unknown as { assetforge?: DesktopBridge }).assetforge
export const ENGINE_URL = desktop?.engineUrl ?? (import.meta.env.VITE_ENGINE_URL as string | undefined) ?? 'http://127.0.0.1:8765'
const TOKEN = desktop?.token ?? null
const withToken = (url: string) => (TOKEN ? url + (url.includes('?') ? '&' : '?') + 't=' + TOKEN : url)
const WS_URL = withToken(ENGINE_URL.replace(/^http/, 'ws') + '/ws')

export type EngineStatus = 'checking' | 'online' | 'offline'
export type StageState = 'pending' | 'running' | 'done' | 'skipped' | 'failed' | 'canceled'
export type JobStatus = 'queued' | 'running' | 'waiting' | 'succeeded' | 'failed' | 'canceled'

export interface Job {
  id: string
  project: string
  prompt: string
  style: string
  export_target: string
  status: JobStatus
  provider?: string
  stage: string | null
  stages: Record<string, StageState>
  error: string | null
  asset_id: string | null
  spec: { category: string; name: string } | null
  created_at: number
}
export interface Check { id: string; label: string; group: 'topology' | 'uvs' | 'materials' | 'target'; status: 'pass' | 'warn' | 'fail'; detail: string }
export interface Report {
  blender_version: string
  stats: { triangles: number; vertices: number; faces: number; materials: number; dimensions: [number, number, number] }
  checks: Check[]
  summary: { groups: Record<string, 'pass' | 'warn' | 'fail'>; passed: number; warnings: number; failed: number; total: number; technical_score: number }
  files: Record<string, string>
  total_s: number
  lods?: { level: number; ratio: number; triangles: number; file: string }[]
  textures?: { resolution: number; samples: number; device: string; timings_s: Record<string, number> } | null
  renders?: { engine: string; size: number } | null
}
export interface Asset {
  id: string
  project: string
  name: string
  category: string
  style: string
  prompt: string
  export_target: string
  current_version: number
  favorite: boolean
  created_at: number
  report: Report | null
  files: Record<string, string>
  maps?: Record<string, string>
  renders?: Record<string, string>
  status?: 'draft' | 'approved' | 'rejected'
  feedback?: string | null
  tags?: string[]
  collection?: string | null
  parent_id?: string | null
  variant?: string | null
  review?: Review | null
  version_kind?: string | null
  change_summary?: string | null
}
export interface ReviewIssue { severity: 'low' | 'medium' | 'high'; area: string; observation: string; fix: string }
export interface Review {
  provider: string
  verdict: 'pass' | 'needs_repair'
  summary: string
  scores: Record<string, number>
  estimate_avg: number
  issues: ReviewIssue[]
  seconds: number
}
export interface AssetVersion {
  version: number
  job_id: string | null
  created_at: number
  kind: string
  change_summary: string | null
  review: Review | null
  triangles: number
  technical_score: number
  geometry_hash: string | null
  thumbnail: string
  glb: string
}
export interface AssetDetail extends Asset {
  versions: AssetVersion[]
  children: { id: string; name: string; variant: string | null }[]
}
export interface LogLine { job_id: string; ts: number; level: string; message: string }
export interface SystemInfo {
  engine: { version: string; schema: number; data_dir: string }
  blender: { installs: { path: string; version: string }[]; selected: { path: string; version: string } | null }
  providers: { id: string; name: string; kind: string; installed: boolean; version: string | null; status: string; setup: string; capabilities: string[] }[]
  cpu_count: number
  disk_free_gb: number
}

export interface ProviderInfo {
  id: string; name: string; kind: string; capabilities: string[]; installed: boolean; version: string | null; setup: string
  needs_key: boolean; has_key: boolean; needs_model: boolean; model: string | null; model_hint: string; base_url: string | null
  ready: boolean; problems: string[]; tested: string
}

export class EngineError extends Error {
  constructor(message: string, public status = 0) { super(message) }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(ENGINE_URL + path, { ...init, headers: { 'Content-Type': 'application/json', ...(TOKEN ? { 'X-AssetForge-Token': TOKEN } : {}), ...init?.headers } })
  } catch {
    throw new EngineError('AssetForge Engine is offline. Start it on 127.0.0.1:8765.', 0)
  }
  if (!res.ok) {
    let detail = res.statusText
    try {
      const body = await res.json()
      detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch { /* not json */ }
    throw new EngineError(detail, res.status)
  }
  return res.json() as Promise<T>
}

export const fileUrl = (p?: string) => (p ? withToken(ENGINE_URL + p) : undefined)

interface EngineState {
  status: EngineStatus
  jobs: Job[]
  assets: Asset[]
  logs: LogLine[]
  activeJob: Job | null
  selectedAsset: Asset | null
  selectAsset: (id: string | null) => void
  submit: (body: { references?: string[]; prompt: string; style: string; export_target: string; project: string; provider: string; quality: string; triangles?: number; materials?: number; size?: [number, number, number] }) => Promise<Job>
  cancel: (id: string) => Promise<void>
  retry: (id: string) => Promise<void>
  toggleFavorite: (a: Asset) => Promise<void>
  patchAsset: (id: string, body: Partial<Pick<Asset, 'status' | 'feedback' | 'tags' | 'collection' | 'name'>>) => Promise<void>
  modify: (id: string, instruction: string, provider: string, quality: string) => Promise<Job>
  reskin: (id: string, variants: string[], quality: string) => Promise<Job[]>
  restore: (id: string, version: number) => Promise<void>
  duplicate: (id: string) => Promise<void>
  remove: (id: string) => Promise<void>
  refresh: () => Promise<void>
  assetRev: number
  providers: ProviderInfo[]
  refreshProviders: () => Promise<void>
}

const Ctx = createContext<EngineState | null>(null)

export function EngineProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<EngineStatus>('checking')
  const [jobs, setJobs] = useState<Job[]>([])
  const [assets, setAssets] = useState<Asset[]>([])
  const [assetRev, setAssetRev] = useState(0)
  const [providers, setProviders] = useState<ProviderInfo[]>([])
  const refreshProviders = useCallback(async () => { setProviders(await api<ProviderInfo[]>('/providers')) }, [])
  const [logs, setLogs] = useState<LogLine[]>([])
  const [activeId, setActiveId] = useState<string | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const wsRef = useRef<WebSocket | null>(null)
  const activeRef = useRef<string | null>(null)
  useEffect(() => { activeRef.current = activeId }, [activeId])

  const refresh = useCallback(async () => {
    const [j, a] = await Promise.all([api<Job[]>('/jobs?limit=50'), api<Asset[]>('/assets')])
    setJobs(j)
    setAssets(a)
    setSelectedId((cur) => cur ?? a[0]?.id ?? null)
  }, [])

  // WebSocket with reconnect; connection state is the online/offline signal.
  useEffect(() => {
    let alive = true
    let retry: ReturnType<typeof setTimeout>
    let delay = 1000
    const connect = () => {
      const ws = new WebSocket(WS_URL)
      wsRef.current = ws
      ws.onopen = () => {
        delay = 1000
        setStatus('online')
        refresh().catch(() => {})
        refreshProviders().catch(() => {})
      }
      ws.onmessage = (ev) => {
        const e = JSON.parse(ev.data)
        if (e.type === 'job') {
          if (e.job.id === activeRef.current && (e.job.status === 'failed' || e.job.status === 'canceled')) {
            toast({ title: e.job.status === 'failed' ? 'Generation failed' : 'Generation canceled', body: e.job.error ?? undefined, tone: 'warn' })
          }
          setJobs((js) => [e.job, ...js.filter((x) => x.id !== e.job.id)].sort((a, b) => b.created_at - a.created_at))
        } else if (e.type === 'log') {
          setLogs((ls) => [...ls.slice(-199), e])
        } else if (e.type === 'asset') {
          api<Asset>(`/assets/${e.asset_id}`).then((a) => {
            setAssets((as) => {
              const exists = as.some((x) => x.id === a.id)
              if (!exists) setSelectedId(a.id)
              return exists ? as.map((x) => (x.id === a.id ? a : x)) : [a, ...as]
            })
            setAssetRev((r) => r + 1)
          }).catch(() => {})
        } else if (e.type === 'roblox') {
          window.dispatchEvent(new CustomEvent('assetforge:roblox', { detail: e }))
        } else if (e.type === 'asset_deleted') {
          setAssets((as) => as.filter((x) => x.id !== e.asset_id))
          setSelectedId((cur) => (cur === e.asset_id ? null : cur))
        }
      }
      ws.onclose = () => {
        if (!alive) return
        setStatus('offline')
        retry = setTimeout(connect, delay)
        delay = Math.min(delay * 1.6, 8000)
      }
      ws.onerror = () => ws.close()
    }
    connect()
    return () => { alive = false; clearTimeout(retry); wsRef.current?.close() }
  }, [refresh, refreshProviders])

  const value = useMemo<EngineState>(() => {
    const activeJob = jobs.find((j) => j.id === activeId) ?? null
    return {
      status, jobs, assets, logs, activeJob,
      selectedAsset: assets.find((a) => a.id === selectedId) ?? null,
      selectAsset: setSelectedId,
      submit: async (body) => {
        const job = await api<Job>('/jobs', { method: 'POST', body: JSON.stringify(body) })
        setJobs((js) => [job, ...js.filter((x) => x.id !== job.id)])
        setLogs([])
        setActiveId(job.id)
        return job
      },
      cancel: async (id) => { await api(`/jobs/${id}/cancel`, { method: 'POST' }) },
      retry: async (id) => {
        const job = await api<Job>(`/jobs/${id}/retry`, { method: 'POST' })
        setJobs((js) => [job, ...js.filter((x) => x.id !== job.id)])
        setLogs([])
        setActiveId(job.id)
      },
      toggleFavorite: async (a) => {
        const next = await api<Asset>(`/assets/${a.id}`, { method: 'PATCH', body: JSON.stringify({ favorite: !a.favorite }) })
        setAssets((as) => as.map((x) => (x.id === a.id ? next : x)))
      },
      patchAsset: async (id, body) => {
        const next = await api<Asset>(`/assets/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
        setAssets((as) => as.map((x) => (x.id === id ? next : x)))
      },
      modify: async (id, instruction, provider, quality) => {
        const job = await api<Job>(`/assets/${id}/modify`, { method: 'POST', body: JSON.stringify({ instruction, provider, quality }) })
        setJobs((js) => [job, ...js.filter((x) => x.id !== job.id)])
        setLogs([])
        setActiveId(job.id)
        return job
      },
      reskin: async (id, variants, quality) => {
        const created = await api<Job[]>(`/assets/${id}/reskin`, { method: 'POST', body: JSON.stringify({ variants, quality }) })
        setJobs((js) => [...created, ...js])
        if (created.length) { setLogs([]); setActiveId(created[0].id) }
        return created
      },
      restore: async (id, version) => {
        const next = await api<Asset>(`/assets/${id}/restore`, { method: 'POST', body: JSON.stringify({ version }) })
        setAssets((as) => as.map((x) => (x.id === id ? next : x)))
        setAssetRev((r) => r + 1)
      },
      duplicate: async (id) => {
        const next = await api<Asset>(`/assets/${id}/duplicate`, { method: 'POST' })
        setAssets((as) => [next, ...as.filter((x) => x.id !== next.id)])
        setSelectedId(next.id)
      },
      remove: async (id) => {
        await api(`/assets/${id}`, { method: 'DELETE' })
        setAssets((as) => as.filter((x) => x.id !== id))
        setSelectedId((cur) => (cur === id ? null : cur))
      },
      assetRev,
      refresh,
      providers,
      refreshProviders,
    }
  }, [status, jobs, assets, logs, activeId, selectedId, refresh, providers, refreshProviders, assetRev])

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useEngine() {
  const v = useContext(Ctx)
  if (!v) throw new Error('useEngine must be used inside EngineProvider')
  return v
}

export const useEngineStatus = () => useEngine().status

export function useSystemInfo(deps: unknown[] = []) {
  const [info, setInfo] = useState<SystemInfo | null>(null)
  const [error, setError] = useState<string | null>(null)
  const status = useEngineStatus()
  useEffect(() => {
    if (status !== 'online') return
    api<SystemInfo>('/system').then(setInfo, (e) => setError(String(e.message)))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status, ...deps])
  return { info, error }
}

export const isBusy = (j: Job | null) => !!j && (j.status === 'queued' || j.status === 'running' || j.status === 'waiting')

/** Full asset detail (versions, children) refetched whenever the engine reports a change. */
export function useAssetDetail(id: string | null | undefined) {
  const { assetRev } = useEngine()
  const [detail, setDetail] = useState<AssetDetail | null>(null)
  useEffect(() => {
    if (!id) { setDetail(null); return }
    let alive = true
    api<AssetDetail>(`/assets/${id}`).then((d) => { if (alive) setDetail(d) }).catch(() => { if (alive) setDetail(null) })
    return () => { alive = false }
  }, [id, assetRev])
  return detail
}
