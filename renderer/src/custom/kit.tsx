// 科普机制动画的"积木":粒子沿路径流动、标注线、脉冲光晕、口播同步时机。
// 这些是可复用的,以后做别的机制动画(神经信号、血液循环、天体运行…)也能用。
import React from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { fadeIn } from "../anim";
import { theme } from "../theme";
import { cueTime } from "../timing";

export type Pt = [number, number];

export const C = {
  gh: "#3B82F6",
  igf: "#22A06B",
  estrogen: "#E0628F",
  cartilage: "#BFD9F2",
  cartilageEdge: "#7FB0DE",
  bone: "#EAD9B5",
  boneEdge: "#C9AF7D",
  skin: "#F3D9C4",
  skinEdge: "#D9B597",
  brain: "#F2B8C6",
  liver: "#B5523B",
  vessel: "#E7A0A0",
};

// 口播念到某几个字时的帧号
export function useCue(text: string, duration: number) {
  const { fps } = useVideoConfig();
  return (cue: string | undefined, fallbackFraction: number) =>
    Math.round(cueTime(text, duration, cue, duration * fallbackFraction) * fps);
}

// 折线上按比例 t(0~1)取点
export function pointAt(pts: Pt[], t: number): Pt {
  const segs: number[] = [];
  let total = 0;
  for (let i = 1; i < pts.length; i++) {
    const d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
    segs.push(d);
    total += d;
  }
  let target = Math.max(0, Math.min(1, t)) * total;
  for (let i = 0; i < segs.length; i++) {
    if (target <= segs[i]) {
      const r = segs[i] ? target / segs[i] : 0;
      return [pts[i][0] + (pts[i + 1][0] - pts[i][0]) * r, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * r];
    }
    target -= segs[i];
  }
  return pts[pts.length - 1];
}

export function pathD(pts: Pt[]): string {
  return pts.map((p, i) => `${i ? "L" : "M"}${p[0]},${p[1]}`).join(" ");
}

// 一串粒子沿折线流动。从 start 帧开始,每隔 every 帧发一颗,每颗走 travel 帧
export const Flow: React.FC<{
  pts: Pt[];
  start: number;
  stop?: number;
  every?: number;
  travel?: number;
  color: string;
  r?: number;
  label?: string;
}> = ({ pts, start, stop, every = 8, travel = 60, color, r = 13, label }) => {
  const frame = useCurrentFrame();
  const out: React.ReactNode[] = [];
  const last = Math.min(frame, stop ?? Infinity);
  for (let s = start; s <= last; s += every) {
    const t = (frame - s) / travel;
    if (t < 0 || t > 1) continue;
    const [x, y] = pointAt(pts, t);
    const o = interpolate(t, [0, 0.08, 0.9, 1], [0, 1, 1, 0]);
    out.push(
      <g key={s} opacity={o}>
        <circle cx={x} cy={y} r={r} fill={color} />
        {label ? (
          <text x={x} y={y + 4} fontSize={r * 0.8} fill="#fff" textAnchor="middle" fontWeight={800}>
            {label}
          </text>
        ) : null}
      </g>,
    );
  }
  return <g>{out}</g>;
};

// 一次"脉冲":从中心向外扩散的一圈粒子
export const Burst: React.FC<{ x: number; y: number; at: number; color: string; n?: number; dist?: number }> = ({
  x,
  y,
  at,
  color,
  n = 10,
  dist = 120,
}) => {
  const frame = useCurrentFrame();
  const t = (frame - at) / 40;
  if (t < 0 || t > 1) return null;
  const o = interpolate(t, [0, 0.15, 1], [0, 1, 0]);
  return (
    <g opacity={o}>
      {Array.from({ length: n }).map((_, i) => {
        const a = (i / n) * Math.PI * 2;
        return <circle key={i} cx={x + Math.cos(a) * dist * t} cy={y + Math.sin(a) * dist * t} r={10} fill={color} />;
      })}
    </g>
  );
};

// 呼吸光晕,用于"这里正在起作用"
export const Glow: React.FC<{ x: number; y: number; r: number; color: string; from: number }> = ({ x, y, r, color, from }) => {
  const frame = useCurrentFrame();
  if (frame < from) return null;
  const k = 0.5 + 0.5 * Math.sin((frame - from) / 6);
  const o = fadeIn(frame, from, 10);
  return <circle cx={x} cy={y} r={r * (1 + 0.25 * k)} fill={color} opacity={0.25 * o * (0.6 + 0.4 * k)} />;
};

// 标注:一条引线 + 文字,在 at 帧时画出来
export const Callout: React.FC<{
  from: Pt;
  to: Pt;
  at: number;
  text: string;
  sub?: string;
  color?: string;
  align?: "start" | "end";
}> = ({ from, to, at, text, sub, color = theme.ink, align = "start" }) => {
  const frame = useCurrentFrame();
  const p = fadeIn(frame, at, 14);
  if (p <= 0) return null;
  const x = from[0] + (to[0] - from[0]) * p;
  const y = from[1] + (to[1] - from[1]) * p;
  const dx = align === "start" ? 16 : -16;
  return (
    <g>
      <circle cx={from[0]} cy={from[1]} r={8} fill={color} opacity={p} />
      <line x1={from[0]} y1={from[1]} x2={x} y2={y} stroke={color} strokeWidth={4} />
      <text
        x={to[0] + dx}
        y={to[1] + 14}
        fontSize={44}
        fontWeight={800}
        fill={color}
        textAnchor={align}
        opacity={fadeIn(frame, at + 8, 10)}
      >
        {text}
      </text>
      {sub ? (
        <text x={to[0] + dx} y={to[1] + 62} fontSize={30} fill={theme.sub} textAnchor={align} opacity={fadeIn(frame, at + 14, 10)}>
          {sub}
        </text>
      ) : null}
    </g>
  );
};

// 1920×1080 的 SVG 画布
export const Canvas: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <svg width={1920} height={1080} viewBox="0 0 1920 1080" style={{ position: "absolute", left: 0, top: 0, fontFamily: theme.font }}>
    {children}
  </svg>
);
