import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { fadeIn, pop } from "../anim";
import { theme } from "../theme";

// 所有模板都按 1920×1080 设计,再按实际分辨率等比缩放
export const Stage: React.FC<{ children: React.ReactNode; bg?: string }> = ({ children, bg }) => {
  const { width, height } = useVideoConfig();
  const s = Math.min(width / 1920, height / 1080);
  return (
    <AbsoluteFill style={{ background: bg ?? theme.bg, fontFamily: theme.font }}>
      <div
        style={{
          position: "absolute",
          width: 1920,
          height: 1080,
          left: (width - 1920 * s) / 2,
          top: (height - 1080 * s) / 2,
          transform: `scale(${s})`,
          transformOrigin: "top left",
        }}
      >
        {children}
      </div>
    </AbsoluteFill>
  );
};

// 左上角的小标 + 大标题,依次滑入
export const Heading: React.FC<{ kicker?: string; heading: string; left?: number }> = ({ kicker, heading, left = 110 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const k = fadeIn(frame, 0, 10);
  const h = pop(frame, fps, 4);
  return (
    <div style={{ position: "absolute", left, top: 70, right: 110 }}>
      {kicker ? (
        <div
          style={{
            color: theme.accent,
            fontSize: 30,
            fontWeight: 700,
            letterSpacing: 6,
            opacity: k,
            transform: `translateX(${(1 - k) * -30}px)`,
          }}
        >
          {kicker}
        </div>
      ) : null}
      <div
        style={{
          color: theme.ink,
          fontSize: 66,
          fontWeight: 800,
          marginTop: 14,
          opacity: h,
          transform: `translateY(${(1 - h) * 40}px)`,
        }}
      >
        {heading}
      </div>
      <div
        style={{
          marginTop: 18,
          height: 6,
          width: 120 * h,
          background: theme.accent,
          borderRadius: 3,
        }}
      />
    </div>
  );
};
