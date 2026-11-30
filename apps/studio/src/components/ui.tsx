import { AnimatePresence, motion } from 'motion/react'
import { ChevronDown, Check } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'

export const ease = [0.22, 1, 0.36, 1] as const

/** Panel with a staggered entrance animation. */
export function Panel({ children, className = '', delay = 0 }: { children: ReactNode; className?: string; delay?: number }) {
  return (
    <motion.section
      initial={{ opacity: 0, y: 14, scale: 0.985 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.55, delay, ease }}
      className={`panel ${className}`}
    >
      {children}
    </motion.section>
  )
}

export function PanelHeader({ icon, title, subtitle, right }: { icon: ReactNode; title: string; subtitle?: string; right?: ReactNode }) {
  return (
    <header className="flex items-start gap-3">
      <div className="mt-0.5 text-forge-500 [&_svg]:size-[22px]">{icon}</div>
      <div className="min-w-0 flex-1">
        <h2 className="text-[17px] font-semibold leading-tight tracking-[-0.01em] text-ink-100">{title}</h2>
        {subtitle && <p className="mt-0.5 text-[12.5px] leading-snug text-ink-300">{subtitle}</p>}
      </div>
      {right}
    </header>
  )
}

/** Accessible dropdown with animated menu. */
export function Dropdown<T extends string>({
  value, options, onChange, label, icon, className = '', align = 'left', renderOption, compact = false, up = false,
}: {
  value: T
  options: readonly T[]
  onChange: (v: T) => void
  label?: string
  icon?: ReactNode
  className?: string
  align?: 'left' | 'right'
  renderOption?: (v: T) => ReactNode
  /** Show only the icon below the xl breakpoint (the list still shows full names). */
  compact?: boolean
  /** Open the list above the trigger (for pickers near the bottom of the screen). */
  up?: boolean
}) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false) }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    window.addEventListener('mousedown', close)
    window.addEventListener('keydown', esc)
    return () => { window.removeEventListener('mousedown', close); window.removeEventListener('keydown', esc) }
  }, [open])

  return (
    <div ref={ref} className={`relative ${className}`}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={label ? `${label}: ${value}` : undefined}
        title={compact ? `${label ?? ''}${label ? ': ' : ''}${value}` : undefined}
        className="chip focus-ring flex h-10 w-full items-center gap-2.5 px-3.5 text-[13.5px]"
      >
        {label && <span className="hidden text-ink-300 2xl:inline">{label}</span>}
        {icon && <span className="text-forge-400 [&_svg]:size-[17px]">{icon}</span>}
        <span className={`min-w-0 truncate font-medium text-ink-100 ${compact ? 'hidden xl:inline' : ''}`}>{renderOption ? renderOption(value) : value}</span>
        <motion.span animate={{ rotate: open ? 180 : 0 }} className="ml-auto text-ink-300">
          <ChevronDown size={16} />
        </motion.span>
      </button>
      <AnimatePresence>
        {open && (
          <motion.ul
            role="listbox"
            initial={{ opacity: 0, y: -6, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -4, scale: 0.98 }}
            transition={{ duration: 0.16, ease }}
            className={`panel absolute ${up ? 'bottom-full mb-2 origin-bottom' : 'top-full mt-2 origin-top'} z-50 max-h-[min(70vh,520px)] min-w-full w-max max-w-[min(340px,90vw)] overflow-y-auto p-1.5 ${align === 'right' ? 'right-0' : 'left-0'}`}
          >
            {options.map((o) => (
              <li key={o}>
                <button
                  type="button"
                  role="option"
                  aria-selected={o === value}
                  onClick={() => { onChange(o); setOpen(false) }}
                  className="flex w-full items-center gap-2 whitespace-nowrap rounded-lg px-3 py-2 text-left text-[13px] text-ink-200 transition-colors hover:bg-white/[0.06] hover:text-ink-100"
                >
                  <span className="flex-1">{renderOption ? renderOption(o) : o}</span>
                  {o === value && <Check size={14} className="text-forge-400" />}
                </button>
              </li>
            ))}
          </motion.ul>
        )}
      </AnimatePresence>
    </div>
  )
}

export function Tooltip({ label, children, side = 'top' }: { label: string; children: ReactNode; side?: 'top' | 'bottom' }) {
  return (
    <span className="group/tt relative inline-flex">
      {children}
      <span
        role="tooltip"
        className={`pointer-events-none absolute left-1/2 z-50 -translate-x-1/2 whitespace-nowrap rounded-md border border-white/10 bg-ink-950/95 px-2 py-1 text-[11px] text-ink-200 opacity-0 shadow-lg transition-all duration-150 group-hover/tt:opacity-100 ${side === 'top' ? 'bottom-full mb-2 translate-y-1 group-hover/tt:translate-y-0' : 'top-full mt-2 -translate-y-1 group-hover/tt:translate-y-0'}`}
      >
        {label}
      </span>
    </span>
  )
}

export function IconButton({ label, onClick, active, children, side }: { label: string; onClick?: () => void; active?: boolean; children: ReactNode; side?: 'top' | 'bottom' }) {
  return (
    <Tooltip label={label} side={side}>
      <motion.button
        type="button"
        aria-label={label}
        aria-pressed={active}
        whileHover={{ y: -1 }}
        whileTap={{ scale: 0.92 }}
        onClick={onClick}
        className={`chip focus-ring grid size-9 place-items-center ${active ? '!border-forge-500/60 text-forge-400' : 'text-ink-200'}`}
      >
        {children}
      </motion.button>
    </Tooltip>
  )
}

/** Lightweight toast system. */
type ToastT = { id: number; title: string; body?: string; tone?: 'info' | 'warn' }
let pushToast: (t: Omit<ToastT, 'id'>) => void = () => {}
export const toast = (t: Omit<ToastT, 'id'>) => pushToast(t)

export function Toaster() {
  const [items, setItems] = useState<ToastT[]>([])
  useEffect(() => {
    pushToast = (t) => {
      const id = Date.now() + Math.random()
      setItems((xs) => [...xs, { ...t, id }])
      setTimeout(() => setItems((xs) => xs.filter((x) => x.id !== id)), 5200)
    }
  }, [])
  return (
    <div className="pointer-events-none fixed bottom-5 right-5 z-[100] flex w-[min(380px,calc(100vw-2.5rem))] flex-col gap-2">
      <AnimatePresence>
        {items.map((t) => (
          <motion.div
            key={t.id}
            layout
            initial={{ opacity: 0, x: 40, scale: 0.96 }}
            animate={{ opacity: 1, x: 0, scale: 1 }}
            exit={{ opacity: 0, x: 40, scale: 0.96 }}
            transition={{ duration: 0.3, ease }}
            className="panel pointer-events-auto flex gap-3 p-4"
          >
            <span className={`mt-1 size-2 shrink-0 rounded-full ${t.tone === 'warn' ? 'bg-forge-500 shadow-[0_0_10px_#f5a524]' : 'bg-sky-400'}`} />
            <div>
              <p className="text-[13.5px] font-semibold text-ink-100">{t.title}</p>
              {t.body && <p className="mt-0.5 text-[12.5px] leading-snug text-ink-300">{t.body}</p>}
            </div>
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  )
}
