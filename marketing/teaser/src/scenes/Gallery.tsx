import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { Model3D } from "../Model3D";
import { Backdrop, C, clamp, Headline } from "../theme";

/** Two AI-designed props, live in 3D: the lantern (25 parts) and the Viking shield. */
export const Gallery = () => {
  const frame = useCurrentFrame();
  const label = (t: number) => ({ opacity: interpolate(frame, [t, t + 12], [0, 1], clamp) });
  return (
    <Backdrop>
      <AbsoluteFill style={{ alignItems: "center", paddingTop: 70 }}>
        <Headline text="Designed by AI. Built in Blender." size={76} accent={["AI.", "Blender."]} />
      </AbsoluteFill>
      <div style={{ position: "absolute", left: 60, top: 220 }}>
        <Model3D file="models/lantern.glb" width={900} height={760} delay={6} speed={0.026} zoom={4.4} />
      </div>
      <div style={{ position: "absolute", right: 60, top: 220 }}>
        <Model3D file="models/shield.glb" width={900} height={760} delay={14} speed={-0.022} zoom={4.4} />
      </div>
      <div style={{ position: "absolute", left: 60, width: 900, top: 960, textAlign: "center", fontSize: 28, color: C.ink, fontWeight: 600, ...label(20) }}>
        Glowing fantasy lantern <span style={{ color: C.dim, fontWeight: 400 }}>· 11,968 tris · 15/15</span>
      </div>
      <div style={{ position: "absolute", right: 60, width: 900, top: 960, textAlign: "center", fontSize: 28, color: C.ink, fontWeight: 600, ...label(28) }}>
        Viking round shield <span style={{ color: C.dim, fontWeight: 400 }}>· 7,530 tris · 15/15</span>
      </div>
    </Backdrop>
  );
};
