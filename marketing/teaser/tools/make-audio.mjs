// Synthesizes the Showcase soundtrack and sound effects from scratch (no samples, no licences needed).
// Usage: node tools/make-audio.mjs   → public/audio/*.wav
// The music is laid out on the Showcase timeline: 120 BPM (one bar = 2 s = 60 frames), A minor, Am–F–C–G.
import fs from 'node:fs'
import path from 'node:path'

const SR = 44100
const OUT = path.resolve('public/audio')
fs.mkdirSync(OUT, { recursive: true })

// ---------------------------------------------------------------- helpers
let seed = 1234567
const rnd = () => ((seed = (seed * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff) * 2 - 1
const midi = (n) => 440 * Math.pow(2, (n - 69) / 12)
const buf = (sec) => [new Float32Array(Math.ceil(sec * SR)), new Float32Array(Math.ceil(sec * SR))]
const osc = {
  sine: (p) => Math.sin(2 * Math.PI * p),
  tri: (p) => 1 - 4 * Math.abs(Math.round(p - 0.25) - (p - 0.25)),
  saw: (p) => 2 * (p - Math.floor(p + 0.5)),
  sq: (p) => (p % 1 < 0.5 ? 1 : -1),
}
function writeWav(name, [L, R], peak = 0.89) {
  let m = 0
  for (let i = 0; i < L.length; i++) m = Math.max(m, Math.abs(L[i]), Math.abs(R[i]))
  const g = m > 0 ? peak / m : 1
  const n = L.length
  const b = Buffer.alloc(44 + n * 4)
  b.write('RIFF', 0); b.writeUInt32LE(36 + n * 4, 4); b.write('WAVE', 8); b.write('fmt ', 12)
  b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(2, 22); b.writeUInt32LE(SR, 24); b.writeUInt32LE(SR * 4, 28)
  b.writeUInt16LE(4, 32); b.writeUInt16LE(16, 34); b.write('data', 36); b.writeUInt32LE(n * 4, 40)
  for (let i = 0; i < n; i++) {
    b.writeInt16LE(Math.round(Math.max(-1, Math.min(1, L[i] * g)) * 32767), 44 + i * 4)
    b.writeInt16LE(Math.round(Math.max(-1, Math.min(1, R[i] * g)) * 32767), 46 + i * 4)
  }
  fs.writeFileSync(path.join(OUT, name), b)
  console.log(`${name}  ${(n / SR).toFixed(2)} s  peak ${m.toFixed(3)} → ${peak}`)
}

/** A voice: oscillator(s) through an ADSR and an optional one-pole lowpass, panned into [L, R]. */
function voice([L, R], t0, dur, freq, { wave = 'sine', amp = 0.2, a = 0.005, d = 0.1, s = 0.6, r = 0.1, cut = 0, pan = 0, detune = 0, voices = 1, vib = 0, glide = 0 } = {}) {
  const start = Math.floor(t0 * SR)
  const len = Math.floor((dur + r) * SR)
  const lp = cut ? 1 - Math.exp((-2 * Math.PI * cut) / SR) : 1
  const phases = Array.from({ length: voices }, (_, k) => k / voices)
  let y = 0
  const gl = Math.SQRT1_2 * (1 - pan), gr = Math.SQRT1_2 * (1 + pan)
  for (let i = 0; i < len && start + i < L.length; i++) {
    const t = i / SR
    let env = t < a ? t / a : t < a + d ? 1 - (1 - s) * ((t - a) / d) : t < dur ? s : s * Math.max(0, 1 - (t - dur) / r)
    let x = 0
    for (let k = 0; k < voices; k++) {
      const det = voices > 1 ? (k / (voices - 1) - 0.5) * 2 * detune : 0
      const f = (glide ? freq * (1 + glide * Math.exp(-t * 30)) : freq) * Math.pow(2, det / 1200) * (1 + vib * Math.sin(2 * Math.PI * 5.5 * t))
      phases[k] += f / SR
      x += osc[wave](phases[k] % 1)
    }
    x /= voices
    y += lp * (x - y)
    const v = y * env * amp
    if (start + i >= 0) { L[start + i] += v * gl; R[start + i] += v * gr }
  }
}

function noiseHit([L, R], t0, dur, { amp = 0.2, hp = 0, lp = 0, decay = 30, pan = 0 } = {}) {
  const start = Math.floor(t0 * SR)
  const a = lp ? 1 - Math.exp((-2 * Math.PI * lp) / SR) : 1
  const h = hp ? 1 - Math.exp((-2 * Math.PI * hp) / SR) : 0
  let yl = 0, yh = 0
  for (let i = 0; i < dur * SR && start + i < L.length; i++) {
    const t = i / SR
    let x = rnd()
    yl += a * (x - yl); x = yl
    if (hp) { yh += h * (x - yh); x = x - yh }
    const v = x * amp * Math.exp(-t * decay)
    L[start + i] += v * (1 - pan) * 0.7; R[start + i] += v * (1 + pan) * 0.7
  }
}

function kick(b, t0, amp = 0.9) {
  const [L, R] = b
  const start = Math.floor(t0 * SR)
  let p = 0
  for (let i = 0; i < 0.45 * SR && start + i < L.length; i++) {
    const t = i / SR
    p += (45 + 85 * Math.exp(-t * 28)) / SR
    const v = Math.sin(2 * Math.PI * p) * Math.exp(-t * 7) * amp + (i < 60 ? rnd() * 0.25 * (1 - i / 60) : 0)
    L[start + i] += v; R[start + i] += v
  }
}

/** Schroeder reverb (4 combs + 2 allpasses per channel). */
function reverb([L, R], mix = 0.25, size = 1) {
  const out = [new Float32Array(L.length), new Float32Array(R.length)]
  ;[L, R].forEach((x, ch) => {
    const combs = [1557, 1617, 1491, 1422].map((n) => Math.floor((n + ch * 23) * size))
    const y = new Float32Array(x.length)
    for (const n of combs) {
      const d = new Float32Array(n); let idx = 0, f = 0
      for (let i = 0; i < x.length; i++) { const o = d[idx]; f = o * 0.8 + f * 0.2; d[idx] = x[i] + f * 0.84; idx = (idx + 1) % n; y[i] += o * 0.25 }
    }
    for (const n of [225, 556]) {
      const d = new Float32Array(n); let idx = 0
      for (let i = 0; i < y.length; i++) { const o = d[idx]; const v = y[i] + o * 0.5; d[idx] = v; y[i] = o - v * 0.5; idx = (idx + 1) % n }
    }
    for (let i = 0; i < x.length; i++) out[ch][i] = y[i] * mix
  })
  return out
}
const mixInto = (dst, src, g = 1) => { for (let c = 0; c < 2; c++) for (let i = 0; i < dst[c].length; i++) dst[c][i] += src[c][i] * g }

// ---------------------------------------------------------------- music
const DUR = 91
const BAR = 2, BEAT = 0.5, S16 = 0.125
const CHORDS = [
  { root: 45, tones: [57, 60, 64] }, // Am
  { root: 41, tones: [53, 57, 60] }, // F
  { root: 48, tones: [55, 60, 64] }, // C
  { root: 43, tones: [55, 59, 62] }, // G
]
const chordAt = (bar) => CHORDS[bar % 4]
const drums = buf(DUR), music = buf(DUR), send = buf(DUR)
const duck = new Float32Array(drums[0].length).fill(1)
const addDuck = (t0) => { const s = Math.floor(t0 * SR); for (let i = 0; i < 0.3 * SR && s + i < duck.length; i++) duck[s + i] = Math.min(duck[s + i], 0.45 + 0.55 * (i / (0.3 * SR))) }

const FULL_FROM = 6, BIG_FROM = 37, OUTRO_FROM = 43 // bars
for (let bar = 0; bar < 46; bar++) {
  const t = bar * BAR
  const c = chordAt(bar)
  const final = bar >= OUTRO_FROM
  // pad: always (final bar holds Am to the end)
  if (bar <= OUTRO_FROM) {
    const ch = final ? CHORDS[0] : c
    const dur = final ? DUR - t - 0.3 : BAR
    for (const n of ch.tones) voice(music, t, dur, midi(n), { wave: 'saw', voices: 3, detune: 14, amp: final ? 0.1 : 0.05, a: final ? 0.05 : 0.35, d: 0.4, s: 0.85, r: final ? 2.5 : 0.6, cut: final ? 1600 : 1100, pan: (n % 3 - 1) * 0.4 })
    for (const n of ch.tones) voice(send, t, dur, midi(n), { wave: 'saw', voices: 2, detune: 10, amp: 0.03, a: 0.4, s: 0.9, r: 1.2, cut: 900 })
  }
  if (final) continue
  // arpeggio from bar 1: 16ths up/down over two octaves
  if (bar >= 1) {
    const notes = [...c.tones, ...c.tones.map((n) => n + 12)]
    const order = [0, 1, 2, 3, 4, 5, 4, 3, 2, 1, 2, 3, 4, 5, 4, 2]
    for (let k = 0; k < 16; k++) {
      const n = notes[order[k]]
      const accent = k % 4 === 0 ? 1 : 0.7
      const amp = (bar < FULL_FROM ? 0.06 : 0.075) * accent
      voice(music, t + k * S16, 0.08, midi(n), { wave: 'tri', amp, a: 0.002, d: 0.12, s: 0, r: 0.05, pan: k % 2 ? 0.35 : -0.35 })
      voice(send, t + k * S16, 0.08, midi(n), { wave: 'tri', amp: amp * 0.8, a: 0.002, d: 0.12, s: 0, r: 0.05 })
      // dotted-eighth echo
      voice(music, t + k * S16 + 0.375, 0.08, midi(n), { wave: 'tri', amp: amp * 0.3, a: 0.002, d: 0.1, s: 0, r: 0.05, pan: k % 2 ? -0.6 : 0.6 })
    }
  }
  // bass
  if (bar >= 2) {
    const eighths = bar >= FULL_FROM
    const steps = eighths ? 8 : 2
    for (let k = 0; k < steps; k++) {
      const len = eighths ? 0.22 : 0.9
      const oct = eighths && k % 2 === 1 ? 12 : 0
      voice(music, t + k * (BAR / steps), len, midi(c.root - 12 + oct), { wave: 'saw', amp: 0.16, a: 0.004, d: 0.15, s: 0.6, r: 0.06, cut: 380, glide: 0.02 })
      voice(music, t + k * (BAR / steps), len, midi(c.root - 12), { wave: 'sine', amp: 0.16, a: 0.004, d: 0.2, s: 0.7, r: 0.08 })
    }
  }
  // drums
  if (bar >= 2 && bar < FULL_FROM) {
    for (const b of [0, 2]) { kick(drums, t + b * BEAT, 0.6); addDuck(t + b * BEAT) }
    for (let k = 0; k < 4; k++) noiseHit(drums, t + k * BEAT + 0.25, 0.05, { amp: 0.05, hp: 7000, decay: 70, pan: 0.3 })
  }
  if (bar >= FULL_FROM) {
    const big = bar >= BIG_FROM
    for (let b = 0; b < 4; b++) { kick(drums, t + b * BEAT, 0.85); addDuck(t + b * BEAT) }
    for (let k = 0; k < 8; k++) {
      const off = k % 2 === 1
      noiseHit(drums, t + k * 0.25, off && big ? 0.18 : 0.05, { amp: off ? 0.09 : 0.04, hp: 7500, decay: off && big ? 18 : 70, pan: off ? 0.3 : -0.3 })
    }
    for (const b of [1, 3]) { noiseHit(drums, t + b * BEAT, 0.2, { amp: 0.3, lp: 3500, hp: 900, decay: 22 }); noiseHit(send, t + b * BEAT, 0.2, { amp: 0.12, lp: 3500, hp: 900, decay: 18 }) }
    // fills before section changes
    if ([21, 36, 42].includes(bar)) for (let k = 0; k < 8; k++) noiseHit(drums, t + 1 + k * S16, 0.1, { amp: 0.08 + k * 0.025, lp: 4000, hp: 700, decay: 30 })
  }
  // lead melody in the big section
  if (bar >= BIG_FROM) {
    const phrase = [[0, 76, 0.5], [0.5, 74, 0.25], [0.75, 72, 0.25], [1, 69, 0.75], [1.75, 72, 0.25]]
    const shift = { 0: 0, 1: -3, 2: 0, 3: -2 }[bar % 4]
    for (const [o, n, l] of phrase) {
      voice(music, t + o, l * 0.9, midi(n + shift), { wave: 'sq', amp: 0.035, a: 0.01, d: 0.1, s: 0.7, r: 0.12, cut: 2600, vib: 0.004, pan: 0.15 })
      voice(send, t + o, l * 0.9, midi(n + shift), { wave: 'tri', amp: 0.05, a: 0.01, d: 0.1, s: 0.7, r: 0.2 })
    }
  }
}
// intro swell into the logo hit (frame 24 = 0.8 s) and the outro hit (outro scene starts 86 s; logo at +16 frames)
for (let i = 0; i < 0.8 * SR; i++) { const t = i / SR; const v = rnd() * 0.12 * (t / 0.8) ** 2; music[0][i] += v; music[1][i] += v }
kick(drums, 0.8, 1); kick(drums, 86.55, 1)
// sidechain the music bus, add reverb, master
for (let c = 0; c < 2; c++) for (let i = 0; i < duck.length; i++) music[c][i] *= duck[i]
const master = buf(DUR)
mixInto(master, music, 1)
mixInto(master, drums, 0.9)
mixInto(master, reverb(send, 1, 1.15), 0.9)
mixInto(master, reverb(music, 0.12), 1)
for (let c = 0; c < 2; c++) for (let i = 0; i < master[c].length; i++) {
  const t = i / SR
  const fade = Math.min(1, t / 0.05, (DUR - t) / 2.5)
  master[c][i] = Math.tanh(master[c][i] * 1.4) * Math.max(0, fade)
}
writeWav('music.wav', master, 0.85)

// ---------------------------------------------------------------- sound effects
{ // whoosh: band-limited noise swept up then down
  const b = buf(0.7); const [L, R] = b; let y = 0, yh = 0
  for (let i = 0; i < L.length; i++) {
    const t = i / L.length
    const cut = 300 + 5000 * Math.sin(Math.PI * t) ** 2
    const a = 1 - Math.exp((-2 * Math.PI * cut) / SR); y += a * (rnd() - y); yh += 0.02 * (y - yh)
    const v = (y - yh) * Math.sin(Math.PI * t) ** 1.5
    L[i] = v * (1 - t * 0.6); R[i] = v * (0.4 + t * 0.6)
  }
  writeWav('whoosh.wav', b, 0.7)
}
{ // click: short tick + body
  const b = buf(0.08)
  noiseHit(b, 0, 0.01, { amp: 0.8, hp: 3000, decay: 400 })
  voice(b, 0, 0.02, 1800, { wave: 'sine', amp: 0.5, a: 0.001, d: 0.03, s: 0, r: 0.01 })
  writeWav('click.wav', b, 0.6)
}
{ // typing: ~30 keystrokes per second for 2.2 s with natural jitter
  const b = buf(2.3)
  for (let t = 0.02; t < 2.15; t += 1 / 30 + rnd() * 0.008) {
    noiseHit(b, t, 0.025, { amp: 0.5 + rnd() * 0.15, hp: 2000, lp: 9000, decay: 260, pan: rnd() * 0.3 })
    voice(b, t, 0.01, 900 + rnd() * 200, { wave: 'sine', amp: 0.15, a: 0.001, d: 0.015, s: 0, r: 0.005 })
  }
  writeWav('typing.wav', b, 0.5)
}
{ // pop: soft UI blip (rising)
  const b = buf(0.25)
  voice(b, 0, 0.05, 880, { wave: 'sine', amp: 0.6, a: 0.002, d: 0.12, s: 0, r: 0.05, glide: -0.35 })
  voice(b, 0, 0.05, 1320, { wave: 'sine', amp: 0.2, a: 0.002, d: 0.08, s: 0, r: 0.03 })
  writeWav('pop.wav', b, 0.5)
}
{ // ding: success chime (A major-ish bell)
  const b = buf(1.6)
  for (const [n, a] of [[81, 0.5], [85, 0.3], [88, 0.25], [93, 0.12]]) voice(b, 0, 0.02, midi(n), { wave: 'sine', amp: a, a: 0.002, d: 1.3, s: 0, r: 0.2, pan: (n % 2) * 0.2 })
  mixInto(b, reverb(b, 0.4))
  writeWav('ding.wav', b, 0.6)
}
{ // impact: sub boom + noise burst + reverb tail
  const b = buf(2.2)
  kick(b, 0, 1)
  noiseHit(b, 0, 0.6, { amp: 0.5, lp: 2500, decay: 7 })
  voice(b, 0, 0.1, 55, { wave: 'sine', amp: 0.8, a: 0.002, d: 1.2, s: 0, r: 0.3 })
  mixInto(b, reverb(b, 0.5, 1.3))
  writeWav('impact.wav', b, 0.8)
}
{ // riser for the LOD counters / reveals
  const b = buf(1.2); const [L, R] = b; let p = 0
  for (let i = 0; i < L.length; i++) {
    const t = i / L.length
    p += (200 + 1200 * t * t) / SR
    const v = (osc.saw(p % 1) * 0.15 + rnd() * 0.25 * t) * t * t
    L[i] = v; R[i] = v
  }
  writeWav('riser.wav', b, 0.5)
}
