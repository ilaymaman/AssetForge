import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { C, clamp, ease, Headline, Kicker, mono } from "../theme";
import { Scene, Sfx } from "./kit";

const rise = (frame: number, t: number, d = 60) => interpolate(frame, [t, t + 18], [d, 0], { ...clamp, easing: ease });
const fade = (frame: number, t: number) => interpolate(frame, [t, t + 12], [0, 1], clamp);

const Card = ({ children, t, w = 380, h = 300, glow = false }: { children: React.ReactNode; t: number; w?: number; h?: number; glow?: boolean }) => {
  const frame = useCurrentFrame();
  return (
    <div
      style={{
        width: w,
        height: h,
        borderRadius: 26,
        padding: 30,
        background: "linear-gradient(180deg, rgba(36,37,45,0.92), rgba(18,19,24,0.92))",
        border: `1px solid ${glow ? "rgba(245,165,36,0.55)" : C.border}`,
        boxShadow: glow ? "0 0 70px rgba(245,165,36,0.18)" : "0 30px 80px rgba(0,0,0,0.5)",
        opacity: fade(frame, t),
        translate: `0 ${rise(frame, t)}px`,
        display: "flex",
        flexDirection: "column",
        gap: 14,
        color: C.ink,
      }}
    >
      {children}
    </div>
  );
};

const Num = ({ n }: { n: number }) => (
  <div style={{ width: 64, height: 64, borderRadius: 18, display: "grid", placeItems: "center", fontSize: 34, fontWeight: 800, color: "#1a1206", background: `linear-gradient(180deg, ${C.amberHi}, ${C.amberLo})`, boxShadow: `0 0 30px rgba(245,165,36,0.45)` }}>{n}</div>
);

/** "How it works": four steps, with a travelling spark connecting them. */
export const Overview = () => {
  const frame = useCurrentFrame();
  const steps: [string, string][] = [
    ["Describe", "Type what you want, pick a style"],
    ["Generate", "Real Blender builds it, textures it, checks it"],
    ["Refine", "Change it with words, make variants"],
    ["Ship", "Export or send straight to Roblox"],
  ];
  const lineW = interpolate(frame, [30, 90], [0, 1], { ...clamp, easing: ease });
  return (
    <Scene>
      <AbsoluteFill style={{ alignItems: "center", paddingTop: 150 }}>
        <Kicker>How it works</Kicker>
        <div style={{ marginTop: 24 }}>
          <Headline text="Four steps. Zero modelling." size={96} accent={["Zero", "modelling."]} delay={4} />
        </div>
        <div style={{ position: "relative", marginTop: 110, display: "flex", gap: 40 }}>
          <div style={{ position: "absolute", left: 190, right: 190, top: 62, height: 4, borderRadius: 2, background: "rgba(255,255,255,0.08)" }}>
            <div style={{ width: `${lineW * 100}%`, height: 4, borderRadius: 2, background: `linear-gradient(90deg, ${C.amberLo}, ${C.amberHi})`, boxShadow: `0 0 18px ${C.amber}` }} />
          </div>
          {steps.map((_, i) => <Sfx key={`p${i}`} at={20 + i * 10} name="pop" volume={0.3} frames={10} />)}
          {steps.map(([t, s], i) => (
            <Card key={t} t={20 + i * 10} w={380} h={290} glow={lineW > i / 3 - 0.02}>
              <Num n={i + 1} />
              <div style={{ fontSize: 42, fontWeight: 800, letterSpacing: "-0.02em", marginTop: 8 }}>{t}</div>
              <div style={{ fontSize: 26, color: C.dim, lineHeight: 1.35 }}>{s}</div>
            </Card>
          ))}
        </div>
      </AbsoluteFill>
    </Scene>
  );
};

/** Getting started: install, one click runtime, optional AI sign-in. */
export const Setup = () => {
  const frame = useCurrentFrame();
  const items: [string, string, string][] = [
    ["⬇", "Run the installer", "No admin rights. Your data stays on your PC."],
    ["⚡", "Click “Install runtime”", "One time, about 30 MB — AssetForge sets itself up."],
    ["✦", "Optional: sign in to an AI", "Claude Code, Codex, Gemini, Ollama… or none at all."],
  ];
  const bar = interpolate(frame, [70, 120], [0, 100], clamp);
  return (
    <Scene>
      <AbsoluteFill style={{ alignItems: "center", paddingTop: 110 }}>
        <Kicker>Getting started</Kicker>
        <div style={{ marginTop: 22 }}>
          <Headline text="Up and running in a minute." size={88} accent={["a", "minute."]} delay={4} />
        </div>
        <div style={{ marginTop: 80, display: "flex", gap: 36 }}>
          {items.map((_, i) => <Sfx key={`p${i}`} at={18 + i * 12} name="pop" volume={0.3} frames={10} />)}
          <Sfx at={120} name="ding" volume={0.35} frames={48} />
          {items.map(([icon, t, s], i) => (
            <Card key={t} t={18 + i * 12} w={500} h={300} glow={i === 1}>
              <div style={{ fontSize: 54, color: C.amberHi }}>{icon}</div>
              <div style={{ fontSize: 38, fontWeight: 800, letterSpacing: "-0.02em" }}>{t}</div>
              <div style={{ fontSize: 26, color: C.dim, lineHeight: 1.35 }}>{s}</div>
              {i === 1 && (
                <div style={{ marginTop: "auto", height: 12, borderRadius: 6, background: "rgba(255,255,255,0.08)", overflow: "hidden" }}>
                  <div style={{ width: `${bar}%`, height: 12, background: `linear-gradient(90deg, ${C.amberLo}, ${C.amberHi})` }} />
                </div>
              )}
            </Card>
          ))}
        </div>
        <div style={{ marginTop: 50, fontSize: 30, color: C.dim, opacity: fade(frame, 90) }}>
          No AI subscription? The offline planner still builds <span style={{ color: C.ink }}>chests, crates, barrels, swords and potions</span> in every style.
        </div>
      </AbsoluteFill>
    </Scene>
  );
};

/** LODs: the triangle counter halves twice while the renders stay the same. */
export const Lods = () => {
  const frame = useCurrentFrame();
  const tiers: [string, number, number][] = [["Full", 6160, 1], ["LOD1", 3080, 0.5], ["LOD2", 1540, 0.25]];
  return (
    <Scene>
      <AbsoluteFill style={{ alignItems: "center", paddingTop: 110 }}>
        <Kicker>Export</Kicker>
        <div style={{ marginTop: 22 }}>
          <Headline text="GLB, FBX, .blend — and LODs for free." size={78} accent={["LODs"]} delay={4} />
        </div>
        <div style={{ marginTop: 20, fontSize: 30, color: C.dim, opacity: fade(frame, 16) }}>Every asset ships with two lighter copies for far-away views.</div>
        <Sfx at={10} name="riser" volume={0.35} frames={36} />
        <Sfx at={82} name="ding" volume={0.4} frames={48} />
        <div style={{ marginTop: 70, display: "flex", gap: 40, alignItems: "flex-end" }}>
          {tiers.map(([name, tris, r], i) => {
            const t = 26 + i * 16;
            const count = Math.round(interpolate(frame, [t, t + 24], [0, tris], { ...clamp, easing: ease }));
            return (
              <Card key={name} t={t} w={460} h={480} glow={i === 2}>
                <Img src={staticFile("renders/t1_chest_three_quarter.png")} style={{ width: 400, height: 260, objectFit: "contain", scale: 1 - i * 0.12 }} />
                <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between" }}>
                  <div style={{ fontSize: 38, fontWeight: 800 }}>{name}</div>
                  <div style={{ fontSize: 26, color: C.dim }}>{Math.round(r * 100)}%</div>
                </div>
                <div style={{ fontFamily: mono, fontSize: 40, color: C.amberHi }}>{count.toLocaleString("en-US")} <span style={{ fontSize: 24, color: C.dim }}>tris</span></div>
                <div style={{ height: 10, borderRadius: 5, background: "rgba(255,255,255,0.08)" }}>
                  <div style={{ width: `${r * 100 * interpolate(frame, [t, t + 24], [0, 1], clamp)}%`, height: 10, borderRadius: 5, background: `linear-gradient(90deg, ${C.amberLo}, ${C.amberHi})` }} />
                </div>
              </Card>
            );
          })}
        </div>
      </AbsoluteFill>
    </Scene>
  );
};

/** Local-first + self-updating. */
export const LocalFirst = () => {
  const frame = useCurrentFrame();
  const rows: [string, string][] = [
    ["Runs on your PC", "Assets, styles and knowledge never leave your machine."],
    ["Your AI, your choice", "Use the subscriptions you already have — or stay fully offline."],
    ["Updates itself", "New versions download in the background and install when you close the app."],
  ];
  return (
    <Scene>
      <AbsoluteFill style={{ justifyContent: "center", paddingLeft: 180 }}>
        <Kicker>Local-first</Kicker>
        <div style={{ marginTop: 22, width: 1300 }}>
          <Headline text="Yours. Private. Always current." size={92} accent={["Always", "current."]} style={{ justifyContent: "flex-start" }} delay={4} />
        </div>
        {rows.map(([t, s], i) => (
          <div key={t} style={{ marginTop: i ? 30 : 60, display: "flex", gap: 26, alignItems: "center", opacity: fade(frame, 24 + i * 12), translate: `${rise(frame, 24 + i * 12, -60)}px 0` }}>
            <div style={{ width: 16, height: 16, borderRadius: 8, background: C.amber, boxShadow: `0 0 18px ${C.amber}` }} />
            <div style={{ fontSize: 44, fontWeight: 800, color: C.ink, width: 520 }}>{t}</div>
            <div style={{ fontSize: 30, color: C.dim }}>{s}</div>
          </div>
        ))}
      </AbsoluteFill>
    </Scene>
  );
};

/** Closing card with where to get it. */
export const ShowcaseOutro = () => {
  const frame = useCurrentFrame();
  const props = ["t9_legendary", "lantern", "t2_pickaxe_three_quarter", "shield", "t3_cartoon"];
  return (
    <Scene>
      <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
        <div style={{ display: "flex", gap: 10, marginBottom: 24 }}>
          {props.map((p, i) => (
            <Img key={p} src={staticFile(`renders/${p}.png`)} style={{ width: 190, height: 190, objectFit: "contain", opacity: fade(frame, i * 4), translate: `0 ${interpolate(frame, [i * 4, i * 4 + 20], [50, Math.sin((frame + i * 20) / 18) * 6], { ...clamp, easing: ease })}px` }} />
          ))}
        </div>
        <Img src={staticFile("logo.svg")} style={{ width: 110, height: 110, filter: "drop-shadow(0 0 30px rgba(245,165,36,0.7))", opacity: fade(frame, 16), scale: interpolate(frame, [16, 32], [0.5, 1], { ...clamp, easing: ease }) }} />
        <div style={{ marginTop: 16 }}>
          <Headline text="Start forging." size={120} accent={["forging."]} delay={22} />
        </div>
        <div style={{ marginTop: 26, fontFamily: mono, fontSize: 34, color: C.ink, padding: "14px 28px", borderRadius: 16, border: "1px solid rgba(245,165,36,0.45)", background: "rgba(245,165,36,0.07)", opacity: fade(frame, 44), translate: `0 ${rise(frame, 44, 20)}px` }}>
          github.com/ilaymaman/AssetForge
        </div>
        <div style={{ marginTop: 34, fontSize: 24, color: C.dim, letterSpacing: "0.2em", textTransform: "uppercase", opacity: interpolate(frame, [60, 74], [0, 0.8], clamp) }}>
          Roblox · Unity · Unreal · Godot · Blender
        </div>
      </AbsoluteFill>
    </Scene>
  );
};
