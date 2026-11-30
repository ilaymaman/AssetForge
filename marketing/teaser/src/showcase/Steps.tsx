import { Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { C, clamp, ease } from "../theme";
import { AppWindow, Cursor, Highlight, Scene, Sfx, StepHeader, Tip, Typing, type Rect } from "./kit";
import R from "./rects.json";

const r = R as unknown as Record<string, Rect>;
const mid = (q: Rect) => ({ x: q[0] + q[2] / 2, y: q[1] + q[3] / 2 });
const FULL = { x: 960, y: 540, z: 1 };

/** Step 1 — type a prompt, pick a style, choose quality. */
export const Describe = () => {
  const g = mid(r.generate);
  return (
    <Scene>
      <StepHeader step={1} kicker="Describe" title="Say what you want." accent={["want."]} sub="Type a prompt — or drop reference images on it." />
      <AppWindow
        shots={[{ f: 0, src: "studio_empty" }, { f: 128, src: "style_open" }, { f: 178, src: "studio_typed" }]}
        cam={[{ f: 0, ...FULL }, { f: 14, ...FULL }, { f: 34, x: 400, y: 260, z: 2.1 }, { f: 112, x: 400, y: 260, z: 2.1 }, { f: 130, x: 1200, y: 230, z: 1.7 }, { f: 172, x: 1200, y: 230, z: 1.7 }, { f: 190, x: 420, y: 400, z: 2 }, { f: 240, x: 420, y: 400, z: 2 }]}
      >
        <Typing r={r.prompt} text="Stylized treasure chest with gold trim and a glowing gem lock" from={38} cps={30} size={15} bg="#121318" />
        <Highlight r={r.prompt} from={36} to={112} />
        <Highlight r={r.styleSel} from={130} to={176} />
        <Highlight r={r.quality} from={190} to={250} />
        <Cursor path={[{ f: 112, x: 420, y: 300 }, { f: 126, x: 1330, y: 35, click: true }, { f: 170, x: 1290, y: 300 }, { f: 186, x: 354, y: 392, click: true }, { f: 214, x: g.x, y: g.y, click: true }]} />
      </AppWindow>
      <Tip x={1880} y={430} from={140} to={176} align="right">10 built-in styles — or train your own</Tip>
      <Tip x={1880} y={640} from={194} align="right">Fast · Standard · High quality</Tip>
    </Scene>
  );
};

/** Step 2 — the real pipeline stages tick by, then the finished asset with its quality score. */
export const Generate = () => {
  const runs = ["run_00", "run_01", "run_02", "run_03", "run_04"];
  return (
    <Scene>
      <StepHeader step={2} kicker="Generate" title="Watch it get built." accent={["built."]} sub="Plan → model → texture → check → export, in real Blender." />
      <AppWindow
        shots={[...runs.map((s, i) => ({ f: i * 26, src: s })), { f: 140, src: "run_done" }]}
        cam={[{ f: 0, x: 360, y: 640, z: 2.1 }, { f: 130, x: 360, y: 640, z: 2.1 }, { f: 160, x: 980, y: 460, z: 1.35 }, { f: 200, x: 980, y: 460, z: 1.35 }, { f: 222, x: 1670, y: 620, z: 2 }, { f: 280, x: 1670, y: 620, z: 2 }]}
      >
        <Highlight r={[204, 503, 300, 282]} from={6} to={140} />
        <Highlight r={[1450, 515, 450, 205]} from={222} />
      </AppWindow>
      <Sfx at={142} name="ding" volume={0.45} frames={48} />
      <Tip x={140} y={470} from={150} to={210}>A real, game-ready mesh — not a picture</Tip>
      <Tip x={140} y={470} from={226}>15 measured checks: topology, UVs, scale, Roblox limits…</Tip>
    </Scene>
  );
};

/** Step 3 — inspect: wireframe, baked textures, the report, versions. */
export const Inspect = () => {
  const tabs: [string, string][] = [["Wireframe", "view_wire"], ["Textures", "view_textures"], ["Report", "view_report"], ["Versions", "view_versions"]];
  const per = 55;
  return (
    <Scene>
      <StepHeader step={3} kicker="Inspect" title="See every detail." accent={["detail."]} sub="Orbit it, check the wireframe, the baked PBR maps and the full report." />
      <AppWindow shots={tabs.map(([, s], i) => ({ f: i * per + 6, src: s }))} cam={[{ f: 0, x: 980, y: 440, z: 1.28 }, { f: 240, x: 980, y: 460, z: 1.36 }]}>
        {tabs.map(([t], i) => <Highlight key={t} r={r[t]} from={i * per} to={i * per + per - 6} pad={4} radius={10} />)}
        <Cursor path={tabs.map(([t], i) => ({ f: i * per + 2, ...mid(r[t]), click: true }))} />
      </AppWindow>
    </Scene>
  );
};

/** Step 4 — refine with words and geometry-locked material variants. */
export const Refine = () => {
  const frame = useCurrentFrame();
  const variants = ["t9_wooden", "t9_iron", "t9_gold", "t9_legendary"];
  return (
    <Scene>
      <StepHeader step={4} kicker="Refine" title="Change it with words." accent={["words."]} sub="Every change is a new version. Nothing is ever overwritten." />
      <AppWindow
        width={1180}
        top={250}
        style={{ left: 90 }}
        shots={[{ f: 0, src: "studio_typed" }, { f: 18, src: "pop_modify" }, { f: 120, src: "pop_variants" }]}
        cam={[{ f: 0, x: 900, y: 560, z: 1.2 }, { f: 22, x: 830, y: 600, z: 2 }, { f: 110, x: 830, y: 600, z: 2 }, { f: 128, x: 860, y: 600, z: 2 }, { f: 260, x: 860, y: 600, z: 2.1 }]}
      >
        <Highlight r={r.popModify} from={26} to={112} />
        <Highlight r={[684, 467, 340, 255]} from={128} />
        <Cursor path={[{ f: 6, x: 660, y: 751, click: true }, { f: 60, x: 820, y: 690 }, { f: 112, x: 702, y: 751, click: true }, { f: 150, x: 854, y: 694, click: true }]} />
      </AppWindow>
      <div style={{ position: "absolute", right: 70, top: 300, width: 520, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 18 }}>
        {variants.map((v, i) => {
          const t = 150 + i * 8;
          return (
            <div key={v} style={{ height: 250, borderRadius: 20, background: "linear-gradient(180deg, rgba(36,37,45,0.92), rgba(18,19,24,0.92))", border: `1px solid ${i === 3 ? "rgba(245,165,36,0.6)" : C.border}`, opacity: interpolate(frame, [t, t + 10], [0, 1], clamp), scale: interpolate(frame, [t, t + 18], [0.7, 1], { ...clamp, easing: ease }), display: "grid", placeItems: "center" }}>
              <Img src={staticFile(`renders/${v}.png`)} style={{ width: 230, height: 210, objectFit: "contain" }} />
            </div>
          );
        })}
        <div style={{ gridColumn: "1 / 3", textAlign: "center", fontSize: 26, color: C.dim, opacity: interpolate(frame, [186, 200], [0, 1], clamp) }}>Same mesh, new materials — <span style={{ color: C.amberHi }}>hash-verified</span></div>
      </div>
      {[0, 1, 2, 3].map((i) => <Sfx key={i} at={150 + i * 8} name="pop" volume={0.25} frames={10} />)}
      <Tip x={1290} y={340} from={36} to={112}>“make the lid taller and add iron corner brackets”</Tip>
    </Scene>
  );
};

/** Organize — library search across names, prompts and tags, plus the tag editor. */
export const Organize = () => (
  <Scene>
    <StepHeader kicker="Organize" title="Find anything, fast." accent={["fast."]} sub="Tags, favourites, collections, styles — search covers them all." />
    <AppWindow
      shots={[{ f: 0, src: "library" }, { f: 50, src: "library_search" }, { f: 120, src: "pop_tags" }]}
      cam={[{ f: 0, ...FULL }, { f: 40, x: 960, y: 330, z: 1.15 }, { f: 112, x: 960, y: 330, z: 1.18 }, { f: 130, x: 760, y: 620, z: 2 }, { f: 210, x: 760, y: 620, z: 2.05 }]}
    >
      <Highlight r={[212, 175, 892, 38]} from={50} to={112} />
      <Highlight r={[1625, 175, 160, 38]} from={70} to={112} />
      <Highlight r={r.Tags} from={124} pad={5} />
      <Cursor path={[{ f: 40, x: 600, y: 194, click: true }, { f: 80, x: 1700, y: 194 }, { f: 118, x: 744, y: 751, click: true }]} />
    </AppWindow>
  </Scene>
);

/** Ship — the More menu with every export format, including LODs. */
export const Ship = () => (
  <Scene>
    <StepHeader kicker="Ship" title="One click to export." accent={["export."]} sub="GLB · FBX · .blend · LOD1 · LOD2 — ready for any engine." />
    <AppWindow shots={[{ f: 0, src: "studio_typed" }, { f: 16, src: "pop_more" }]} cam={[{ f: 0, x: 980, y: 560, z: 1.2 }, { f: 26, x: 920, y: 590, z: 2.3 }, { f: 150, x: 920, y: 590, z: 2.4 }]}>
      <Highlight r={[812, 458, 216, 168]} from={30} />
      <Cursor path={[{ f: 4, x: 828, y: 751, click: true }, { f: 60, x: 900, y: 577 }]} />
    </AppWindow>
  </Scene>
);

/** Roblox — upload card with explicit approval. */
export const RobloxSend = () => (
  <Scene>
    <StepHeader kicker="Roblox" title="Send it to Roblox." accent={["Roblox."]} sub="Open Cloud upload — only when you click. Or preview it live with the Studio plugin." />
    <AppWindow shots={[{ f: 0, src: "studio_typed" }, { f: 16, src: "pop_roblox" }]} cam={[{ f: 0, x: 980, y: 560, z: 1.2 }, { f: 26, x: 930, y: 620, z: 2.3 }, { f: 150, x: 930, y: 620, z: 2.4 }]}>
      <Highlight r={[781, 610, 304, 36]} from={40} />
      <Cursor path={[{ f: 4, x: 786, y: 751, click: true }, { f: 60, x: 930, y: 628 }]} />
    </AppWindow>
  </Scene>
);

/** Power tools tour: workflows, agents, styles, knowledge. */
export const PowerTour = () => {
  const frame = useCurrentFrame();
  const pages: [string, string, string][] = [
    ["workflows", "Workflows", "Drag-and-drop pipelines with repair loops and approvals"],
    ["agents", "AI agents", "Art director, 3D artist, inspector — tune each one"],
    ["styles", "Style library", "Teach it your game’s look from reference images"],
    ["knowledge", "Knowledge", "It remembers your feedback — only what you accept"],
  ];
  const per = 60;
  const i = Math.min(pages.length - 1, Math.floor(frame / per));
  const local = frame - i * per;
  return (
    <Scene>
      <StepHeader kicker="Go further" title="A whole studio, not a toy." accent={["studio,"]} sub=" " />
      <AppWindow width={1360} top={200} shots={pages.map(([s], k) => ({ f: k * per, src: s }))} cam={pages.flatMap(([], k) => [{ f: k * per, x: 1060, y: 520, z: 1.05 }, { f: k * per + per - 1, x: 1000, y: 470, z: 1.18 }])} />
      <div style={{ position: "absolute", left: 0, right: 0, bottom: 22, textAlign: "center", opacity: interpolate(local, [0, 10, per - 8, per], [0, 1, 1, i === pages.length - 1 ? 1 : 0], clamp) }}>
        <span style={{ fontSize: 40, fontWeight: 800, color: C.ink, padding: "10px 26px", borderRadius: 16, background: "rgba(11,12,16,0.85)" }}>
          {pages[i][1]} <span style={{ color: C.dim, fontWeight: 500, fontSize: 30 }}>— {pages[i][2]}</span>
        </span>
      </div>
    </Scene>
  );
};
