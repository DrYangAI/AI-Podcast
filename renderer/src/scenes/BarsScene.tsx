import React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { countUp, fadeIn, fmt, pop } from "../anim";
import { theme } from "../theme";
import { cueTime } from "../timing";
import type { BarsScene as T } from "../types";
import { Heading, Stage } from "./common";

// 柱状图:柱子依次长高,数值滚动;每根柱子可在口播念到 cue 时才长出来
export const BarsScene: React.FC<{ scene: T; text: string; duration: number }> = ({ scene, text, duration }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const n = scene.items.length;
  const max = Math.max(...scene.items.map((i) => i.value)) || 1;
  const chartLeft = 200;
  const chartWidth = 1520;
  const baseY = 830;
  const maxH = 470;
  const slot = chartWidth / n;
  const barW = Math.min(200, slot * 0.55);

  return (
    <Stage>
      <Heading kicker={scene.kicker} heading={scene.heading} />
      <div
        style={{
          position: "absolute",
          left: chartLeft - 20,
          top: baseY,
          width: chartWidth + 40,
          height: 4,
          background: theme.ink,
          opacity: fadeIn(frame, 6, 10),
        }}
      />
      {scene.items.map((it, i) => {
        const start = Math.round(cueTime(text, duration, it.cue, 0.6 + i * 0.35) * fps);
        const g = pop(frame, fps, start, 16);
        const h = (it.value / max) * maxH * g;
        const hl = scene.highlight === i;
        const color = hl ? theme.red : theme.grey;
        const x = chartLeft + slot * i + (slot - barW) / 2;
        return (
          <React.Fragment key={i}>
            <div
              style={{
                position: "absolute",
                left: x,
                top: baseY - h,
                width: barW,
                height: h,
                background: color,
                borderRadius: "12px 12px 0 0",
              }}
            />
            <div
              style={{
                position: "absolute",
                left: x - 60,
                width: barW + 120,
                top: baseY - h - 78,
                textAlign: "center",
                fontSize: hl ? 60 : 46,
                fontWeight: 900,
                color: hl ? theme.red : theme.ink,
                opacity: g,
              }}
            >
              {fmt(countUp(frame, start, 25, it.value), scene.decimals ?? 0)}
              <span style={{ fontSize: 30, marginLeft: 4 }}>{scene.unit}</span>
            </div>
            <div
              style={{
                position: "absolute",
                left: x - 60,
                width: barW + 120,
                top: baseY + 18,
                textAlign: "center",
                fontSize: 36,
                fontWeight: 700,
                color: theme.ink,
                opacity: fadeIn(frame, 8, 10),
              }}
            >
              {it.label}
            </div>
          </React.Fragment>
        );
      })}
      {scene.footnote ? (
        <div
          style={{
            position: "absolute",
            left: 110,
            right: 110,
            top: 210,
            textAlign: "right",
            fontSize: 28,
            color: theme.sub,
            opacity: fadeIn(frame, 20, 15),
          }}
        >
          {scene.footnote}
        </div>
      ) : null}
    </Stage>
  );
};
