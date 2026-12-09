import React from "react";
import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import type { SlideScene as T } from "../types";

// 图片运镜:缓慢推近/拉远/平移(Ken Burns),和现在的成片效果相当
export const SlideScene: React.FC<{ scene: T }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const p = interpolate(frame, [0, durationInFrames], [0, 1], { extrapolateRight: "clamp" });
  const motion = scene.motion ?? "zoom-in";
  let scale = 1;
  let x = 0;
  if (motion === "zoom-in") scale = 1 + 0.06 * p;
  if (motion === "zoom-out") scale = 1.06 - 0.06 * p;
  if (motion === "pan-left" || motion === "pan-right") {
    scale = 1.06;
    x = (motion === "pan-left" ? -1 : 1) * (p - 0.5) * 50;
  }
  return (
    <AbsoluteFill style={{ background: "#fff", overflow: "hidden" }}>
      <Img
        src={staticFile(scene.image)}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "contain",
          transform: `translateX(${x}px) scale(${scale})`,
        }}
      />
    </AbsoluteFill>
  );
};
