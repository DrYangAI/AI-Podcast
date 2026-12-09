import React from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { countUp, fadeIn, fmt, pop } from "../anim";
import { theme } from "../theme";
import { cueTime } from "../timing";
import type { StatScene as T } from "../types";
import { Heading, Stage } from "./common";

const Ring: React.FC<{ pct: number; color: string; size: number }> = ({ pct, color, size }) => {
  const r = size / 2 - 24;
  const c = 2 * Math.PI * r;
  return (
    <svg width={size} height={size} style={{ position: "absolute", left: 0, top: 0 }}>
      <circle cx={size / 2} cy={size / 2} r={r} stroke="#E3E8EF" strokeWidth={36} fill="none" />
      <circle
        cx={size / 2}
        cy={size / 2}
        r={r}
        stroke={color}
        strokeWidth={36}
        fill="none"
        strokeDasharray={`${c * Math.min(1, pct / 100)} ${c}`}
        strokeLinecap="round"
        transform={`rotate(-90 ${size / 2} ${size / 2})`}
      />
    </svg>
  );
};

const Block: React.FC<{
  x: number;
  start: number;
  value: number;
  decimals?: number;
  suffix: string;
  caption: string;
  color: string;
}> = ({ x, start, value, decimals, suffix, caption, color }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = pop(frame, fps, start);
  const v = countUp(frame, start, 36, value);
  const size = 440;
  const isPct = suffix === "%";
  return (
    <div style={{ position: "absolute", left: x, top: 270, width: size, opacity: p, transform: `scale(${0.85 + 0.15 * p})` }}>
      <div style={{ position: "relative", width: size, height: size }}>
        {isPct ? <Ring pct={v} color={color} size={size} /> : null}
        <div
          style={{
            position: "absolute",
            inset: 0,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontSize: 130,
            fontWeight: 900,
            color,
            fontVariantNumeric: "tabular-nums",
          }}
        >
          {fmt(v, decimals ?? 0)}
          <span style={{ fontSize: 64, marginLeft: 6 }}>{suffix}</span>
        </div>
      </div>
      <div style={{ textAlign: "center", fontSize: 44, fontWeight: 700, color: theme.ink, marginTop: 24, opacity: fadeIn(frame, start + 15, 12) }}>
        {caption}
      </div>
    </div>
  );
};

// 关键数字:圆环百分比 + 数字滚动;可选第二个数字做对照
export const StatScene: React.FC<{ scene: T; text: string; duration: number }> = ({ scene, text, duration }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const vs = scene.versus;
  const vsAt = vs ? Math.round(cueTime(text, duration, vs.cue, duration * 0.45) * fps) : 0;
  const mid = interpolate(frame, [vsAt - 10, vsAt], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <Stage>
      <Heading kicker={scene.kicker} heading={scene.heading} />
      <Block
        x={vs ? 300 : 740}
        start={12}
        value={scene.value}
        decimals={scene.decimals}
        suffix={scene.suffix}
        caption={scene.caption}
        color={scene.color ?? theme.green}
      />
      {vs ? (
        <>
          <div
            style={{
              position: "absolute",
              left: 860,
              top: 440,
              width: 200,
              textAlign: "center",
              fontSize: 70,
              fontWeight: 900,
              color: theme.sub,
              opacity: vs ? mid : 0,
            }}
          >
            vs
          </div>
          <Block x={1180} start={vsAt} value={vs.value} suffix={vs.suffix} caption={vs.caption} color={vs.color ?? theme.red} />
        </>
      ) : null}
    </Stage>
  );
};
