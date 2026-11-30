import type { CSSProperties, ReactNode } from "react";
import { Audio } from "@remotion/media";
import { AbsoluteFill, Img, interpolate, Sequence, staticFile, useCurrentFrame } from "remotion";
import { Backdrop, C, clamp, ease, fontFamily, Headline, Kicker } from "../theme";

/** One-shot sound effect at a local frame (files are synthesized by tools/make-audio.mjs). */
export const Sfx = ({ at, name, volume = 0.5, frames = 75 }: { at: number; name: "click" | "pop" | "ding" | "impact" | "riser" | "typing" | "whoosh"; volume?: number; frames?: number }) => (
  <Sequence from={Math.max(0, Math.round(at))} durationInFrames={frames} layout="none" name={`sfx ${name}`}>
    <Audio src={staticFile(`audio/${name}.wav`)} volume={volume} />
  </Sequence>
);

/** Screenshot coordinates are the app's real 1920×1080 pixels. */
export type Rect = [number, number, number, number];
export type Cam = { f: number; x: number; y: number; z: number };

const lerpKeys = (frame: number, keys: Cam[]) => {
  if (frame <= keys[0].f) return keys[0];
  for (let i = 1; i < keys.length; i++) {
    const a = keys[i - 1];
    const b = keys[i];
    if (frame <= b.f) {
      const t = interpolate(frame, [a.f, b.f], [0, 1], { ...clamp, easing: ease });
      return { f: frame, x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t, z: a.z + (b.z - a.z) * t };
    }
  }
  return keys[keys.length - 1];
};

/** Context so overlays inside the window can counter-scale (cursor, labels). */
let currentZoom = 1;

/**
 * A framed app window showing real screenshots, with a smooth camera (zoom/pan to points of interest).
 * `shots` crossfade on their frame numbers; children are drawn in screenshot coordinates and move with the camera.
 */
export const AppWindow = ({ shots, cam, width = 1440, top = 230, children, style }: { shots: { f: number; src: string }[]; cam: Cam[]; width?: number; top?: number; children?: ReactNode; style?: CSSProperties }) => {
  const frame = useCurrentFrame();
  const height = (width * 1080) / 1920;
  const k = width / 1920;
  const c = lerpKeys(frame, cam);
  currentZoom = c.z * k;
  const enter = interpolate(frame, [0, 22], [0, 1], { ...clamp, easing: ease });
  return (
    <div
      style={{
        position: "absolute",
        left: (1920 - width) / 2,
        top,
        width,
        height,
        borderRadius: 20,
        overflow: "hidden",
        border: "1px solid rgba(245,165,36,0.35)",
        boxShadow: "0 50px 140px rgba(0,0,0,0.75), 0 0 90px rgba(245,165,36,0.12)",
        opacity: enter,
        translate: `0 ${(1 - enter) * 80}px`,
        scale: 0.94 + 0.06 * enter,
        background: "#0b0c10",
        ...style,
      }}
    >
      <div style={{ position: "absolute", left: 0, top: 0, width: 1920, height: 1080, transformOrigin: "0 0", transform: `translate(${width / 2}px, ${height / 2}px) scale(${c.z * k}) translate(${-c.x}px, ${-c.y}px)` }}>
        {shots.map((s, i) => {
          const next = shots[i + 1];
          const o = i === 0 ? 1 : interpolate(frame, [s.f, s.f + 8], [0, 1], clamp);
          const gone = next ? interpolate(frame, [next.f + 8, next.f + 9], [1, 0], clamp) : 1;
          return <Img key={s.src + i} src={staticFile(`showcase/${s.src}.png`)} style={{ position: "absolute", inset: 0, width: 1920, height: 1080, opacity: o * gone }} />;
        })}
        {children}
      </div>
    </div>
  );
};

/** Pulsing amber outline around a UI element. */
export const Highlight = ({ r, from, to = 9999, pad = 8, radius = 12 }: { r?: Rect | null; from: number; to?: number; pad?: number; radius?: number }) => {
  const frame = useCurrentFrame();
  if (!r) return null;
  const o = interpolate(frame, [from, from + 8, to, to + 8], [0, 1, 1, 0], clamp);
  const pulse = 0.5 + 0.5 * Math.sin((frame - from) / 5);
  return (
    <div
      style={{
        position: "absolute",
        left: r[0] - pad,
        top: r[1] - pad,
        width: r[2] + pad * 2,
        height: r[3] + pad * 2,
        borderRadius: radius,
        border: `3px solid ${C.amber}`,
        boxShadow: `0 0 ${18 + pulse * 22}px rgba(245,165,36,${0.45 + pulse * 0.3}), inset 0 0 20px rgba(245,165,36,0.15)`,
        opacity: o,
        scale: interpolate(frame, [from, from + 10], [1.12, 1], { ...clamp, easing: ease }),
      }}
    >
      <Sfx at={from} name="pop" volume={0.22} frames={10} />
    </div>
  );
};

/** Mouse pointer gliding between points; `click` points get a ripple. Coordinates are screenshot pixels. */
export const Cursor = ({ path }: { path: { f: number; x: number; y: number; click?: boolean }[] }) => {
  const frame = useCurrentFrame();
  const p = lerpKeys(frame, path.map((q) => ({ f: q.f, x: q.x, y: q.y, z: 1 })));
  const s = 1 / currentZoom;
  const show = interpolate(frame, [path[0].f - 6, path[0].f], [0, 1], clamp);
  return (
    <>
      {path.filter((q) => q.click).map((q) => <Sfx key={`c${q.f}`} at={q.f} name="click" volume={0.55} frames={6} />)}
      {path.filter((q) => q.click).map((q) => {
        const t = frame - q.f;
        if (t < 0 || t > 18) return null;
        return <div key={q.f} style={{ position: "absolute", left: q.x, top: q.y, width: 0, height: 0 }}><div style={{ position: "absolute", left: -30 * s, top: -30 * s, width: 60 * s, height: 60 * s, borderRadius: "50%", border: `${3 * s}px solid ${C.amberHi}`, scale: interpolate(t, [0, 18], [0.3, 1.4]), opacity: interpolate(t, [0, 18], [1, 0]) }} /></div>;
      })}
      <svg width={30 * s} height={30 * s} viewBox="0 0 24 24" style={{ position: "absolute", left: p.x - 3 * s, top: p.y - 2 * s, opacity: show, filter: "drop-shadow(0 3px 6px rgba(0,0,0,0.6))", scale: path.some((q) => q.click && frame - q.f >= 0 && frame - q.f < 6) ? 0.85 : 1 }}>
        <path d="M4 2 L4 20 L9 15.5 L12.5 22 L15.5 20.6 L12.2 14.2 L19 14 Z" fill="#fff" stroke="#111" strokeWidth={1.4} strokeLinejoin="round" />
      </svg>
    </>
  );
};

/** Text typed into a field (covers the placeholder with the field colour). */
export const Typing = ({ r, text, from, cps = 26, bg = "#0f1014", size = 15 }: { r?: Rect | null; text: string; from: number; cps?: number; bg?: string; size?: number }) => {
  const frame = useCurrentFrame();
  if (!r) return null;
  const n = Math.max(0, Math.floor(((frame - from) / 30) * cps));
  const sound = <Sfx at={from} name="typing" volume={0.45} frames={Math.ceil((text.length / cps) * 30) + 4} />;
  if (frame < from) return sound;
  const caret = Math.floor(frame / 8) % 2 === 0 || n < text.length;
  return (
    <div style={{ position: "absolute", left: r[0] + 2, top: r[1] + 2, width: r[2] - 4, height: r[3] - 4, background: bg, borderRadius: 10, padding: "10px 12px", fontFamily, fontSize: size, lineHeight: 1.45, color: C.ink }}>
      {sound}
      {text.slice(0, n)}
      <span style={{ display: "inline-block", width: 2, height: size + 2, marginLeft: 1, translate: "0 3px", background: caret ? C.amber : "transparent" }} />
    </div>
  );
};

/** Step header: "STEP 2 · GENERATE" pill + big title + one-line explainer. */
export const StepHeader = ({ step, kicker, title, accent, sub }: { step?: number; kicker: string; title: string; accent?: string[]; sub: string }) => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{ alignItems: "center", paddingTop: 34 }}>
      <Kicker>{step ? `Step ${step} · ${kicker}` : kicker}</Kicker>
      <div style={{ marginTop: 18 }}>
        <Headline text={title} size={68} accent={accent} delay={4} />
      </div>
      <div style={{ marginTop: 4, fontSize: 28, color: C.dim, fontWeight: 500, opacity: interpolate(frame, [14, 28], [0, 1], clamp) }}>{sub}</div>
    </AbsoluteFill>
  );
};

/** Small floating label pinned near the window (screen coordinates, not screenshot). */
export const Tip = ({ x, y, from, to = 9999, children, align = "left" }: { x: number; y: number; from: number; to?: number; children: ReactNode; align?: "left" | "right" }) => {
  const frame = useCurrentFrame();
  const o = interpolate(frame, [from, from + 10, to, to + 8], [0, 1, 1, 0], clamp);
  return (
    <div
      style={{
        position: "absolute",
        left: align === "left" ? x : undefined,
        right: align === "right" ? 1920 - x : undefined,
        top: y,
        padding: "14px 22px",
        borderRadius: 16,
        background: "rgba(22,23,29,0.94)",
        border: `1px solid rgba(245,165,36,0.5)`,
        boxShadow: "0 20px 60px rgba(0,0,0,0.6)",
        color: C.ink,
        fontSize: 28,
        fontWeight: 600,
        maxWidth: 560,
        lineHeight: 1.3,
        opacity: o,
        translate: `0 ${interpolate(frame, [from, from + 14], [24, 0], { ...clamp, easing: ease })}px`,
      }}
    >
      <Sfx at={from} name="pop" volume={0.18} frames={10} />
      {children}
    </div>
  );
};

export const Scene = ({ children, glow = 1 }: { children: ReactNode; glow?: number }) => <Backdrop glow={glow}>{children}</Backdrop>;
