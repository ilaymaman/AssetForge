import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { Backdrop, C, clamp, ease, Kicker, mono } from "../theme";

const PROMPT = "a stylized treasure chest with gold trim and a ruby";
const STAGES = ["Plan", "Model", "UV", "Texture", "Bake", "Render", "Validate", "AI Review", "Export"];

/** The prompt types itself, Generate is pressed, the real pipeline stages light up. */
export const Prompt = () => {
  const frame = useCurrentFrame();
  const typed = Math.floor(interpolate(frame, [14, 70], [0, PROMPT.length], clamp));
  const press = interpolate(frame, [76, 80, 86], [1, 0.94, 1], clamp);
  const lift = interpolate(frame, [0, 18], [40, 0], { ...clamp, easing: ease });
  return (
    <Backdrop>
      <AbsoluteFill style={{ alignItems: "center", paddingTop: 120 }}>
        <Kicker>Text to game-ready 3D</Kicker>
        <div
          style={{
            marginTop: 50,
            width: 1300,
            padding: "40px 48px",
            borderRadius: 28,
            background: "linear-gradient(180deg, rgba(30,31,38,0.95), rgba(20,21,26,0.95))",
            border: `1px solid ${C.border}`,
            boxShadow: "0 40px 120px rgba(0,0,0,0.6), inset 0 1px 0 rgba(255,255,255,0.06)",
            translate: `0 ${lift}px`,
            opacity: interpolate(frame, [0, 12], [0, 1], clamp),
          }}
        >
          <div style={{ fontSize: 24, color: C.dim, fontWeight: 500 }}>Describe the asset you want to create</div>
          <div style={{ marginTop: 18, fontSize: 54, fontWeight: 600, color: C.ink, minHeight: 70, letterSpacing: "-0.01em" }}>
            {PROMPT.slice(0, typed)}
            <span style={{ display: "inline-block", width: 4, height: 56, marginLeft: 6, translate: "0 8px", background: C.amber, opacity: Math.floor(frame / 8) % 2 === 0 || typed < PROMPT.length ? 1 : 0 }} />
          </div>
          <div style={{ marginTop: 36, display: "flex", gap: 16, alignItems: "center" }}>
            {["Stylized", "Roblox", "Standard"].map((t) => (
              <div key={t} style={{ padding: "12px 22px", borderRadius: 14, border: `1px solid ${C.border}`, color: C.ink, fontSize: 24, background: "rgba(255,255,255,0.03)" }}>{t}</div>
            ))}
            <div style={{ flex: 1 }} />
            <div
              style={{
                padding: "18px 44px",
                borderRadius: 16,
                fontSize: 30,
                fontWeight: 700,
                color: "#1c1408",
                background: `linear-gradient(180deg, ${C.amberHi}, ${C.amber})`,
                boxShadow: `0 0 ${interpolate(frame, [78, 90, 110], [0, 60, 24], clamp)}px rgba(245,165,36,0.8)`,
                scale: press,
              }}
            >
              ✦ Generate
            </div>
          </div>
        </div>
        <div style={{ marginTop: 70, display: "flex", gap: 14 }}>
          {STAGES.map((s, i) => {
            const t = 86 + i * 6;
            const on = interpolate(frame, [t, t + 8], [0, 1], clamp);
            return (
              <div
                key={s}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 10,
                  padding: "14px 22px",
                  borderRadius: 999,
                  fontSize: 24,
                  fontWeight: 600,
                  fontFamily: mono,
                  color: on > 0.5 ? "#1c1408" : C.dim,
                  background: on > 0.5 ? C.amber : "rgba(255,255,255,0.04)",
                  border: `1px solid ${on > 0.5 ? C.amber : C.border}`,
                  boxShadow: on > 0.5 ? `0 0 24px rgba(245,165,36,${0.5 * on})` : "none",
                  scale: interpolate(frame, [t, t + 5, t + 10], [1, 1.12, 1], clamp),
                }}
              >
                {on > 0.5 ? "✓" : "○"} {s}
              </div>
            );
          })}
        </div>
        <div style={{ marginTop: 34, fontSize: 26, color: C.dim, opacity: interpolate(frame, [120, 134], [0, 1], clamp) }}>
          Real geometry. Built in Blender. No fake progress bars.
        </div>
      </AbsoluteFill>
    </Backdrop>
  );
};
