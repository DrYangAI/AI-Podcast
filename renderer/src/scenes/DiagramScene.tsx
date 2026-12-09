// 机制图解:AI 生成的医学插画做底图,上面按口播节奏叠加标注、箭头、粒子流动和镜头推近。
// 标注位置是相对坐标(0~1),由后端用视觉模型在底图上自动定位。
import React from "react";
import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig, Easing } from "remotion";
import { fadeIn, pop } from "../anim";
import { theme } from "../theme";
import type { DiagramMark, DiagramScene as DiagramSceneT } from "../types";
import { Flow, Pt, useCue } from "../custom/kit";
import { Heading, Stage } from "./common";

const W = 1920;
const H = 1080;
const PAN = 200; // 为了让标注避开标题和字幕,镜头最多平移的像素
const PALETTE = ["#E8A33D", "#3B82F6", "#22A06B", "#E0628F", "#8B5CF6"];

type Map = (p: [number, number]) => Pt;

// 画面安全区:避开左上角标题和底部字幕
const SAFE = { x0: 60, x1: W - 60, y0: 230, y1: 880 };
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));

// 二次贝塞尔曲线上的采样点,让箭头和粒子走弧线而不是直线
function curve(a: Pt, b: Pt, bend = 0.18, n = 24): Pt[] {
  const mx = (a[0] + b[0]) / 2;
  const my = (a[1] + b[1]) / 2;
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const c: Pt = [mx - dy * bend, my + dx * bend];
  const out: Pt[] = [];
  for (let i = 0; i <= n; i++) {
    const t = i / n;
    out.push([
      (1 - t) * (1 - t) * a[0] + 2 * (1 - t) * t * c[0] + t * t * b[0],
      (1 - t) * (1 - t) * a[1] + 2 * (1 - t) * t * c[1] + t * t * b[1],
    ]);
  }
  return out;
}

// 文字标签:白底圆角框,保证在任何底图上都看得清
const Tag: React.FC<{ x: number; y: number; text: string; color: string; o: number; size?: number }> = ({ x, y, text, color, o, size = 40 }) => {
  const w = Array.from(text).reduce((s, ch) => s + (ch.charCodeAt(0) > 255 ? size : size * 0.58), 0) + 44;
  const h = size + 30;
  const left = clamp(x - w / 2, SAFE.x0, SAFE.x1 - w);
  const top = clamp(y - h / 2, SAFE.y0 - 40, SAFE.y1 - h + 40);
  return (
    <g opacity={o} transform={`translate(${left}, ${top + (1 - o) * 14})`}>
      <rect width={w} height={h} rx={h / 2} fill="#FFFFFF" fillOpacity={0.94} stroke={color} strokeWidth={4} />
      <text x={w / 2} y={h / 2 + size * 0.36} fontSize={size} fontWeight={800} fill={theme.ink} textAnchor="middle">
        {text}
      </text>
    </g>
  );
};

// 标注点:脉冲圆圈 + 引线 + 标签,标签朝离画面中心的方向摆
const PointMark: React.FC<{ m: DiagramMark; at: number; color: string; px: Map }> = ({ m, at, color, px }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (!m.at || frame < at) return null;
  const [x, y] = px(m.at);
  const p = pop(frame, fps, at);
  const k = 0.5 + 0.5 * Math.sin((frame - at) / 7);
  let vx = x - W / 2;
  let vy = y - H / 2;
  const len = Math.hypot(vx, vy) || 1;
  vx /= len;
  vy /= len;
  if (len < 120) [vx, vy] = [0.7, -0.7];
  const lx = clamp(x + vx * 190, SAFE.x0 + 80, SAFE.x1 - 80);
  const ly = clamp(y + vy * 150, SAFE.y0, SAFE.y1);
  const line = fadeIn(frame, at + 4, 12);
  return (
    <g>
      <circle cx={x} cy={y} r={58 * (1 + 0.18 * k)} fill={color} opacity={0.18 * p} />
      <circle cx={x} cy={y} r={40 * p} fill="none" stroke={color} strokeWidth={6} opacity={0.95} />
      <circle cx={x} cy={y} r={9} fill={color} opacity={p} />
      {m.text ? (
        <>
          <line x1={x + vx * 40} y1={y + vy * 40} x2={x + vx * 40 + (lx - x - vx * 40) * line} y2={y + vy * 40 + (ly - y - vy * 40) * line}
                stroke={color} strokeWidth={4} />
          <Tag x={lx} y={ly} text={m.text} color={color} o={fadeIn(frame, at + 10, 10)} />
        </>
      ) : null}
    </g>
  );
};

// 箭头:沿弧线逐渐画出,末端带箭头,中点放标签
const ArrowMark: React.FC<{ m: DiagramMark; at: number; color: string; px: Map }> = ({ m, at, color, px }) => {
  const frame = useCurrentFrame();
  if (!m.at || !m.from || frame < at) return null;
  const pts = curve(px(m.from), px(m.at));
  const p = interpolate(frame, [at, at + 24], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.out(Easing.cubic) });
  const n = Math.max(1, Math.round(p * (pts.length - 1)));
  const shown = pts.slice(0, n + 1);
  const end = shown[shown.length - 1];
  const prev = shown[Math.max(0, shown.length - 2)];
  const ang = Math.atan2(end[1] - prev[1], end[0] - prev[0]);
  const head = 26;
  const mid = pts[Math.floor(pts.length / 2)];
  return (
    <g>
      <path d={shown.map((q, i) => `${i ? "L" : "M"}${q[0]},${q[1]}`).join(" ")} fill="none" stroke="#FFFFFF" strokeWidth={16} strokeLinecap="round" opacity={0.8} />
      <path d={shown.map((q, i) => `${i ? "L" : "M"}${q[0]},${q[1]}`).join(" ")} fill="none" stroke={color} strokeWidth={9} strokeLinecap="round" />
      <polygon
        points={`${end[0]},${end[1]} ${end[0] - head * Math.cos(ang - 0.45)},${end[1] - head * Math.sin(ang - 0.45)} ${end[0] - head * Math.cos(ang + 0.45)},${end[1] - head * Math.sin(ang + 0.45)}`}
        fill={color}
      />
      {m.text ? <Tag x={mid[0]} y={mid[1] - 56} text={m.text} color={color} o={fadeIn(frame, at + 18, 10)} size={36} /> : null}
    </g>
  );
};

// 粒子流:从起点源源不断流向终点(激素运输、血流、信号传递)
const FlowMark: React.FC<{ m: DiagramMark; at: number; color: string; px: Map }> = ({ m, at, color, px }) => {
  const frame = useCurrentFrame();
  if (!m.at || !m.from || frame < at) return null;
  const a = px(m.from);
  const pts = curve(a, px(m.at), 0.12);
  return (
    <g>
      <path d={pts.map((q, i) => `${i ? "L" : "M"}${q[0]},${q[1]}`).join(" ")} fill="none" stroke={color} strokeWidth={4}
            strokeDasharray="10 14" opacity={0.55 * fadeIn(frame, at, 10)} />
      <Flow pts={pts} start={at} every={7} travel={50} color={color} r={14} />
      {m.text ? <Tag x={a[0]} y={a[1] - 70} text={m.text} color={color} o={fadeIn(frame, at + 6, 10)} size={36} /> : null}
    </g>
  );
};

// 镜头:整体缓慢推近;遇到 zoom 标注时把镜头推向该位置。
// 标注画在镜头之外,用 map 把底图坐标换算到屏幕坐标,这样推近时文字大小不变、也不会被推出画面
function camera(frame: number, total: number, zooms: { at: number; m: DiagramMark }[], base: Pt) {
  let s = 1 + 0.04 * (frame / Math.max(1, total));
  let cx = base[0];
  let cy = base[1];
  for (const z of zooms) {
    if (!z.m.at || frame < z.at) continue;
    const t = interpolate(frame, [z.at, z.at + 36], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.inOut(Easing.cubic) });
    const target = z.m.scale ?? 1.6;
    const tx = z.m.at[0] * W;
    const ty = z.m.at[1] * H;
    s = s + (target - s) * t;
    cx = cx + (tx - cx) * t;
    cy = cy + (ty - cy) * t;
  }
  // 推近后尽量不露出底图边缘(底图四边已羽化,允许少量平移)
  const half = (v: number, size: number) => clamp(v, size / (2 * s) - PAN, size - size / (2 * s) + PAN);
  cx = half(cx, W);
  cy = half(cy, H);
  const map: Map = (p) => [(p[0] * W - cx) * s + W / 2, (p[1] * H - cy) * s + H / 2];
  return { css: `translate(${W / 2}px, ${H / 2}px) scale(${s}) translate(${-cx}px, ${-cy}px)`, map };
}

export const DiagramScene: React.FC<{ scene: DiagramSceneT; text: string; duration: number }> = ({ scene, text, duration }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const cue = useCue(text, duration);
  const marks = scene.marks ?? [];
  const timed = marks.map((m, i) => ({ m, at: cue(m.cue, 0.12 + (0.7 * (i + 1)) / (marks.length + 1)) }));
  const zooms = timed.filter((t) => t.m.kind === "zoom");
  // 标注落在标题区或字幕区时,整体平移画面把它们挪进安全区
  const ys = marks.flatMap((m) => [m.at, m.from]).filter(Boolean).map((p) => p![1] * H);
  let by = H / 2;
  if (ys.length) {
    const lo = Math.min(...ys);
    const hi = Math.max(...ys);
    if (hi > SAFE.y1 - 40) by += Math.min(PAN, hi - (SAFE.y1 - 40));
    else if (lo < SAFE.y0 + 30) by -= Math.min(PAN, SAFE.y0 + 30 - lo);
  }
  const cam = camera(frame, durationInFrames, zooms, [W / 2, by]);
  let colorIdx = 0;
  const colors = timed.map((t) => t.m.color || (t.m.kind === "zoom" ? "" : PALETTE[colorIdx++ % PALETTE.length]));

  return (
    <Stage>
      <AbsoluteFill style={{ transform: cam.css, transformOrigin: "0 0" }}>
        {scene.art ? (
          <Img
            src={staticFile(scene.art)}
            style={{
              position: "absolute", left: 0, top: 0, width: W, height: H, objectFit: "cover",
              // 四边羽化,平移时露出的边缘和背景自然融合
              maskImage:
                "linear-gradient(to bottom, transparent, black 6%, black 94%, transparent), linear-gradient(to right, transparent, black 4%, black 96%, transparent)",
              maskComposite: "intersect",
            }}
          />
        ) : (
          <AbsoluteFill style={{ background: "linear-gradient(135deg, #EEF3FA, #F7F8FA)" }} />
        )}
      </AbsoluteFill>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: "absolute", left: 0, top: 0, fontFamily: theme.font }}>
        {timed.map(({ m, at }, i) => {
          const c = colors[i];
          if (m.kind === "point") return <PointMark key={i} m={m} at={at} color={c} px={cam.map} />;
          if (m.kind === "arrow") return <ArrowMark key={i} m={m} at={at} color={c} px={cam.map} />;
          if (m.kind === "flow") return <FlowMark key={i} m={m} at={at} color={c} px={cam.map} />;
          return null;
        })}
      </svg>
      {/* 左上角柔光,托住标题 */}
      <AbsoluteFill
        style={{
          background: "radial-gradient(ellipse 1100px 420px at 0% 0%, rgba(247,248,250,0.96) 0%, rgba(247,248,250,0.82) 45%, rgba(247,248,250,0) 100%)",
        }}
      />
      <Heading kicker={scene.kicker} heading={scene.heading} />
      {!scene.art ? (
        <div style={{ position: "absolute", left: 0, right: 0, top: 500, textAlign: "center", fontSize: 40, color: theme.sub }}>
          插画还没有生成
        </div>
      ) : null}
    </Stage>
  );
};
