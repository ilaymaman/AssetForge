import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { Backdrop, C, clamp, ease, Headline } from "../theme";

const STYLES: [string, string][] = [
  ["stylized", "Stylized"], ["cartoon", "Cartoon"], ["lowpoly", "Low Poly"], ["studded", "Studded"], ["voxel", "Voxel"],
  ["realistic", "Realistic"], ["handpainted", "Hand-Painted"], ["simulator", "Simulator"], ["scifi", "Sci-Fi"], ["stylized_realism", "Stylized Realism"],
];

/** Same object, ten styles: geometry changes, not just colours. Cards cycle chest → potion. */
export const Styles = () => {
  const frame = useCurrentFrame();
  const objects = ["chest", "potion"];
  const objIndex = frame < 95 ? 0 : 1
  const switchAt = [0, 95][objIndex]
  return (
    <Backdrop>
      <AbsoluteFill style={{ alignItems: "center", paddingTop: 80 }}>
        <Headline text="One prompt. Ten styles." size={84} accent={["Ten", "styles."]} />
        <div style={{ marginTop: 14, fontSize: 28, color: C.dim, opacity: interpolate(frame, [14, 28], [0, 1], clamp) }}>
          Bevels, proportions, topology and materials all change — not just the colours.
        </div>
        <div style={{ marginTop: 50, display: "grid", gridTemplateColumns: "repeat(5, 300px)", gap: 26 }}>
          {STYLES.map(([id, label], i) => {
            const t = 18 + i * 4;
            const flip = objIndex > 0 ? interpolate(frame, [switchAt + i * 2, switchAt + i * 2 + 8], [0, 1], clamp) : 1;
            return (
              <div
                key={id}
                style={{
                  height: 300,
                  borderRadius: 22,
                  background: "linear-gradient(180deg, rgba(36,37,45,0.9), rgba(20,21,26,0.9))",
                  border: `1px solid ${C.border}`,
                  position: "relative",
                  overflow: "hidden",
                  opacity: interpolate(frame, [t, t + 10], [0, 1], clamp),
                  scale: interpolate(frame, [t, t + 18], [0.7, 1], { ...clamp, easing: ease }),
                  rotate: `${interpolate(frame, [t, t + 18], [i % 2 ? 6 : -6, 0], { ...clamp, easing: ease })}deg`,
                }}
              >
                <Img
                  src={staticFile(`styles/${id}_${objects[objIndex]}.png`)}
                  style={{ position: "absolute", inset: 10, width: 280, height: 240, objectFit: "contain", opacity: flip, scale: 0.9 + 0.1 * flip }}
                />
                <div style={{ position: "absolute", left: 0, right: 0, bottom: 14, textAlign: "center", color: C.ink, fontSize: 24, fontWeight: 600 }}>{label}</div>
              </div>
            );
          })}
        </div>
      </AbsoluteFill>
    </Backdrop>
  );
};
