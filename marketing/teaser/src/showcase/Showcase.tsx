import { linearTiming, springTiming, TransitionSeries } from "@remotion/transitions";
import { fade } from "@remotion/transitions/fade";
import { slide } from "@remotion/transitions/slide";
import { wipe } from "@remotion/transitions/wipe";
import { Audio } from "@remotion/media";
import { Fragment } from "react";
import { AbsoluteFill, staticFile } from "remotion";
import { Intro } from "../scenes/Intro";
import { Roblox } from "../scenes/Roblox";
import { Styles } from "../scenes/Styles";
import { LocalFirst, Lods, Overview, Setup, ShowcaseOutro } from "./Cards";
import { Sfx } from "./kit";
import { Describe, Generate, Inspect, Organize, PowerTour, Refine, RobloxSend, Ship } from "./Steps";

const T = 15;
const spring = (d: "from-left" | "from-right" | "from-bottom") => ({ presentation: slide({ direction: d }), timing: springTiming({ config: { damping: 200 }, durationInFrames: T }) });
const fadeT = { presentation: fade(), timing: linearTiming({ durationInFrames: T }) };
const wipeT = { presentation: wipe({ direction: "from-left" }), timing: linearTiming({ durationInFrames: T }) };

/** [name, component, frames, transition into the NEXT scene] */
const SCENES = [
  ["Intro", Intro, 100, fadeT],
  ["How it works", Overview, 150, wipeT],
  ["Setup", Setup, 170, spring("from-right")],
  ["1 Describe", Describe, 250, spring("from-right")],
  ["2 Generate", Generate, 280, spring("from-right")],
  ["3 Inspect", Inspect, 230, spring("from-right")],
  ["4 Refine", Refine, 260, fadeT],
  ["Styles", Styles, 165, wipeT],
  ["Organize", Organize, 210, spring("from-bottom")],
  ["Ship", Ship, 150, fadeT],
  ["LODs", Lods, 170, spring("from-right")],
  ["Roblox send", RobloxSend, 150, fadeT],
  ["Roblox", Roblox, 130, wipeT],
  ["Power tour", PowerTour, 240, fadeT],
  ["Local-first", LocalFirst, 150, fadeT],
  ["Outro", ShowcaseOutro, 150, null],
] as const;

export const SHOWCASE_FRAMES = SCENES.reduce((s, [, , d]) => s + d, 0) - (SCENES.length - 1) * T;

// global frame where each transition begins (whoosh cue)
const STARTS = SCENES.reduce<number[]>((acc, [, , d], i) => [...acc, i === 0 ? 0 : acc[i - 1] + SCENES[i - 1][2] - T], []);
const OUTRO_AT = STARTS[STARTS.length - 1];

export const Showcase = () => (
  <AbsoluteFill>
  <Audio src={staticFile("audio/music.wav")} volume={0.55} />
  <Sfx at={22} name="impact" volume={0.6} frames={66} />
  <Sfx at={OUTRO_AT + 16} name="impact" volume={0.55} frames={66} />
  {STARTS.slice(1).map((s) => <Sfx key={s} at={s - 2} name="whoosh" volume={0.32} frames={21} />)}
  <TransitionSeries>
    {SCENES.map(([name, Comp, d, tr]) => (
      <Fragment key={name}>
        <TransitionSeries.Sequence name={name} durationInFrames={d}>
          <Comp />
        </TransitionSeries.Sequence>
        {tr && <TransitionSeries.Transition presentation={tr.presentation as ReturnType<typeof fade>} timing={tr.timing} />}
      </Fragment>
    ))}
  </TransitionSeries>
  </AbsoluteFill>
);
