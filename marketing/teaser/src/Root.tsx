import { Composition } from "remotion";
import { Teaser } from "./Teaser";
import { Showcase, SHOWCASE_FRAMES } from "./showcase/Showcase";

// 11 scenes = 1630 frames, minus 9 × 15 + 1 × 20 frames of transition overlap = 1475 frames (49.2 s at 30 fps)
export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition id="Teaser" component={Teaser} durationInFrames={1475} fps={30} width={1920} height={1080} />
      <Composition id="Showcase" component={Showcase} durationInFrames={SHOWCASE_FRAMES} fps={30} width={1920} height={1080} />
    </>
  );
};
