import type { StyleId } from '../lib/store'

/** Small original isometric illustrations for each built-in style. */
export function StyleThumb({ id, size = 46 }: { id: StyleId; size?: number }) {
  const common = { width: size, height: size, viewBox: '0 0 48 48' }
  switch (id) {
    case 'stylized':
      return (
        <svg {...common}>
          <path d="M24 7 41 16v17L24 42 7 33V16Z" fill="#7a5532" />
          <path d="M24 7 41 16 24 25 7 16Z" fill="#e2b98a" />
          <path d="M7 16 24 25v17L7 33Z" fill="#b5875a" />
          <path d="M41 16 24 25v17l17-9Z" fill="#8f6640" />
          <path d="M24 7 41 16 24 25 7 16Z" fill="url(#hl)" opacity=".5" />
          <defs><linearGradient id="hl" x1="0" y1="0" x2="0" y2="1"><stop stopColor="#fff" stopOpacity=".6" /><stop offset="1" stopColor="#fff" stopOpacity="0" /></linearGradient></defs>
        </svg>
      )
    case 'lowpoly':
      return (
        <svg {...common}>
          <path d="M24 7 41 16 24 25 7 16Z" fill="#d9d9de" />
          <path d="M7 16 24 25v17L7 33Z" fill="#a6a7ae" />
          <path d="M41 16 24 25v17l17-9Z" fill="#7d7e86" />
          <path d="M24 25 7 16l10 13Z" fill="#b9bac1" />
          <path d="M24 25 41 16 33 30Z" fill="#8d8e96" />
        </svg>
      )
    case 'studded':
      return (
        <svg {...common}>
          <path d="M10 30 16 14l14-4 10 10-3 14-15 6Z" fill="#8a8c94" />
          <path d="M16 14l14-4 10 10-14 2Z" fill="#c3c4ca" />
          <path d="M26 22 40 20l-3 14-15 6Z" fill="#6d6f77" />
          <path d="M10 30 16 14l10 8-4 18Z" fill="#9fa1a9" />
          {[[20, 14], [27, 13], [33, 17], [24, 18]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r="1.6" fill="#e4e5ea" />)}
        </svg>
      )
    case 'realistic':
      return (
        <svg {...common}>
          <path d="M8 31 13 17l13-6 12 6 3 13-14 9Z" fill="#6f7178" />
          <path d="M13 17l13-6 12 6-11 6Z" fill="#b8b9c0" />
          <path d="M27 23 38 17l3 13-14 9Z" fill="#55575e" />
          <path d="M8 31 13 17l14 6v16Z" fill="#8a8c93" />
          <path d="M16 20l4 3m6-8 3 4m3 8 3-2" stroke="#4b4c52" strokeWidth=".8" />
        </svg>
      )
    case 'simulator':
      return (
        <svg {...common}>
          {[[24, 9], [15, 18], [33, 18], [24, 27]].map(([x, y], i) => (
            <g key={i} transform={`translate(${x - 9} ${y - 2})`}>
              <path d="M9 0 18 5 9 10 0 5Z" fill="#e1e2e7" />
              <path d="M0 5 9 10v9L0 14Z" fill="#a9aab1" />
              <path d="M18 5 9 10v9l9-5Z" fill="#83848c" />
            </g>
          ))}
        </svg>
      )
  }
}
