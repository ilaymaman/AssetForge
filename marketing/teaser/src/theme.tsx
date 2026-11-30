import { loadFont } from "@remotion/google-fonts/Inter";
import { loadFont as loadMono } from "@remotion/google-fonts/JetBrainsMono";
import type { CSSProperties, ReactNode } from "react";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";

export const { fontFamily } = loadFont("normal", { weights: ["400", "500", "600", "700", "800"], subsets: ["latin"] });
export const { fontFamily: mono } = loadMono("normal", { weights: ["400", "600"], subsets: ["latin"] });

export const C = {
  bg: "#0b0c10",
  panel: "#16171d",
  border: "rgba(255,255,255,0.08)",
  ink: "#f2efe9",
  dim: "#9b978f",
  amber: "#f5a524",
  amberHi: "#ffc35a",
  amberLo: "#e8801a",
  green: "#4ade80",
};

export const ease = Easing.bezier(0.16, 1, 0.3, 1);
export const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

/** Animated studio backdrop: deep charcoal, drifting amber glow, perspective grid floor. */
export const Backdrop = ({ glow = 1, children }: { glow?: number; children?: ReactNode }) => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg, fontFamily, overflow: "hidden" }}>
      <div
        style={{
          position: "absolute",
          width: 1400,
          height: 1400,
          borderRadius: "50%",
          left: -300 + Math.sin(frame / 70) * 120,
          top: 200 + Math.cos(frame / 90) * 80,
          background: "radial-gradient(circle, rgba(245,165,36,0.20) 0%, rgba(245,165,36,0) 60%)",
          opacity: glow,
        }}
      />
      <div
        style={{
          position: "absolute",
          width: 1100,
          height: 1100,
          borderRadius: "50%",
          right: -380 + Math.cos(frame / 80) * 90,
          top: -420,
          background: "radial-gradient(circle, rgba(99,102,241,0.10) 0%, rgba(99,102,241,0) 60%)",
        }}
      />
      <div
        style={{
          position: "absolute",
          left: -400,
          right: -400,
          bottom: -260,
          height: 620,
          transform: "perspective(700px) rotateX(62deg)",
          backgroundImage:
            "linear-gradient(rgba(245,165,36,0.10) 1px, transparent 1px), linear-gradient(90deg, rgba(245,165,36,0.10) 1px, transparent 1px)",
          backgroundSize: "64px 64px",
          backgroundPosition: `0px ${(frame * 1.6) % 64}px`,
          maskImage: "linear-gradient(to top, black 10%, transparent 85%)",
          WebkitMaskImage: "linear-gradient(to top, black 10%, transparent 85%)",
        }}
      />
      {children}
      <AbsoluteFill style={{ background: "radial-gradient(ellipse at center, transparent 55%, rgba(0,0,0,0.55) 100%)", pointerEvents: "none" }} />
    </AbsoluteFill>
  );
};

/** Word-by-word rising headline. */
export const Headline = ({ text, delay = 0, size = 96, style, accent }: { text: string; delay?: number; size?: number; style?: CSSProperties; accent?: string[] }) => {
  const frame = useCurrentFrame();
  const words = text.split(" ");
  return (
    <div style={{ display: "flex", flexWrap: "wrap", justifyContent: "center", gap: `0 ${size * 0.26}px`, fontWeight: 800, fontSize: size, letterSpacing: "-0.03em", lineHeight: 1.05, color: C.ink, ...style }}>
      {words.map((w, i) => {
        const t = delay + i * 3;
        const strip = (x: string) => x.replace(/[.,!]/g, "");
        const hit = accent?.some((a) => strip(a) === strip(w));
        return (
          <span key={i} style={{ overflow: "hidden", display: "inline-block", paddingBottom: size * 0.08 }}>
            <span
              style={{
                display: "inline-block",
                translate: `0 ${interpolate(frame, [t, t + 16], [110, 0], { ...clamp, easing: ease })}%`,
                opacity: interpolate(frame, [t, t + 10], [0, 1], clamp),
                background: hit ? `linear-gradient(180deg, ${C.amberHi}, ${C.amberLo})` : undefined,
                WebkitBackgroundClip: hit ? "text" : undefined,
                color: hit ? "transparent" : undefined,
              }}
            >
              {w}
            </span>
          </span>
        );
      })}
    </div>
  );
};

export const Kicker = ({ children, delay = 0 }: { children: ReactNode; delay?: number }) => {
  const frame = useCurrentFrame();
  return (
    <div
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: 12,
        padding: "10px 22px",
        borderRadius: 999,
        border: `1px solid rgba(245,165,36,0.45)`,
        background: "rgba(245,165,36,0.08)",
        color: C.amberHi,
        fontSize: 26,
        fontWeight: 600,
        letterSpacing: "0.12em",
        textTransform: "uppercase",
        opacity: interpolate(frame, [delay, delay + 12], [0, 1], clamp),
        translate: `0 ${interpolate(frame, [delay, delay + 16], [20, 0], { ...clamp, easing: ease })}px`,
      }}
    >
      <span style={{ width: 10, height: 10, borderRadius: 5, background: C.amber, boxShadow: `0 0 14px ${C.amber}` }} />
      {children}
    </div>
  );
};

export const useAppear = (delay: number, dur = 18) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  void fps;
  return interpolate(frame, [delay, delay + dur], [0, 1], { ...clamp, easing: ease });
};
