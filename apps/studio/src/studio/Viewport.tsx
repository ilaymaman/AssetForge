import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { ContactShadows, Environment, Lightformer, OrbitControls, RoundedBox, useGLTF } from '@react-three/drei'
import { AnimatePresence, motion } from 'motion/react'
import { Box, Image as ImageIcon, Grid2x2, Rotate3d, Hand, Crosshair, Maximize2, Minimize2, Scan, ChevronDown, Loader2, ShieldCheck, History } from 'lucide-react'
import { Component, Suspense, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import * as THREE from 'three'
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib'
import { IconButton, ease } from '../components/ui'
import { fileUrl, isBusy, useEngine } from '../lib/engine'
import { useApp } from '../lib/store'
import { AssetToolbar } from './AssetToolbar'
import { ReviewTab, VersionsTab } from './ReportTabs'

type Stats = { tris: number; verts: number }
export interface MatInfo { name: string; color: string; roughness: number; metalness: number; emissive: boolean; opacity: number }

const PEDESTAL_TOP = 0.245

/** Generated asset loaded from the engine's GLB, fitted onto the pedestal. */
function AssetModel({ url, wireframe, onStats, onMaterials }: { url: string; wireframe: boolean; onStats: (s: Stats) => void; onMaterials: (m: MatInfo[]) => void }) {
  const { scene } = useGLTF(url)
  const group = useRef<THREE.Group>(null)
  const appear = useRef(0)
  const { model, fit } = useMemo(() => {
    const model = scene.clone(true)
    model.traverse((o) => {
      const mesh = o as THREE.Mesh
      if (mesh.isMesh) {
        mesh.castShadow = true
        mesh.material = Array.isArray(mesh.material) ? mesh.material.map((m) => m.clone()) : mesh.material.clone()
      }
    })
    const box = new THREE.Box3().setFromObject(model)
    const size = box.getSize(new THREE.Vector3())
    const s = Math.min(1.75 / Math.max(size.y, 1e-3), 2.7 / Math.max(size.x, size.z, 1e-3))
    const center = box.getCenter(new THREE.Vector3())
    return { model, fit: { s, x: -center.x * s, y: PEDESTAL_TOP - box.min.y * s, z: -center.z * s } }
  }, [scene])

  useEffect(() => {
    let tris = 0
    let verts = 0
    const mats = new Map<string, MatInfo>()
    model.traverse((o) => {
      const mesh = o as THREE.Mesh
      if (!mesh.isMesh) return
      const g = mesh.geometry
      tris += g.index ? g.index.count / 3 : g.attributes.position.count / 3
      verts += g.attributes.position.count
      for (const m of ([] as THREE.Material[]).concat(mesh.material)) {
        const sm = m as THREE.MeshStandardMaterial
        if (!mats.has(sm.name)) {
          mats.set(sm.name, {
            name: sm.name || 'Material', color: '#' + sm.color.getHexString(), roughness: sm.roughness, metalness: sm.metalness,
            emissive: sm.emissive && sm.emissive.getHex() !== 0, opacity: sm.opacity,
          })
        }
      }
    })
    onStats({ tris, verts })
    onMaterials([...mats.values()])
  }, [model, onStats, onMaterials])

  useEffect(() => {
    model.traverse((o) => {
      const mesh = o as THREE.Mesh
      if (mesh.isMesh) for (const m of ([] as THREE.Material[]).concat(mesh.material)) (m as THREE.MeshStandardMaterial).wireframe = wireframe
    })
  }, [model, wireframe])

  useEffect(() => { appear.current = 0 }, [model])
  useFrame((_, dt) => {
    appear.current = Math.min(1, appear.current + dt * 1.8)
    const k = 1 - Math.pow(1 - appear.current, 3)
    if (group.current) {
      group.current.scale.setScalar(fit.s * (0.82 + 0.18 * k))
      group.current.position.y = fit.y + (1 - k) * 0.35
    }
  })
  return (
    <group ref={group} position={[fit.x, fit.y, fit.z]} scale={fit.s}>
      <primitive object={model} />
    </group>
  )
}

class ModelBoundary extends Component<{ children: ReactNode; fallback: ReactNode; resetKey: string }, { error: boolean; key: string }> {
  state = { error: false, key: this.props.resetKey }
  static getDerivedStateFromError() { return { error: true } }
  static getDerivedStateFromProps(p: { resetKey: string }, s: { key: string }) { return p.resetKey !== s.key ? { error: false, key: p.resetKey } : null }
  render() { return this.state.error ? this.props.fallback : this.props.children }
}

type Tab = '3d' | 'concept' | 'wireframe' | 'textures' | 'review' | 'versions'
type View = 'Perspective' | 'Front' | 'Side' | 'Top'

const TABS: { id: Tab; label: string; icon: typeof Box }[] = [
  { id: '3d', label: '3D Preview', icon: Box },
  { id: 'concept', label: 'Concept', icon: ImageIcon },
  { id: 'wireframe', label: 'Wireframe', icon: Scan },
  { id: 'textures', label: 'Textures', icon: Grid2x2 },
  { id: 'review', label: 'Report', icon: ShieldCheck },
  { id: 'versions', label: 'Versions', icon: History },
]

const VIEW_POS: Record<View, [number, number, number]> = {
  Perspective: [4.6, 3.6, 5.6],
  Front: [0, 1.1, 5.6],
  Side: [5.6, 1.1, 0],
  Top: [0, 6.2, 0.01],
}

/** Placeholder mesh shown until the engine returns a real asset. Geometry stats are measured, not invented. */
function PreviewCube({ wireframe, onStats }: { wireframe: boolean; onStats: (s: { tris: number; verts: number }) => void }) {
  const ref = useRef<THREE.Mesh>(null)
  const t0 = useRef(0)
  useEffect(() => {
    const g = ref.current?.geometry
    if (!g) return
    const tris = g.index ? g.index.count / 3 : g.attributes.position.count / 3
    onStats({ tris, verts: g.attributes.position.count })
  }, [onStats])
  useFrame((_, dt) => {
    t0.current += dt
    if (!ref.current) return
    ref.current.position.y = 1.05 + Math.sin(t0.current * 1.3) * 0.06
    ref.current.rotation.y += dt * 0.12
  })
  return (
    <RoundedBox ref={ref} args={[1.3, 1.3, 1.3]} radius={0.06} smoothness={4} position={[0, 1.05, 0]} castShadow>
      <meshStandardMaterial color={wireframe ? '#f5a524' : '#a9a7a4'} roughness={0.42} metalness={0.15} wireframe={wireframe} />
    </RoundedBox>
  )
}

function Pedestal() {
  const ring = useRef<THREE.MeshStandardMaterial>(null)
  useFrame(({ clock }) => {
    if (ring.current) ring.current.emissiveIntensity = 0.9 + Math.sin(clock.elapsedTime * 1.4) * 0.35
  })
  return (
    <group>
      <mesh position={[0, 0.12, 0]} receiveShadow>
        <cylinderGeometry args={[1.75, 1.85, 0.24, 96]} />
        <meshStandardMaterial color="#1b1b20" roughness={0.45} metalness={0.6} />
      </mesh>
      <mesh position={[0, 0.02, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <torusGeometry args={[1.85, 0.01, 12, 160]} />
        <meshStandardMaterial ref={ring} color="#c46d12" emissive="#e8891a" emissiveIntensity={1} toneMapped={false} />
      </mesh>
      <mesh position={[0, 0.245, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[1.6, 1.74, 96]} />
        <meshStandardMaterial color="#26262d" roughness={0.3} metalness={0.8} />
      </mesh>
    </group>
  )
}

function Floor() {
  const tex = useMemo(() => {
    const c = document.createElement('canvas')
    c.width = c.height = 512
    const g = c.getContext('2d')!
    g.strokeStyle = 'rgba(255,255,255,0.07)'
    g.lineWidth = 2
    for (let i = 0; i <= 512; i += 64) {
      g.beginPath(); g.moveTo(i, 0); g.lineTo(i, 512); g.stroke()
      g.beginPath(); g.moveTo(0, i); g.lineTo(512, i); g.stroke()
    }
    const t = new THREE.CanvasTexture(c)
    t.wrapS = t.wrapT = THREE.RepeatWrapping
    t.repeat.set(10, 10)
    t.anisotropy = 8
    return t
  }, [])
  const fade = useMemo(() => {
    const c = document.createElement('canvas')
    c.width = c.height = 256
    const g = c.getContext('2d')!
    const r = g.createRadialGradient(128, 128, 10, 128, 128, 128)
    r.addColorStop(0, 'rgba(255,255,255,1)')
    r.addColorStop(1, 'rgba(255,255,255,0)')
    g.fillStyle = r
    g.fillRect(0, 0, 256, 256)
    return new THREE.CanvasTexture(c)
  }, [])
  return (
    <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]}>
      <planeGeometry args={[24, 24]} />
      <meshBasicMaterial map={tex} alphaMap={fade} transparent depthWrite={false} />
    </mesh>
  )
}

function CameraRig({ view, controls }: { view: View; controls: React.RefObject<OrbitControlsImpl | null> }) {
  const { camera } = useThree()
  const target = useRef(new THREE.Vector3(...VIEW_POS[view]))
  const animating = useRef(true)
  useEffect(() => { target.current.set(...VIEW_POS[view]); animating.current = true }, [view])
  useFrame((_, dt) => {
    if (!animating.current) return
    camera.position.lerp(target.current, 1 - Math.exp(-dt * 6))
    controls.current?.target.lerp(new THREE.Vector3(0, 0.9, 0), 1 - Math.exp(-dt * 6))
    controls.current?.update()
    if (camera.position.distanceTo(target.current) < 0.01) animating.current = false
  })
  return null
}

function Scene({ tab, view, autoRotate, pan, onStats, onMaterials, resetKey, glb }: { tab: Tab; view: View; autoRotate: boolean; pan: boolean; onStats: (s: Stats) => void; onMaterials: (m: MatInfo[]) => void; resetKey: number; glb?: string }) {
  const controls = useRef<OrbitControlsImpl>(null)
  const cube = <PreviewCube wireframe={tab === 'wireframe'} onStats={onStats} />
  return (
    <>
      <color attach="background" args={['#121215']} />
      <fog attach="fog" args={['#121215', 9, 20]} />
      <ambientLight intensity={0.25} />
      <directionalLight position={[-3, 6, 3]} intensity={1.4} castShadow shadow-mapSize={[1024, 1024]} />
      <pointLight position={[0, 0.3, 2.4]} color="#f59e0b" intensity={2.6} distance={3.2} />
      <pointLight position={[-2, 0.3, -1.6]} color="#f59e0b" intensity={0.8} distance={2.5} />
      <Environment resolution={256}>
        <Lightformer intensity={2.2} position={[0, 5, -2]} scale={[10, 2, 1]} />
        <Lightformer intensity={1.2} position={[-5, 2, 1]} rotation-y={Math.PI / 2} scale={[6, 2, 1]} />
        <Lightformer intensity={1.4} color="#ffb347" position={[5, 1, 2]} rotation-y={-Math.PI / 2} scale={[4, 1, 1]} />
      </Environment>
      {glb ? (
        <ModelBoundary resetKey={glb} fallback={cube}>
          <Suspense fallback={null}>
            <AssetModel url={glb} wireframe={tab === 'wireframe'} onStats={onStats} onMaterials={onMaterials} />
          </Suspense>
        </ModelBoundary>
      ) : cube}
      <Pedestal />
      <Floor />
      <ContactShadows position={[0, 0.25, 0]} opacity={0.6} scale={4} blur={2.4} far={2} />
      <OrbitControls
        key={resetKey}
        ref={controls}
        makeDefault
        enablePan={pan}
        enableDamping
        autoRotate={autoRotate}
        autoRotateSpeed={0.8}
        minDistance={2.5}
        maxDistance={12}
        maxPolarAngle={Math.PI / 2.05}
        target={[0, 0.9, 0]}
      />
      <CameraRig view={view} controls={controls} />
    </>
  )
}

export function Viewport() {
  const [tab, setTab] = useState<Tab>('3d')
  const [view, setView] = useState<View>('Perspective')
  const [viewMenu, setViewMenu] = useState(false)
  const [autoRotate, setAutoRotate] = useState(false)
  const [pan, setPan] = useState(false)
  const [resetKey, setResetKey] = useState(0)
  const [full, setFull] = useState(false)
  const [stats, setStats] = useState<Stats>({ tris: 0, verts: 0 })
  const [materials, setMaterials] = useState<MatInfo[]>([])
  const wrap = useRef<HTMLDivElement>(null)
  const { references } = useApp()
  const { selectedAsset: asset, activeJob } = useEngine()
  const glb = fileUrl(asset?.files.glb)
  const thumb = fileUrl(asset?.files.thumbnail)
  const renderOrder = ['three_quarter', 'front', 'side', 'back', 'top', 'wireframe']
  const renderList = Object.entries(asset?.renders ?? {}).sort((a, b) => renderOrder.indexOf(a[0]) - renderOrder.indexOf(b[0])).map(([k, v]) => [k, fileUrl(v)!] as const)
  const mapOrder = ['color', 'roughness', 'metalness', 'normal']
  const mapList = Object.entries(asset?.maps ?? {}).sort((a, b) => mapOrder.indexOf(a[0]) - mapOrder.indexOf(b[0])).map(([k, v]) => [k, fileUrl(v)!] as const)
  const building = isBusy(activeJob)
  const stageName: Record<string, string> = { plan: activeJob?.provider === 'claude-code' ? 'Claude is designing the model plan' : 'Planning', model: 'Modeling in Blender', texture: 'UVs & materials', qa: 'Running technical checks', render: 'Rendering preview', export: 'Exporting & verifying', review: 'AI is reviewing the renders' }
  useEffect(() => { if (!glb) setMaterials([]) }, [glb])

  useEffect(() => {
    const onFs = () => setFull(document.fullscreenElement === wrap.current)
    document.addEventListener('fullscreenchange', onFs)
    return () => document.removeEventListener('fullscreenchange', onFs)
  }, [])

  const toggleFull = () => {
    if (document.fullscreenElement) document.exitFullscreen()
    else wrap.current?.requestFullscreen()
  }

  const show3d = tab === '3d' || tab === 'wireframe'

  return (
    <div ref={wrap} className="panel flex h-full min-h-[380px] flex-col overflow-hidden bg-ink-900">
      {/* Tabs */}
      <div className="flex items-center gap-1 overflow-x-auto border-b border-white/[0.05] p-3">
        {TABS.map((t) => {
          const Icon = t.icon
          const active = tab === t.id
          return (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`focus-ring relative flex h-9 shrink-0 items-center gap-2 rounded-lg px-3.5 text-[13.5px] font-medium transition-colors ${active ? 'text-ink-950' : 'text-ink-200 hover:text-ink-100'}`}
            >
              {active && (
                <motion.span
                  layoutId="vp-tab"
                  transition={{ type: 'spring', stiffness: 420, damping: 34 }}
                  className="absolute inset-0 rounded-lg bg-gradient-to-b from-forge-400 to-forge-600 shadow-[inset_0_1px_0_rgba(255,255,255,0.45),0_6px_18px_-6px_rgba(245,165,36,0.7)]"
                />
              )}
              <Icon size={17} className="relative" />
              <span className={`relative ${active ? '' : 'hidden xl:inline'}`}>{t.label}</span>
            </button>
          )
        })}
      </div>

      <div className="relative min-h-0 flex-1">
        {/* Canvas stays mounted so switching tabs is instant */}
        <div className={`absolute inset-0 transition-opacity duration-500 ${show3d ? 'opacity-100' : 'pointer-events-none opacity-0'}`}>
          <Canvas shadows dpr={[1, 2]} camera={{ position: [7, 5, 8], fov: 35 }} gl={{ antialias: true, toneMapping: THREE.ACESFilmicToneMapping }}>
            <Scene tab={tab} view={view} autoRotate={autoRotate} pan={pan} onStats={setStats} onMaterials={setMaterials} resetKey={resetKey} glb={glb} />
          </Canvas>
          {/* vignette */}
          <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_center,transparent_45%,rgba(0,0,0,0.55))]" />
        </div>

        <AnimatePresence mode="wait">
          {!show3d && (
            <motion.div
              key={tab}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.3, ease }}
              className="grid-floor absolute inset-0 grid place-items-center p-6"
            >
              {tab === 'review' || tab === 'versions' ? (
                asset ? (tab === 'review' ? <ReviewTab asset={asset} /> : <VersionsTab asset={asset} />)
                  : <EmptyHint icon={<ShieldCheck />} title="No asset selected" body="Generate or pick an asset from the library." />
              ) : tab === 'concept' ? (
                renderList.length || references.length || thumb ? (
                  <div className="max-h-full w-full overflow-auto">
                    {renderList.length > 0 && <p className="mb-2 text-[12px] text-ink-400">Blender renders · {asset?.report?.renders?.engine === 'BLENDER_EEVEE' ? 'EEVEE studio lighting' : 'Workbench'} · concept generation needs an image provider</p>}
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                      {(renderList.length ? renderList : thumb ? [['thumbnail', thumb] as const] : []).map(([view, url], i) => (
                        <motion.figure key={url} initial={{ opacity: 0, scale: 0.94 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: i * 0.05 }} className="group relative">
                          <img src={url} alt={`${view} render`} className="aspect-square w-full rounded-xl border border-white/10 bg-gradient-to-b from-ink-700 to-ink-850 object-contain p-1 transition-transform duration-300 group-hover:scale-[1.02]" />
                          <figcaption className="absolute bottom-2 left-2 rounded-md bg-black/60 px-2 py-0.5 text-[10.5px] capitalize text-ink-200">{view.replace('_', ' ')}</figcaption>
                        </motion.figure>
                      ))}
                      {references.map((r) => (
                        <motion.img layout key={r.id} src={r.url} alt={r.name} className="aspect-square w-full rounded-xl border border-white/10 object-cover" />
                      ))}
                    </div>
                  </div>
                ) : (
                  <EmptyHint icon={<ImageIcon />} title="No concept yet" body="Upload reference images. Concept image generation needs an image provider (not connected yet)." />
                )
              ) : materials.length || mapList.length ? (
                <div className="max-h-full w-full max-w-2xl overflow-auto">
                  {mapList.length > 0 && (
                    <>
                      <p className="mb-2 text-[12px] text-ink-400">Baked texture set · {asset?.report?.textures?.resolution}px · shared by all materials · PNGs ship with the asset</p>
                      <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
                        {mapList.map(([name, url], i) => (
                          <motion.a key={url} href={url} target="_blank" rel="noreferrer" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.05 }} className="group block">
                            <img src={url} alt={`${name} map`} className="aspect-square w-full rounded-lg border border-white/10 object-cover transition-transform duration-300 group-hover:scale-[1.03]" />
                            <p className="mt-1 text-[11.5px] capitalize text-ink-300">{name}</p>
                          </motion.a>
                        ))}
                      </div>
                    </>
                  )}
                  <p className="mb-3 text-[12px] text-ink-400">Materials read from the exported GLB{mapList.length ? '' : ' · flat colors (Fast mode, no bake)'}</p>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {materials.map((m, i) => (
                      <motion.div key={m.name} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.05 }} className="chip flex items-center gap-3 p-3">
                        {mapList.length ? (
                          <img src={mapList[0][1]} alt="" className="size-10 shrink-0 rounded-lg border border-white/15 object-cover" />
                        ) : (
                          <span className="size-10 shrink-0 rounded-lg border border-white/15 shadow-inner" style={{ background: `radial-gradient(circle at 30% 30%, #ffffff55, transparent 55%), ${m.color}`, opacity: Math.max(m.opacity, 0.4) }} />
                        )}
                        <div className="min-w-0 font-mono text-[11px] leading-relaxed text-ink-300">
                          <p className="truncate font-sans text-[13px] font-medium text-ink-100">{m.name}</p>
                          <p>{mapList.length ? 'color · roughness · metal from baked maps' : `${m.color} · R ${m.roughness.toFixed(2)} · M ${m.metalness.toFixed(2)}`}{m.emissive ? ' · emissive' : ''}{m.opacity < 1 ? ` · α ${m.opacity.toFixed(2)}` : ''}</p>
                        </div>
                      </motion.div>
                    ))}
                  </div>
                </div>
              ) : (
                <EmptyHint icon={<Grid2x2 />} title="No materials to inspect" body="Generate an asset to inspect its materials here." />
              )}
            </motion.div>
          )}
        </AnimatePresence>

        {show3d && (
          <>
            {/* top-right controls */}
            <div className="absolute right-4 top-4 flex gap-2">
              <div className="relative">
                <button onClick={() => setViewMenu((v) => !v)} className="chip flex h-9 items-center gap-1.5 px-2.5 text-[12.5px] text-ink-200" aria-label="Camera view">
                  <Box size={16} />
                  <span className="hidden sm:inline">{view}</span>
                  <ChevronDown size={14} />
                </button>
                <AnimatePresence>
                  {viewMenu && (
                    <motion.ul
                      initial={{ opacity: 0, y: -4, scale: 0.97 }}
                      animate={{ opacity: 1, y: 0, scale: 1 }}
                      exit={{ opacity: 0, y: -4 }}
                      transition={{ duration: 0.15 }}
                      className="panel absolute right-0 top-full z-10 mt-2 w-36 p-1"
                    >
                      {(Object.keys(VIEW_POS) as View[]).map((v) => (
                        <li key={v}>
                          <button onClick={() => { setView(v); setViewMenu(false) }} className={`w-full rounded-md px-3 py-1.5 text-left text-[12.5px] hover:bg-white/[0.06] ${v === view ? 'text-forge-400' : 'text-ink-200'}`}>
                            {v}
                          </button>
                        </li>
                      ))}
                    </motion.ul>
                  )}
                </AnimatePresence>
              </div>
              <IconButton label="Frame model" side="bottom" onClick={() => { setView('Perspective'); setResetKey((k) => k + 1) }}><Scan size={16} /></IconButton>
              <IconButton label={full ? 'Exit fullscreen' : 'Fullscreen'} side="bottom" onClick={toggleFull}>{full ? <Minimize2 size={16} /> : <Maximize2 size={16} />}</IconButton>
            </div>

            {/* stats */}
            <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.8 }} className="absolute left-4 top-4 rounded-lg border border-white/[0.06] bg-black/35 px-3 py-2 font-mono text-[11px] leading-relaxed text-ink-300 backdrop-blur-md">
              <p className="max-w-[260px] truncate">{asset ? <span className="text-ink-100">{asset.name}</span> : <span className="text-ink-500">placeholder</span>} · {view.toLowerCase()}</p>
              <p>tris <span className="text-ink-100">{stats.tris.toLocaleString()}</span> · verts <span className="text-ink-100">{stats.verts.toLocaleString()}</span></p>
              {asset?.report && (
                <p>size <span className="text-ink-100">{asset.report.stats.dimensions.map((d) => d.toFixed(2)).join(' × ')}</span> m · {asset.report.stats.materials} mats</p>
              )}
            </motion.div>

            {/* build overlay: driven by real stage events from the engine */}
            <AnimatePresence>
              {building && activeJob && (
                <motion.div
                  initial={{ opacity: 0, y: 12, scale: 0.96 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  exit={{ opacity: 0, y: 12, scale: 0.96 }}
                  className="absolute bottom-4 left-1/2 flex -translate-x-1/2 items-center gap-3 rounded-xl border border-forge-500/30 bg-black/60 px-4 py-2.5 shadow-[0_0_30px_-8px_rgba(245,165,36,0.5)] backdrop-blur-md"
                >
                  <Loader2 size={16} className="animate-spin text-forge-400" />
                  <AnimatePresence mode="wait">
                    <motion.span key={activeJob.stage} initial={{ opacity: 0, y: 5 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -5 }} className="whitespace-nowrap text-[13px] text-ink-100">
                      {activeJob.status === 'queued' ? 'Queued' : stageName[activeJob.stage ?? ''] ?? activeJob.stage}…
                    </motion.span>
                  </AnimatePresence>
                </motion.div>
              )}
            </AnimatePresence>

            {asset && !building && (
              <div className="absolute bottom-4 left-4">
                <AssetToolbar asset={asset} />
              </div>
            )}

            {/* bottom controls */}
            <div className="absolute bottom-4 right-4 flex gap-1 rounded-xl border border-white/[0.07] bg-black/40 p-1 backdrop-blur-md">
              <IconButton label="Auto-rotate" active={autoRotate} onClick={() => setAutoRotate((a) => !a)}><Rotate3d size={17} /></IconButton>
              <IconButton label="Pan (right-drag)" active={pan} onClick={() => setPan((p) => !p)}><Hand size={17} /></IconButton>
              <IconButton label="Reset camera" onClick={() => { setView('Perspective'); setResetKey((k) => k + 1) }}><Crosshair size={17} /></IconButton>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

function EmptyHint({ icon, title, body }: { icon: React.ReactNode; title: string; body: string }) {
  return (
    <div className="max-w-xs text-center">
      <div className="mx-auto mb-3 grid size-14 animate-float place-items-center rounded-2xl border border-white/10 bg-white/[0.03] text-ink-300 [&_svg]:size-6">{icon}</div>
      <p className="font-medium text-ink-100">{title}</p>
      <p className="mt-1 text-[12.5px] leading-snug text-ink-400">{body}</p>
    </div>
  )
}
