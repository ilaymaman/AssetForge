import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { Backdrop, C, clamp, ease, Headline, mono } from "../theme";

/** Straight into Roblox Studio: stud-scale mannequin beside a generated asset, plus the integration bullets. */
export const Roblox = () => {
  const frame = useCurrentFrame();
  const rise = (t: number) => interpolate(frame, [t, t + 18], [60, 0], { ...clamp, easing: ease });
  const fade = (t: number) => interpolate(frame, [t, t + 10], [0, 1], clamp);
  const blocks = [
    { w: 70, h: 70, x: 35, y: 0, c: "#f5c99b" },
    { w: 140, h: 140, x: 0, y: 78, c: "#d9762b" },
    { w: 60, h: 140, x: -66, y: 78, c: "#f5c99b" },
    { w: 60, h: 140, x: 146, y: 78, c: "#f5c99b" },
    { w: 66, h: 150, x: 2, y: 226, c: "#3c4a7a" },
    { w: 66, h: 150, x: 72, y: 226, c: "#3c4a7a" },
  ];
  return (
    <Backdrop>
      <AbsoluteFill style={{ paddingLeft: 140, paddingTop: 150 }}>
        <div style={{ width: 900 }}>
          <Headline text="Straight into Roblox Studio." size={84} accent={["Roblox", "Studio."]} style={{ justifyContent: "flex-start" }} />
        </div>
        {[
          "Companion plugin: browse, preview and insert your library",
          "R15 scale check — handheld tools go straight into the hand",
          "Open Cloud uploads, only with your approval",
          "1 stud = 0.28 m · front −Z · bottom-centre pivot",
        ].map((t, i) => (
          <div key={t} style={{ marginTop: i === 0 ? 50 : 22, fontSize: 34, color: i === 3 ? C.amberHi : C.ink, fontFamily: i === 3 ? mono : undefined, fontWeight: 500, opacity: fade(20 + i * 10), translate: `0 ${rise(20 + i * 10)}px` }}>
            {i < 3 ? "▸ " : ""}{t}
          </div>
        ))}
      </AbsoluteFill>
      <div style={{ position: "absolute", right: 360, top: 360, width: 220, height: 380, opacity: fade(10), translate: `0 ${rise(10)}px` }}>
        {blocks.map((b, i) => (
          <div key={i} style={{ position: "absolute", left: b.x, top: b.y, width: b.w, height: b.h, borderRadius: 8, background: b.c, boxShadow: "inset 0 -10px 0 rgba(0,0,0,0.18)" }} />
        ))}
      </div>
      <Img src={staticFile("renders/shield.png")} style={{ position: "absolute", right: 120, top: 420, width: 320, height: 320, objectFit: "contain", opacity: fade(26), translate: `0 ${rise(26)}px` }} />
      <div style={{ position: "absolute", right: 120, top: 800, width: 560, textAlign: "center", fontFamily: mono, fontSize: 24, color: C.dim, opacity: fade(40) }}>
        R15 · 5.3 studs ↔ shield · 3.8 studs
      </div>
    </Backdrop>
  );
};
