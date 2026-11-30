import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { Backdrop, C, clamp, ease, Headline } from "../theme";

export const Outro = () => {
  const frame = useCurrentFrame();
  const props = ["t9_legendary", "lantern", "t2_pickaxe_three_quarter", "shield", "t3_cartoon"];
  return (
    <Backdrop>
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
        <div style={{ display: "flex", gap: 10, marginBottom: 30 }}>
          {props.map((p, i) => (
            <Img
              key={p}
              src={staticFile(`renders/${p}.png`)}
              style={{
                width: 200,
                height: 200,
                objectFit: "contain",
                opacity: interpolate(frame, [i * 4, i * 4 + 12], [0, 1], clamp),
                translate: `0 ${interpolate(frame, [i * 4, i * 4 + 20], [50, Math.sin((frame + i * 20) / 18) * 6], { ...clamp, easing: ease })}px`,
              }}
            />
          ))}
        </div>
        <Img src={staticFile("logo.svg")} style={{ width: 120, height: 120, filter: "drop-shadow(0 0 30px rgba(245,165,36,0.7))", opacity: interpolate(frame, [18, 30], [0, 1], clamp), scale: interpolate(frame, [18, 34], [0.5, 1], { ...clamp, easing: ease }) }} />
        <div style={{ marginTop: 20 }}>
          <Headline text="AssetForge AI" delay={24} size={120} accent={["AI"]} />
        </div>
        <div style={{ marginTop: 18, fontSize: 40, color: C.dim, opacity: interpolate(frame, [44, 58], [0, 1], clamp) }}>
          Forge your game’s world — <span style={{ color: C.amberHi }}>one prompt at a time.</span>
        </div>
        <div style={{ marginTop: 40, fontSize: 24, color: C.dim, letterSpacing: "0.2em", textTransform: "uppercase", opacity: interpolate(frame, [60, 74], [0, 0.8], clamp) }}>
          Local-first · Roblox · Unity · Unreal · Godot · Blender
        </div>
      </AbsoluteFill>
    </Backdrop>
  );
};
