import React from "react";
import { Composition } from "remotion";
import { Episode, segmentFrames } from "./Episode";
import type { EpisodeProps } from "./types";

// 分镜表通过 --props=xxx.json 传入;这里的默认值只是占位
const placeholder: EpisodeProps = {
  title: "示例",
  audio: "",
  fps: 30,
  width: 1920,
  height: 1080,
  subtitles: true,
  segments: [
    {
      text: "这里是示例字幕。用 --props 传入真实分镜表即可预览。",
      duration: 4,
      scene: { type: "title", kicker: "AI PODCAST", title: "示例标题", subtitle: "Remotion 渲染器" },
    },
  ],
};

export const Root: React.FC = () => (
  <Composition
    id="Episode"
    component={Episode}
    defaultProps={placeholder}
    fps={30}
    width={1920}
    height={1080}
    durationInFrames={120}
    calculateMetadata={({ props }) => {
      const f = segmentFrames(props.segments, props.fps);
      const last = f[f.length - 1];
      return {
        fps: props.fps,
        width: props.width,
        height: props.height,
        durationInFrames: last ? last.from + last.frames : 1,
      };
    }}
  />
);
