import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { Backdrop, C, clamp, ease, Kicker } from "../theme";

const Card = ({ src, label, delay, from }: { src: string; label: string; delay: number; from: number }) => {
  const frame = useCurrentFrame();
  return (
    <div
      style={{
        width: 620,
        height: 620,
        borderRadius: 32,
        background: "linear-gradient(180deg, rgba(36,37,45,0.92), rgba(18,19,24,0.92))",
        border: `1px solid ${C.border}`,
        boxShadow: "0 40px 100px rgba(0,0,0,0.55)",
        position: "relative",
        overflow: "hidden",
        opacity: interpolate(frame, [delay, delay + 12], [0, 1], clamp),
        translate: `${interpolate(frame, [delay, delay + 22], [from, 0], { ...clamp, easing: ease })}px 0`,
        rotate: `${interpolate(frame, [delay, delay + 22], [from > 0 ? 4 : -4, 0], { ...clamp, easing: ease })}deg`,
      }}
    >
      <Img src={staticFile(src)} style={{ position: "absolute", inset: 30, width: 560, height: 520, objectFit: "contain" }} />
      <div style={{ position: "absolute", left: 30, bottom: 24, fontSize: 26, color: C.amberHi, fontWeight: 600, letterSpacing: "0.08em", textTransform: "uppercase" }}>{label}</div>
    </div>
  );
};

/** A sketch goes in; an AI-planned, Blender-built harvesting tool comes out. */
export const Reference = () => {
  const frame = useCurrentFrame();
  const beam = interpolate(frame, [30, 60], [0, 1], { ...clamp, easing: ease });
  return (
    <Backdrop>
      <AbsoluteFill style={{ alignItems: "center", paddingTop: 70 }}>
        <Kicker>Reference image → 3D</Kicker>
        <div style={{ marginTop: 50, display: "flex", alignItems: "center", gap: 60 }}>
          <Card src="renders/t2_reference.png" label="Your sketch" delay={4} from={-200} />
          <div style={{ position: "relative", width: 200, height: 12 }}>
            <div style={{ position: "absolute", inset: 0, borderRadius: 6, background: "rgba(255,255,255,0.06)" }} />
            <div style={{ position: "absolute", top: 0, bottom: 0, left: 0, width: `${beam * 100}%`, borderRadius: 6, background: `linear-gradient(90deg, ${C.amberLo}, ${C.amberHi})`, boxShadow: `0 0 30px ${C.amber}` }} />
            <div style={{ position: "absolute", top: -60, width: 200, textAlign: "center", fontSize: 22, color: C.dim, opacity: beam }}>AI agents</div>
          </div>
          <Card src="renders/t2_pickaxe_three_quarter.png" label="Game-ready tool" delay={50} from={200} />
        </div>
        <div style={{ marginTop: 40, fontSize: 30, color: C.dim, opacity: interpolate(frame, [70, 86], [0, 1], clamp) }}>
          Planned by AI · built from a validated toolkit · reviewed against your reference
        </div>
      </AbsoluteFill>
    </Backdrop>
  );
};
