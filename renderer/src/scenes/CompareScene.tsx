import React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { countUp, fadeIn, fmt, pop } from "../anim";
import { theme } from "../theme";
import { cueTime } from "../timing";
import type { CompareScene as T, CompareSide } from "../types";
import { Heading, Stage } from "./common";

const Card: React.FC<{ side: CompareSide; start: number; x: number }> = ({ side, start, x }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = pop(frame, fps, start);
  const color = side.color ?? theme.ink;
  const v = countUp(frame, start, 30, side.value);
  return (
    <div
      style={{
        position: "absolute",
        left: x,
        top: 300,
        width: 700,
        height: 480,
        background: theme.card,
        border: `5px solid ${color}`,
        borderRadius: 28,
        boxShadow: "0 18px 50px rgba(30,50,80,0.10)",
        opacity: p,
        transform: `translateY(${(1 - p) * 80}px) scale(${0.9 + 0.1 * p})`,
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      <div style={{ fontSize: 46, fontWeight: 700, color: theme.ink }}>{side.label}</div>
      <div style={{ fontSize: 210, fontWeight: 900, color, lineHeight: 1.1, fontVariantNumeric: "tabular-nums" }}>
        {fmt(v, side.decimals ?? 0)}
      </div>
      <div style={{ fontSize: 44, color: theme.sub }}>{side.unit}</div>
    </div>
  );
};

// 左右两个大数字对比:左边先出,右边在口播念到 cue 时弹出
export const CompareScene: React.FC<{ scene: T; text: string; duration: number }> = ({ scene, text, duration }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const rightAt = Math.round(cueTime(text, duration, scene.cue, duration * 0.35) * fps);
  const arrow = fadeIn(frame, rightAt - 8, 10);
  const foot = fadeIn(frame, rightAt + 30, 15);
  return (
    <Stage>
      <Heading kicker={scene.kicker} heading={scene.heading} />
      <Card side={scene.left} start={12} x={130} />
      <div
        style={{
          position: "absolute",
          left: 880,
          top: 480,
          width: 160,
          textAlign: "center",
          fontSize: 120,
          color: theme.accent,
          fontWeight: 900,
          opacity: arrow,
          transform: `translateX(${(1 - arrow) * -40}px)`,
        }}
      >
        →
      </div>
      <Card side={scene.right} start={rightAt} x={1090} />
      {scene.footnote ? (
        <div
          style={{
            position: "absolute",
            left: 0,
            right: 0,
            top: 820,
            textAlign: "center",
            fontSize: 40,
            fontWeight: 700,
            color: theme.ink,
            opacity: foot,
          }}
        >
          {scene.footnote}
        </div>
      ) : null}
    </Stage>
  );
};
