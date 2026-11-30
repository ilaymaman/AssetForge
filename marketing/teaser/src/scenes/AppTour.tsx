import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { Backdrop, C, clamp, ease, Kicker } from "../theme";

const SHOTS: [string, string, string][] = [
  ["viewport_3d", "Studio", "Prompt, preview, inspect — live pipeline and quality score"],
  ["page_workflows", "Workflows", "Drag-and-drop node pipelines with conditions, repair and approvals"],
  ["page_styles", "Style library", "10 built-in styles + your own, learned from reference images"],
  ["viewport_report", "Quality review", "15 measured technical checks and an AI visual review"],
  ["page_knowledge", "Knowledge", "Project memory that learns from your feedback"],
  ["page_agents", "AI agents", "Art director, 3D artist, inspector — each configurable"],
];
const PER = 40;

/** Real screenshots of the app, swept across in a tilted 3D carousel. */
export const AppTour = () => {
  const frame = useCurrentFrame();
  const xOf = (i: number) => interpolate(frame - i * PER, [-PER, 0, PER, PER + 20], [1500, 0, -1500, -1500], { ...clamp, easing: ease });
  // caption follows whichever screenshot is closest to the centre
  const active = SHOTS.reduce((best, _, i) => (Math.abs(xOf(i)) < Math.abs(xOf(best)) ? i : best), 0);
  const since = SHOTS.reduce((acc, _, i) => (i <= active ? i : acc), 0);
  return (
    <Backdrop>
      <AbsoluteFill style={{ alignItems: "center", paddingTop: 60 }}>
        <Kicker>A complete production studio</Kicker>
      </AbsoluteFill>
      <AbsoluteFill style={{ perspective: 2200 }}>
        {SHOTS.map(([file], i) => {
          const local = frame - i * PER;
          const x = xOf(i);
          const ry = interpolate(local, [-PER, 0, PER], [-28, -8, 28], clamp);
          const visible = local > -PER && local < PER + 4;
          if (!visible) return null;
          return (
            <div
              key={file}
              style={{
                position: "absolute",
                left: 310,
                top: 170,
                width: 1300,
                height: 812,
                borderRadius: 22,
                overflow: "hidden",
                border: `1px solid rgba(245,165,36,0.3)`,
                boxShadow: "0 60px 160px rgba(0,0,0,0.7), 0 0 80px rgba(245,165,36,0.12)",
                translate: `${x}px 0`,
                rotate: `0 1 0 ${ry}deg`,
                scale: interpolate(local, [-PER, 0, PER], [0.85, 1, 0.85], clamp),
                opacity: interpolate(local, [-PER, -PER / 2, PER / 2, PER], [0, 1, 1, 0], clamp),
              }}
            >
              <Img src={staticFile(`shots/${file}.png`)} style={{ width: 1300, height: 812, scale: interpolate(local, [0, PER], [1, 1.06], clamp) }} />
            </div>
          );
        })}
      </AbsoluteFill>
      <div style={{ position: "absolute", left: 0, right: 0, bottom: 44, textAlign: "center" }}>
        <div key={active} style={{ fontSize: 44, fontWeight: 800, color: C.ink, letterSpacing: "-0.02em", opacity: Math.min(1, 1 - Math.abs(xOf(since)) / 600) }}>
          {SHOTS[active][1]} <span style={{ color: C.dim, fontWeight: 500, fontSize: 30 }}>— {SHOTS[active][2]}</span>
        </div>
      </div>
    </Backdrop>
  );
};
