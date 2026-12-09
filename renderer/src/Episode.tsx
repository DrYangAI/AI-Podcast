import React from "react";
import { AbsoluteFill, Audio, Sequence, interpolate, staticFile, useCurrentFrame } from "remotion";
import { Karaoke } from "./Karaoke";
import { BarsScene } from "./scenes/BarsScene";
import { BulletsScene } from "./scenes/BulletsScene";
import { CompareScene } from "./scenes/CompareScene";
import { DiagramScene } from "./scenes/DiagramScene";
import { SlideScene } from "./scenes/SlideScene";
import { StatScene } from "./scenes/StatScene";
import { TitleScene } from "./scenes/TitleScene";
import { growthScenes } from "./custom/growth";
import { growthArtScenes } from "./custom/growthArt";
import type { EpisodeProps, Segment } from "./types";

const customScenes: Record<string, React.FC<{ text: string; duration: number }>> = { ...growthScenes, ...growthArtScenes };

// 每段的起止帧:按累计时长取整,避免几十段累积出误差导致画面和配音错位
export function segmentFrames(segments: Segment[], fps: number) {
  let acc = 0;
  return segments.map((s) => {
    const from = Math.round(acc * fps);
    acc += s.duration;
    const to = Math.round(acc * fps);
    return { from, frames: Math.max(1, to - from) };
  });
}

const SceneView: React.FC<{ seg: Segment }> = ({ seg }) => {
  const { scene, text, duration } = seg;
  switch (scene.type) {
    case "custom": {
      const C = customScenes[scene.name];
      if (!C) throw new Error(`未注册的定制动画: ${scene.name}`);
      return <C text={text} duration={duration} />;
    }
    case "slide":
      return <SlideScene scene={scene} />;
    case "title":
      return <TitleScene scene={scene} />;
    case "compare":
      return <CompareScene scene={scene} text={text} duration={duration} />;
    case "bars":
      return <BarsScene scene={scene} text={text} duration={duration} />;
    case "bullets":
      return <BulletsScene scene={scene} text={text} duration={duration} />;
    case "stat":
      return <StatScene scene={scene} text={text} duration={duration} />;
    case "diagram":
      return <DiagramScene scene={scene} text={text} duration={duration} />;
  }
};

// 段与段之间做 8 帧淡入,比硬切柔和
const FadeIn: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const frame = useCurrentFrame();
  const o = interpolate(frame, [0, 8], [0, 1], { extrapolateRight: "clamp" });
  return <AbsoluteFill style={{ opacity: o }}>{children}</AbsoluteFill>;
};

export const Episode: React.FC<EpisodeProps> = ({ audio, fps, segments, subtitles }) => {
  const frames = segmentFrames(segments, fps);
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      {audio ? <Audio src={staticFile(audio)} /> : null}
      {segments.map((seg, i) => (
        <Sequence key={i} from={frames[i].from} durationInFrames={frames[i].frames} name={`段落 ${i + 1} · ${seg.scene.type}`}>
          <FadeIn>
            <SceneView seg={seg} />
          </FadeIn>
          {subtitles ? <Karaoke text={seg.text} duration={seg.duration} /> : null}
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};
