import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { Backdrop, C, clamp, ease, Headline, mono } from "../theme";

const TIERS: [string, string, string][] = [
  ["t9_wooden", "Wooden", "#b07a45"],
  ["t9_iron", "Iron", "#9aa3ad"],
  ["t9_gold", "Gold", "#f2c14e"],
  ["t9_legendary", "Legendary", "#ff6b3d"],
];

/** Equipment progression: one mesh, four tiers, identical geometry hash. */
export const Tiers = () => {
  const frame = useCurrentFrame();
  return (
    <Backdrop>
      <AbsoluteFill style={{ alignItems: "center", paddingTop: 90 }}>
        <Headline text="Level up your loot." size={88} accent={["loot."]} />
        <div style={{ marginTop: 10, fontSize: 28, color: C.dim, opacity: interpolate(frame, [10, 24], [0, 1], clamp) }}>
          Progression tiers and material variants — the geometry stays locked.
        </div>
        <div style={{ marginTop: 60, display: "flex", gap: 34, alignItems: "flex-end" }}>
          {TIERS.map(([file, name, color], i) => {
            const t = 16 + i * 10;
            return (
              <div key={file} style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 18 }}>
                <div
                  style={{
                    width: 380,
                    height: 380,
                    position: "relative",
                    translate: `0 ${interpolate(frame, [t, t + 22], [140, 0], { ...clamp, easing: ease }) - i * 14}px`,
                    opacity: interpolate(frame, [t, t + 10], [0, 1], clamp),
                  }}
                >
                  <div style={{ position: "absolute", left: 60, right: 60, bottom: 20, height: 50, borderRadius: "50%", background: `radial-gradient(ellipse, ${color}55, transparent 70%)` }} />
                  <Img src={staticFile(`renders/${file}.png`)} style={{ position: "absolute", inset: 0, width: 380, height: 380, objectFit: "contain" }} />
                </div>
                <div style={{ fontSize: 30, fontWeight: 700, color, opacity: interpolate(frame, [t + 8, t + 18], [0, 1], clamp) }}>{name}</div>
              </div>
            );
          })}
        </div>
        <div
          style={{
            marginTop: 30,
            fontFamily: mono,
            fontSize: 24,
            color: C.green,
            padding: "12px 24px",
            borderRadius: 12,
            border: "1px solid rgba(74,222,128,0.35)",
            background: "rgba(74,222,128,0.07)",
            opacity: interpolate(frame, [70, 84], [0, 1], clamp),
          }}
        >
          ✓ geometry hash identical · UVs identical · 4 / 4 tiers
        </div>
      </AbsoluteFill>
    </Backdrop>
  );
};
