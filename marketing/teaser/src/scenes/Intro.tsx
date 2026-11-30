import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { Backdrop, C, clamp, ease, Headline } from "../theme";

/** Logo strike: sparks converge, the forge "A" ignites, title rises. */
export const Intro = () => {
  const frame = useCurrentFrame();
  const sparks = Array.from({ length: 28 }, (_, i) => i);
  return (
    <Backdrop glow={interpolate(frame, [0, 30], [0, 1], clamp)}>
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
        {sparks.map((i) => {
          const a = (i / sparks.length) * Math.PI * 2;
          const r = interpolate(frame, [0, 26], [620, 0], { ...clamp, easing: ease });
          return (
            <div
              key={i}
              style={{
                position: "absolute",
                width: 6,
                height: 6,
                borderRadius: 3,
                background: C.amberHi,
                boxShadow: `0 0 18px ${C.amber}`,
                translate: `${Math.cos(a) * r}px ${Math.sin(a) * r - 120}px`,
                opacity: interpolate(frame, [0, 6, 24, 30], [0, 1, 1, 0], clamp),
              }}
            />
          );
        })}
        <div
          style={{
            position: "absolute",
            top: 250,
            width: 220,
            height: 220,
            scale: interpolate(frame, [22, 40], [0.3, 1], { ...clamp, easing: ease }),
            opacity: interpolate(frame, [22, 30], [0, 1], clamp),
            filter: `drop-shadow(0 0 ${interpolate(frame, [24, 40, 80], [80, 30, 40], clamp)}px rgba(245,165,36,0.75))`,
          }}
        >
          <Img src={staticFile("logo.svg")} style={{ width: 220, height: 220 }} />
        </div>
        <div style={{ position: "absolute", top: 520, width: "100%" }}>
          <Headline text="AssetForge AI" delay={36} size={132} accent={["AI"]} />
        </div>
        <div
          style={{
            position: "absolute",
            top: 700,
            fontSize: 40,
            color: C.dim,
            fontWeight: 500,
            letterSpacing: "0.02em",
            opacity: interpolate(frame, [56, 72], [0, 1], clamp),
            translate: `0 ${interpolate(frame, [56, 74], [16, 0], { ...clamp, easing: ease })}px`,
          }}
        >
          Describe it. <span style={{ color: C.ink }}>Forge it.</span> <span style={{ color: C.amberHi }}>Ship it.</span>
        </div>
      </AbsoluteFill>
    </Backdrop>
  );
};
