import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { Backdrop, C, clamp, ease } from "../theme";

const ITEMS: [string, string][] = [
  ["7", "AI providers — Claude, Codex, Antigravity, Ollama & more"],
  ["28", "procedural modeling ops — AI writes plans, never code"],
  ["4", "baked PBR maps per asset, 5 studio renders + wireframe"],
  ["15", "measured checks + AI visual review & auto-repair"],
  ["23", "workflow node types · 15 ready-made pipelines"],
  ["100%", "local-first — your assets and keys never leave your PC"],
];

/** Rapid-fire numbers. */
export const Features = () => {
  const frame = useCurrentFrame();
  return (
    <Backdrop>
      <AbsoluteFill style={{ justifyContent: "center", paddingLeft: 200, gap: 26 }}>
        {ITEMS.map(([n, text], i) => {
          const t = 4 + i * 14;
          return (
            <div
              key={n + text}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 36,
                opacity: interpolate(frame, [t, t + 10], [0, 1], clamp),
                translate: `${interpolate(frame, [t, t + 20], [-120, 0], { ...clamp, easing: ease })}px 0`,
              }}
            >
              <div style={{ width: 230, textAlign: "right", fontSize: 92, fontWeight: 800, letterSpacing: "-0.04em", background: `linear-gradient(180deg, ${C.amberHi}, ${C.amberLo})`, WebkitBackgroundClip: "text", color: "transparent" }}>{n}</div>
              <div style={{ fontSize: 40, color: C.ink, fontWeight: 600, letterSpacing: "-0.01em" }}>{text}</div>
            </div>
          );
        })}
      </AbsoluteFill>
    </Backdrop>
  );
};
