import React from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { fadeIn, pop } from "../anim";
import { theme } from "../theme";
import type { TitleScene as T } from "../types";
import { Stage } from "./common";

// 片头标题卡:标题弹入,背景有缓慢移动的色块
export const TitleScene: React.FC<{ scene: T }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const t = pop(frame, fps, 6, 12);
  const sub = fadeIn(frame, 22, 18);
  const drift = interpolate(frame, [0, durationInFrames], [0, 1]);
  return (
    <Stage bg={theme.ink}>
      <div
        style={{
          position: "absolute",
          width: 900,
          height: 900,
          borderRadius: 450,
          background: "radial-gradient(circle at 30% 30%, #3A6AA8, #23406A)",
          opacity: 0.9,
          left: 1250 - drift * 120,
          top: -300 + drift * 60,
        }}
      />
      <div
        style={{
          position: "absolute",
          width: 220,
          height: 220,
          borderRadius: 110,
          background: theme.accent,
          opacity: 0.85,
          left: 1500 - drift * 60,
          top: 700 - drift * 40,
        }}
      />
      <div style={{ position: "absolute", left: 160, right: 160, top: 300 }}>
        {scene.kicker ? (
          <div style={{ color: theme.accent, fontSize: 38, fontWeight: 700, letterSpacing: 8, opacity: fadeIn(frame, 0, 12) }}>
            {scene.kicker}
          </div>
        ) : null}
        <div
          style={{
            color: "#fff",
            fontSize: 120,
            fontWeight: 900,
            marginTop: 30,
            lineHeight: 1.15,
            transform: `scale(${0.85 + 0.15 * t})`,
            transformOrigin: "left center",
            opacity: t,
          }}
        >
          {scene.title}
        </div>
        {scene.subtitle ? (
          <div
            style={{
              color: "#D5DEEA",
              fontSize: 46,
              marginTop: 40,
              opacity: sub,
              transform: `translateY(${(1 - sub) * 20}px)`,
            }}
          >
            {scene.subtitle}
          </div>
        ) : null}
      </div>
    </Stage>
  );
};
