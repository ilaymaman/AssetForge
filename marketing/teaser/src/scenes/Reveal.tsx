import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { Model3D } from "../Model3D";
import { Backdrop, C, clamp, ease, mono } from "../theme";

const Stat = ({ label, value, delay }: { label: string; value: string; delay: number }) => {
  const frame = useCurrentFrame();
  return (
    <div
      style={{
        padding: "22px 30px",
        borderRadius: 20,
        background: "rgba(22,23,29,0.85)",
        border: `1px solid ${C.border}`,
        opacity: interpolate(frame, [delay, delay + 12], [0, 1], clamp),
        translate: `${interpolate(frame, [delay, delay + 18], [60, 0], { ...clamp, easing: ease })}px 0`,
      }}
    >
      <div style={{ fontSize: 20, color: C.dim, fontWeight: 500, textTransform: "uppercase", letterSpacing: "0.1em" }}>{label}</div>
      <div style={{ fontSize: 44, color: C.ink, fontWeight: 700, fontFamily: mono, marginTop: 4 }}>{value}</div>
    </div>
  );
};

/** The actual generated chest (GLB from the app) on a live turntable, wireframe dissolving into the baked materials. */
export const Reveal = () => {
  const frame = useCurrentFrame();
  const { height } = useVideoConfig();
  return (
    <Backdrop>
      <AbsoluteFill style={{ left: 40 }}>
        <Model3D file="models/chest.glb" width={1100} height={height} delay={0} wireUntil={50} zoom={7.2} />
      </AbsoluteFill>
      <div style={{ position: "absolute", right: 120, top: 170, width: 560, display: "flex", flexDirection: "column", gap: 18 }}>
        <div style={{ fontSize: 64, fontWeight: 800, color: C.ink, letterSpacing: "-0.03em", lineHeight: 1.05, opacity: interpolate(frame, [4, 18], [0, 1], clamp) }}>
          Forged in <span style={{ color: C.amberHi }}>seconds.</span>
        </div>
        <Stat label="Triangles" value="6,192" delay={22} />
        <Stat label="Technical checks" value="15 / 15 ✓" delay={30} />
        <Stat label="Baked PBR maps" value="color · normal · rough · metal" delay={38} />
        <Stat label="Exports" value="GLB · FBX · BLEND" delay={46} />
      </div>
    </Backdrop>
  );
};
