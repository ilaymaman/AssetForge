import type { StyleId } from '../lib/store'

/** Small original isometric illustrations for each built-in style. */
export function StyleThumb({ id, size = 46 }: { id: StyleId; size?: number }) {
  const known = ['stylized', 'lowpoly', 'studded', 'realistic', 'simulator', 'cartoon', 'stylized_realism', 'scifi', 'handpainted', 'voxel']
  if (!known.includes(id)) id = 'stylized'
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
    case 'cartoon':
      return (
        <svg {...common}>
          <ellipse cx="24" cy="30" rx="16" ry="12" fill="#d98a3d" />
          <ellipse cx="24" cy="22" rx="16" ry="11" fill="#f0a24f" />
          <rect x="21" y="24" width="6" height="8" rx="2" fill="#ffd23f" />
        </svg>
      )
    case 'stylized_realism':
      return (
        <svg {...common}>
          <path d="M24 9 39 17v15L24 40 9 32V17Z" fill="#5a3c24" />
          <path d="M24 9 39 17 24 25 9 17Z" fill="#8a6542" />
          <path d="M9 21 24 29 39 21" stroke="#9aa0a6" strokeWidth="2" fill="none" />
        </svg>
      )
    case 'scifi':
      return (
        <svg {...common}>
          <path d="M24 8 40 17v15L24 41 8 32V17Z" fill="#c9ced6" />
          <path d="M24 8 40 17 24 26 8 17Z" fill="#eef1f5" />
          <path d="M24 26v15" stroke="#38e1ff" strokeWidth="2" />
          <circle cx="24" cy="17" r="2.5" fill="#38e1ff" />
        </svg>
      )
    case 'handpainted':
      return (
        <svg {...common}>
          <path d="M24 9 39 17v15L24 40 9 32V17Z" fill="#8f4424" />
          <path d="M24 9 39 17 24 25 9 17Z" fill="#c8673a" />
          <path d="M9 17 24 25 39 17" stroke="#ffd27f" strokeWidth="1.6" fill="none" />
        </svg>
      )
    case 'voxel':
      return (
        <svg {...common}>
          {[[16, 14], [24, 14], [32, 14], [16, 22], [24, 22], [32, 22], [20, 30], [28, 30]].map(([x, y], i) => (
            <rect key={i} x={x - 4} y={y - 4} width="8" height="8" fill={i % 3 === 0 ? '#e8b923' : '#b07a45'} stroke="#7a5230" strokeWidth="0.6" />
          ))}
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
