import { linearTiming, springTiming, TransitionSeries } from "@remotion/transitions";
import { fade } from "@remotion/transitions/fade";
import { slide } from "@remotion/transitions/slide";
import { wipe } from "@remotion/transitions/wipe";
import { AppTour } from "./scenes/AppTour";
import { Features } from "./scenes/Features";
import { Gallery } from "./scenes/Gallery";
import { Intro } from "./scenes/Intro";
import { Outro } from "./scenes/Outro";
import { Prompt } from "./scenes/Prompt";
import { Reference } from "./scenes/Reference";
import { Reveal } from "./scenes/Reveal";
import { Roblox } from "./scenes/Roblox";
import { Styles } from "./scenes/Styles";
import { Tiers } from "./scenes/Tiers";

const T = 15;

export const Teaser = () => (
  <TransitionSeries>
    <TransitionSeries.Sequence name="Intro" durationInFrames={100}>
      <Intro />
    </TransitionSeries.Sequence>
    <TransitionSeries.Transition presentation={fade()} timing={linearTiming({ durationInFrames: T })} />
    <TransitionSeries.Sequence name="Prompt" durationInFrames={155}>
      <Prompt />
    </TransitionSeries.Sequence>
    <TransitionSeries.Transition presentation={wipe({ direction: "from-left" })} timing={linearTiming({ durationInFrames: T })} />
    <TransitionSeries.Sequence name="Reveal" durationInFrames={150}>
      <Reveal />
    </TransitionSeries.Sequence>
    <TransitionSeries.Transition presentation={slide({ direction: "from-bottom" })} timing={springTiming({ config: { damping: 200 }, durationInFrames: T })} />
    <TransitionSeries.Sequence name="Styles" durationInFrames={165}>
      <Styles />
    </TransitionSeries.Sequence>
    <TransitionSeries.Transition presentation={fade()} timing={linearTiming({ durationInFrames: T })} />
    <TransitionSeries.Sequence name="Reference" durationInFrames={130}>
      <Reference />
    </TransitionSeries.Sequence>
    <TransitionSeries.Transition presentation={slide({ direction: "from-right" })} timing={springTiming({ config: { damping: 200 }, durationInFrames: T })} />
    <TransitionSeries.Sequence name="Tiers" durationInFrames={130}>
      <Tiers />
    </TransitionSeries.Sequence>
    <TransitionSeries.Transition presentation={fade()} timing={linearTiming({ durationInFrames: T })} />
    <TransitionSeries.Sequence name="Gallery" durationInFrames={150}>
      <Gallery />
    </TransitionSeries.Sequence>
    <TransitionSeries.Transition presentation={wipe({ direction: "from-bottom" })} timing={linearTiming({ durationInFrames: T })} />
    <TransitionSeries.Sequence name="App tour" durationInFrames={250}>
      <AppTour />
    </TransitionSeries.Sequence>
    <TransitionSeries.Transition presentation={fade()} timing={linearTiming({ durationInFrames: T })} />
    <TransitionSeries.Sequence name="Features" durationInFrames={140}>
      <Features />
    </TransitionSeries.Sequence>
    <TransitionSeries.Transition presentation={slide({ direction: "from-left" })} timing={springTiming({ config: { damping: 200 }, durationInFrames: T })} />
    <TransitionSeries.Sequence name="Roblox" durationInFrames={130}>
      <Roblox />
    </TransitionSeries.Sequence>
    <TransitionSeries.Transition presentation={fade()} timing={linearTiming({ durationInFrames: 20 })} />
    <TransitionSeries.Sequence name="Outro" durationInFrames={130}>
      <Outro />
    </TransitionSeries.Sequence>
  </TransitionSeries>
);
