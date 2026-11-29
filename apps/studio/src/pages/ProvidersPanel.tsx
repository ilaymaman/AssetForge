import { AnimatePresence, motion } from 'motion/react'
import { Bot, Check, KeyRound, Loader2, PlugZap, RefreshCw } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Panel, PanelHeader, toast } from '../components/ui'
import { api, EngineError, useEngine, type ProviderInfo } from '../lib/engine'
import { useApp, type Provider } from '../lib/store'

const KIND_LABEL: Record<string, string> = { 'cli-subscription': 'Subscription CLI', api: 'Paid API', local: 'Local' }

function ProviderCard({ p, i }: { p: ProviderInfo; i: number }) {
  const { refreshProviders } = useEngine()
  const app = useApp()
  const [models, setModels] = useState<{ id: string; label: string }[] | null>(null)
  const [loadingModels, setLoadingModels] = useState(false)
  const [model, setModel] = useState(p.model ?? '')
  const [baseUrl, setBaseUrl] = useState(p.base_url ?? '')
  const [key, setKey] = useState('')
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [test, setTest] = useState<{ ok: boolean; seconds: number; error?: string } | null>(null)
  const active = app.provider === p.id

  useEffect(() => { setModel(p.model ?? ''); setBaseUrl(p.base_url ?? '') }, [p.model, p.base_url])

  const loadModels = async () => {
    setLoadingModels(true)
    try {
      setModels(await api<{ id: string; label: string }[]>(`/providers/${p.id}/models`))
    } catch {
      setModels([])
    } finally {
      setLoadingModels(false)
    }
  }

  const save = async (body: Record<string, string>, msg: string) => {
    setSaving(true)
    try {
      await api(`/providers/${p.id}`, { method: 'PUT', body: JSON.stringify(body) })
      await refreshProviders()
      toast({ title: msg })
    } catch (e) {
      toast({ title: 'Could not save', body: (e as EngineError).message, tone: 'warn' })
    } finally {
      setSaving(false)
    }
  }

  const runTest = async () => {
    setTesting(true)
    setTest(null)
    try {
      setTest(await api(`/providers/${p.id}/test`, { method: 'POST' }))
    } catch (e) {
      setTest({ ok: false, seconds: 0, error: (e as EngineError).message })
    } finally {
      setTesting(false)
    }
  }

  const dot = p.ready ? 'bg-emerald-400 shadow-[0_0_8px_#34d399]' : p.installed ? 'bg-forge-400' : 'bg-ink-500'
  return (
    <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.05 }}
      className={`chip p-3.5 ${active ? '!border-forge-500/60 shadow-[0_0_22px_-10px_rgba(245,165,36,0.8)]' : ''}`}>
      <div className="flex items-start gap-3">
        <span className={`mt-1.5 size-2 shrink-0 rounded-full ${dot}`} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <p className="text-[14px] font-medium">{p.name}</p>
            <span className="rounded-md bg-white/[0.05] px-1.5 py-0.5 text-[10.5px] text-ink-400">{KIND_LABEL[p.kind] ?? p.kind}</span>
            {active && <span className="rounded-md bg-forge-500/15 px-1.5 py-0.5 text-[10.5px] text-forge-300">Selected</span>}
          </div>
          <p className="mt-0.5 truncate text-[11.5px] text-ink-400" title={p.problems.join(' ') || p.version || ''}>
            {p.ready ? `Ready${p.version ? ` · ${p.version}` : ''}` : p.problems[0] ?? p.setup}
          </p>
        </div>
        <div className="flex shrink-0 gap-1.5">
          {!active && p.ready && (
            <button onClick={() => app.setProvider(p.id as Provider)} className="chip h-8 px-3 text-[12px]">Use</button>
          )}
          <button disabled={testing || !p.ready} onClick={runTest} title={p.kind === 'api' ? 'Sends one tiny paid request' : 'Sends one tiny request through your account'}
            className="chip flex h-8 items-center gap-1.5 px-3 text-[12px] disabled:opacity-40">
            {testing ? <Loader2 size={13} className="animate-spin" /> : <PlugZap size={13} />} Test
          </button>
        </div>
      </div>

      {p.installed && (
        <div className="mt-3 grid gap-2 sm:grid-cols-[1fr_auto]">
          <div className="flex gap-1.5">
            {models && models.length > 0 ? (
              <select value={model} onChange={(e) => setModel(e.target.value)} className="panel-inset h-9 min-w-0 flex-1 px-2.5 text-[12.5px] outline-none">
                <option value="">{p.needs_model ? 'Choose a model…' : 'Default model'}</option>
                {models.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
              </select>
            ) : (
              <input value={model} onChange={(e) => setModel(e.target.value)} placeholder={p.needs_model ? `Model (required) · ${p.model_hint}` : `Model (optional) · ${p.model_hint}`}
                className="panel-inset h-9 min-w-0 flex-1 px-2.5 text-[12.5px] outline-none placeholder:text-ink-500 focus:border-forge-500/50" />
            )}
            <button onClick={loadModels} title="Load available models" className="chip grid size-9 shrink-0 place-items-center text-ink-300">
              {loadingModels ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}
            </button>
          </div>
          <button disabled={saving || model === (p.model ?? '')} onClick={() => save({ model }, `${p.name}: model ${model || 'default'}`)}
            className="chip h-9 px-3 text-[12.5px] disabled:opacity-40">Save model</button>
          {p.id === 'ollama' && (
            <>
              <input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder="http://127.0.0.1:11434"
                className="panel-inset h-9 px-2.5 font-mono text-[12px] outline-none placeholder:text-ink-500" />
              <button disabled={saving || baseUrl === (p.base_url ?? '')} onClick={() => save({ base_url: baseUrl }, 'Ollama address saved')} className="chip h-9 px-3 text-[12.5px] disabled:opacity-40">Save URL</button>
            </>
          )}
          {p.needs_key && (
            <>
              <label className="panel-inset flex h-9 items-center gap-2 px-2.5">
                <KeyRound size={13} className="shrink-0 text-ink-400" />
                <input type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)}
                  placeholder={p.has_key ? 'Key saved (encrypted) · paste to replace' : 'Paste API key'} className="w-full bg-transparent font-mono text-[12px] outline-none placeholder:text-ink-500" />
              </label>
              <div className="flex gap-1.5">
                <button disabled={saving || !key.trim()} onClick={() => { save({ api_key: key.trim() }, 'API key saved (encrypted with Windows DPAPI)'); setKey('') }}
                  className="chip h-9 flex-1 px-3 text-[12.5px] disabled:opacity-40">Save key</button>
                {p.has_key && <button disabled={saving} onClick={() => save({ api_key: '' }, 'API key removed')} className="chip h-9 px-3 text-[12.5px] text-rose-300">Remove</button>}
              </div>
            </>
          )}
        </div>
      )}

      <AnimatePresence>
        {test && (
          <motion.p initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }}
            className={`mt-2 flex items-start gap-1.5 text-[11.5px] ${test.ok ? 'text-emerald-300' : 'text-rose-300'}`}>
            {test.ok && <Check size={13} className="mt-px shrink-0" />}
            {test.ok ? `Connected · structured reply in ${test.seconds}s` : test.error}
          </motion.p>
        )}
      </AnimatePresence>
    </motion.div>
  )
}

export function ProvidersPanel() {
  const { providers, status } = useEngine()
  return (
    <Panel delay={0.05} className="p-4 lg:col-span-2">
      <PanelHeader icon={<Bot />} title="AI Providers" subtitle="Plan assets with any of these. CLIs reuse your own sign-in; API keys are encrypted with Windows DPAPI and never shown again." />
      {status !== 'online' ? (
        <p className="mt-3 text-[13px] text-ink-400">Engine offline.</p>
      ) : (
        <div className="mt-3 grid gap-2.5 xl:grid-cols-2">
          {providers.map((p, i) => <ProviderCard key={p.id} p={p} i={i} />)}
        </div>
      )}
    </Panel>
  )
}
