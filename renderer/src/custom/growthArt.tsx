// 「生长激素怎么让骨头长长」第二版:AI 生成的医学插画做底图,代码只负责动起来和标注。
// 底图由豆包 Seedream 生成(无文字),坐标按 1920×1080 画面读取。
import React from "react";
import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { fadeIn, pop } from "../anim";
import { theme } from "../theme";
import { Heading, Stage } from "../scenes/common";
import { Burst, C, Callout, Canvas, Flow, Glow, Pt, useCue } from "./kit";

type P = { text: string; duration: number };
const ART = "demo/gh/art/";

// 底图:可整体缩放/平移,并带极慢的推近,让静图有呼吸感
const Art: React.FC<{ src: string; s?: number; x?: number; y?: number; opacity?: number; drift?: number; fade?: boolean }> = ({
  src, s = 1, x = 0, y = 0, opacity = 1, drift = 0.03, fade = false,
}) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const z = 1 + drift * (frame / durationInFrames);
  return (
    <AbsoluteFill style={{ opacity }}>
      <Img
        src={staticFile(ART + src)}
        style={{
          position: "absolute", left: x, top: y, width: 1920 * s, height: 1080 * s,
          transform: `scale(${z})`, transformOrigin: "50% 50%",
          // 缩小摆放时,把图片四边羽化,避免露出底图的矩形边
          ...(fade
            ? {
                maskImage:
                  "linear-gradient(to bottom, transparent, black 16%, black 86%, transparent), linear-gradient(to right, transparent, black 3%, black 97%, transparent)",
                maskComposite: "intersect",
              }
            : {}),
        }}
      />
    </AbsoluteFill>
  );
};

const Legend: React.FC<{ x: number; y: number; color: string; title: string; sub?: string; at: number }> = ({ x, y, color, title, sub, at }) => {
  const frame = useCurrentFrame();
  const o = fadeIn(frame, at, 12);
  return (
    <g opacity={o} transform={`translate(${x + (1 - o) * 20}, ${y})`}>
      <circle cx={0} cy={0} r={20} fill={color} />
      <text x={36} y={14} fontSize={42} fontWeight={800} fill={theme.ink}>{title}</text>
      {sub ? <text x={36} y={60} fontSize={30} fill={theme.sub}>{sub}</text> : null}
    </g>
  );
};

const Badge: React.FC<{ x: number; y: number; w: number; text: string; at: number; dark?: boolean }> = ({ x, y, w, text, at, dark = true }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = pop(frame, fps, at);
  if (frame < at) return null;
  return (
    <g opacity={p} transform={`translate(${x}, ${y}) scale(${0.9 + 0.1 * p})`}>
      <rect x={-w / 2} y={-40} width={w} height={80} rx={40} fill={dark ? theme.ink : "#FFF4E0"} stroke={dark ? "none" : theme.accent} strokeWidth={3} />
      <text x={0} y={14} fontSize={38} fontWeight={800} fill={dark ? "#fff" : theme.ink} textAnchor="middle">{text}</text>
    </g>
  );
};

// ① 头部矢状剖面,垂体在夜里一阵阵释放生长激素
export const Pituitary2: React.FC<P> = ({ text, duration }) => {
  const frame = useCurrentFrame();
  const cue = useCue(text, duration);
  const tPit = cue("垂体", 0.3);
  const tGH = cue("生长激素", 0.5);
  const tNight = cue("夜里", 0.65);
  const tPulse = cue("一阵一阵", 0.8);
  const pit: Pt = [805, 515];
  const out: Pt[] = [pit, [770, 620], [730, 780], [710, 1000]];
  const night = fadeIn(frame, tNight, 15);
  return (
    <Stage>
      <Art src="1_head.png" />
      <Heading kicker="第一步" heading="总指挥：垂体" left={1330} />
      <Canvas>
        <Glow x={pit[0]} y={pit[1]} r={70} color={theme.accent} from={tPit} />
        {[0, 1, 2, 3, 4, 5].map((i) => (
          <Burst key={i} x={pit[0]} y={pit[1]} at={(i < 2 ? tGH : tPulse) + (i % 3) * 22} color={C.gh} n={10} dist={130} />
        ))}
        <Flow pts={out} start={tGH} every={10} travel={50} color={C.gh} r={15} label="GH" />
        <Callout from={[pit[0] + 30, pit[1] + 10]} to={[1320, 770]} at={tPit} text="垂体" sub="豌豆大小，在大脑底部" />
        <Legend x={1350} y={300} color={C.gh} title="生长激素（GH）" at={tGH} />
        <g opacity={night} transform={`translate(0, ${(1 - night) * 20})`}>
          <rect x={1330} y={380} width={500} height={250} rx={30} fill="#18264A" />
          <circle cx={1450} cy={480} r={56} fill="#F6E7A8" />
          <circle cx={1476} cy={462} r={50} fill="#18264A" />
          {[0, 1, 2].map((i) => (
            <text key={i} x={1560 + i * 44} y={510 - i * 34} fontSize={36 + i * 10} fill="#C8D3EE" fontWeight={800}
              opacity={fadeIn(frame, tNight + 10 + i * 8, 10)}>z</text>
          ))}
          <text x={1580} y={600} fontSize={38} fill="#F6E7A8" fontWeight={800} textAnchor="middle">夜里深睡时分泌最多</text>
        </g>
      </Canvas>
    </Stage>
  );
};

// ② 血液运输,肝脏产生 IGF-1,送到膝盖附近的生长板
export const Liver2: React.FC<P> = ({ text, duration }) => {
  const frame = useCurrentFrame();
  const cue = useCue(text, duration);
  const tLiver = cue("肝脏", 0.3);
  const tIgf = cue("简称", 0.55);
  const tBone = cue("送到骨头", 0.85);
  const toLiver: Pt[] = [[960, 120], [962, 210], [962, 320], [935, 362]];
  const ghBone: Pt[] = [[962, 210], [965, 480], [935, 560], [912, 680], [905, 770]];
  const igfBone: Pt[] = [[930, 385], [962, 430], [966, 490], [995, 560], [1008, 680], [1000, 770]];
  return (
    <Stage>
      <Art src="2_body.png" />
      <Heading kicker="第二步" heading="血液运输，肝脏接力" />
      <Canvas>
        <Glow x={940} y={370} r={80} color={C.igf} from={tIgf} />
        <Flow pts={toLiver} start={0} every={9} travel={40} color={C.gh} r={11} label="GH" />
        <Flow pts={igfBone} start={tIgf} every={9} travel={55} color={C.igf} r={11} />
        <Flow pts={ghBone} start={tBone - 25} every={10} travel={55} color={C.gh} r={11} label="GH" />
        <Glow x={905} y={770} r={45} color={theme.accent} from={tBone} />
        <Glow x={1000} y={770} r={45} color={theme.accent} from={tBone} />
        <Callout from={[880, 372]} to={[560, 440]} at={tLiver} text="肝脏" align="end" />
        <Callout from={[880, 770]} to={[560, 820]} at={tBone} text="膝盖附近的生长板" align="end" />
        <Legend x={1260} y={360} color={C.gh} title="生长激素 GH" sub="来自垂体" at={4} />
        <Legend x={1260} y={520} color={C.igf} title="IGF-1" sub="胰岛素样生长因子-1，主要由肝脏产生" at={tIgf} />
        <Badge x={1530} y={700} w={520} text="两者一起，把信号送到骨头" at={tBone} dark={false} />
      </Canvas>
    </Stage>
  );
};

// 长骨底图的摆放:缩放 0.88,左上偏移 (115,150)。生长板在 x≈493 / 1426,y≈414~828
const BONE = { s: 0.88, x: 115, y: 150 };
const PL: Pt = [493, 620];
const PR: Pt = [1426, 620];

// ③ 骨头从两端变长
export const Bone2: React.FC<P> = ({ text, duration }) => {
  const frame = useCurrentFrame();
  const cue = useCue(text, duration);
  const tMid = cue("不是中间", 0.2);
  const tEnds = cue("而是两端", 0.3);
  const tPlate = cue("生长板", 0.55);
  const tXray = cue("骨龄片", 0.85);
  const cross = fadeIn(frame, tMid, 8);
  const arr = fadeIn(frame, tEnds, 12);
  const wob = Math.sin(frame / 5) * 12 * arr;
  return (
    <Stage>
      <Art src="3_bone.png" {...BONE} drift={0} fade />
      <Heading kicker="第三步" heading="骨头从两端变长" />
      <Canvas>
        <g opacity={cross} transform={`translate(960, 620) scale(${0.6 + 0.4 * cross})`}>
          <circle r={70} fill="rgba(255,255,255,0.92)" stroke={theme.red} strokeWidth={8} />
          <path d="M-35,-35 L35,35 M35,-35 L-35,35" stroke={theme.red} strokeWidth={12} strokeLinecap="round" />
        </g>
        <g opacity={arr}>
          <path d={`M${120 - wob},620 l60,-45 l0,28 l80,0 l0,34 l-80,0 l0,28 Z`} fill={theme.accent} />
          <path d={`M${1800 + wob},620 l-60,-45 l0,28 l-80,0 l0,34 l80,0 l0,28 Z`} fill={theme.accent} />
        </g>
        <Glow x={PL[0]} y={PL[1]} r={55} color={C.gh} from={tPlate} />
        <Glow x={PR[0]} y={PR[1]} r={55} color={C.gh} from={tPlate} />
        <Callout from={[PL[0], 430]} to={[620, 300]} at={tPlate} text="生长板（骺板）" sub="一层软骨" color={C.gh} />
        <Callout from={[PR[0], 430]} to={[1300, 300]} at={tPlate + 6} text="生长板" color={C.gh} align="end" />
        <Badge x={960} y={870} w={560} text="拍骨龄片，看的正是它" at={tXray} />
      </Canvas>
    </Stage>
  );
};

// 生长板组织图上四个区的位置(1920×1080 坐标)
const ZONES = [
  { y0: 80, y1: 310, name: "静止区", note: "储备细胞" },
  { y0: 310, y1: 550, name: "增殖区", note: "分裂：一个变两个，叠成柱" },
  { y0: 550, y1: 790, name: "肥大区", note: "细胞长大" },
  { y0: 790, y1: 900, name: "成骨区", note: "被新骨替代" },
];

// ④ 放大看生长板:四个区按口播依次高亮
export const Zones2: React.FC<P> = ({ text, duration }) => {
  const frame = useCurrentFrame();
  const cue = useCue(text, duration);
  const marks = [cue("一列一列", 0.2), cue("分裂", 0.35), cue("长大", 0.6), cue("骨头替代", 0.85)];
  let hl = -1;
  marks.forEach((m, i) => (frame >= m ? (hl = i) : null));
  const z = hl >= 0 ? ZONES[hl] : null;
  const box = interpolate(frame, [marks[0], marks[0] + 10], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  // 分裂演示:放大镜里一个细胞一分为二
  const splitOn = frame >= marks[1] && frame < marks[2];
  const gap = splitOn ? 18 * interpolate((frame - marks[1]) % 45, [0, 28, 45], [0, 1, 1]) : 0;
  return (
    <Stage>
      <Art src="4_plate.png" />
      <Heading kicker="第四步" heading="放大看生长板" />
      <Canvas>
        {/* 未高亮的区域稍微压暗,突出当前区 */}
        {z ? (
          <>
            <rect x={660} y={0} width={610} height={z.y0} fill="#F7F8FA" opacity={0.45 * box} />
            <rect x={660} y={z.y1} width={610} height={1080 - z.y1} fill="#F7F8FA" opacity={0.45 * box} />
            <rect x={660} y={z.y0} width={610} height={z.y1 - z.y0} rx={16} fill="none" stroke={theme.accent} strokeWidth={6} opacity={box} />
          </>
        ) : null}
        {splitOn ? (
          <g opacity={fadeIn(frame, marks[1], 8)}>
            <line x1={900} y1={450} x2={520} y2={560} stroke={theme.accent} strokeWidth={3} />
            <circle cx={420} cy={580} r={100} fill="#fff" stroke={theme.accent} strokeWidth={5} />
            <ellipse cx={420} cy={580 - gap} rx={50} ry={22} fill="#CFE3F5" stroke="#7FB0DE" strokeWidth={3} />
            <ellipse cx={420} cy={580 + gap} rx={50} ry={22} fill="#CFE3F5" stroke="#7FB0DE" strokeWidth={3} />
            <circle cx={420} cy={580 - gap} r={7} fill="#7FB0DE" />
            <circle cx={420} cy={580 + gap} r={7} fill="#7FB0DE" />
          </g>
        ) : null}
        {ZONES.map((zz, i) => {
          const o = fadeIn(frame, marks[i], 12);
          const active = hl === i;
          const y = (zz.y0 + zz.y1) / 2;
          return (
            <g key={i} opacity={o} transform={`translate(${1310 + (1 - o) * 30}, ${y})`}>
              <text x={0} y={0} fontSize={46} fontWeight={800} fill={active ? theme.accent : theme.ink}>{zz.name}</text>
              <text x={0} y={46} fontSize={30} fill={theme.sub}>{zz.note}</text>
            </g>
          );
        })}
        <g opacity={fadeIn(frame, 0, 10)}>
          <text x={630} y={330} fontSize={30} fill={theme.sub} textAnchor="end">靠骨骺一侧 ↑</text>
          <text x={630} y={850} fontSize={30} fill={theme.sub} textAnchor="end">靠骨干一侧 ↓</text>
        </g>
      </Canvas>
    </Stage>
  );
};

// ⑤ 持续推进:细胞一层层往下变成骨,骨头被推长
export const Push2: React.FC<P> = ({ text, duration }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const cue = useCue(text, duration);
  const tTop = cue("上面", 0.3);
  const tBottom = cue("下面", 0.55);
  const tLong = cue("推长", 0.8);
  const cols = [740, 820, 900, 980, 1060, 1140, 1210];
  const grow = interpolate(frame, [0, durationInFrames], [0, 1], { extrapolateRight: "clamp" });
  // 向下流动的箭头,表示细胞不断"被推向"骨干一侧
  const chevrons: React.ReactNode[] = [];
  cols.forEach((x, ci) => {
    for (let k = 0; k < 5; k++) {
      const t = ((frame / 70 + k / 5 + ci * 0.13) % 1);
      const y = 330 + t * 470;
      const o = interpolate(t, [0, 0.15, 0.85, 1], [0, 0.9, 0.9, 0]);
      const c = y > 760 ? C.boneEdge : y > 560 ? "#E58A9A" : "#5E9BD6";
      chevrons.push(
        <path key={`${ci}-${k}`} d={`M${x - 14},${y - 8} L${x},${y + 6} L${x + 14},${y - 8}`} stroke={c} strokeWidth={6}
          fill="none" strokeLinecap="round" strokeLinejoin="round" opacity={o} />,
      );
    }
  });
  const barH = 260 + 140 * grow;
  return (
    <Stage>
      <Art src="4_plate.png" drift={0} />
      <Heading kicker="第五步" heading="骨头被一点点推长" />
      <Canvas>
        {chevrons}
        <g opacity={fadeIn(frame, tTop, 12)} transform="translate(1310, 200)">
          <text fontSize={44} fontWeight={800} fill="#3F7FC4">上面：不断生出新软骨</text>
        </g>
        <g opacity={fadeIn(frame, tBottom, 12)} transform="translate(1310, 860)">
          <text fontSize={44} fontWeight={800} fill={C.boneEdge}>下面：不断变成骨头</text>
        </g>
        {/* 左边:骨头长度条,随时间变长 */}
        <g opacity={fadeIn(frame, 6, 12)}>
          <text x={300} y={340} fontSize={34} fontWeight={800} fill={theme.ink} textAnchor="middle">骨头长度</text>
          <rect x={260} y={860 - barH} width={80} height={barH} rx={16} fill={C.bone} stroke={C.boneEdge} strokeWidth={4} />
          <rect x={250} y={860 - barH - 14} width={100} height={20} rx={8} fill={C.cartilage} stroke={C.cartilageEdge} strokeWidth={3} />
          <g opacity={fadeIn(frame, tLong, 10)}>
            <path d={`M380,${860 - barH} l0,${barH - 260} `} stroke={theme.accent} strokeWidth={8} />
            <text x={400} y={860 - barH + 40} fontSize={40} fontWeight={800} fill={theme.accent}>↑ 变长</text>
          </g>
        </g>
      </Canvas>
    </Stage>
  );
};

// ⑥ 性激素让生长板闭合:底图从"有软骨带"渐变成"只剩骺线"
export const Closure2: React.FC<P> = ({ text, duration }) => {
  const frame = useCurrentFrame();
  const cue = useCue(text, duration);
  const tE = cue("雌激素", 0.25);
  const tThin = cue("越来越薄", 0.35);
  const tLine = cue("骺线", 0.7);
  const tFix = cue("定型", 0.9);
  const closed = interpolate(frame, [tThin, tLine], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <Stage>
      <Art src="3_bone.png" {...BONE} drift={0} fade />
      <Art src="6_closed_edit.png" {...BONE} drift={0} opacity={closed} fade />
      <Heading kicker="第六步" heading="生长板闭合，身高定型" />
      <Canvas>
        <Flow pts={[[1100, 230], [700, 360], [PL[0], 520]]} start={tE} stop={tLine} every={9} travel={45} color={C.estrogen} r={12} label="E" />
        <Flow pts={[[1100, 230], [1300, 360], [PR[0], 520]]} start={tE + 4} stop={tLine} every={9} travel={45} color={C.estrogen} r={12} label="E" />
        <Legend x={1180} y={200} color={C.estrogen} title="性激素（尤其雌激素）" at={tE} />
        <Callout from={[PL[0], 800]} to={[640, 880]} at={tLine} text="骺线" color={theme.red} />
        <Callout from={[PR[0], 800]} to={[1290, 880]} at={tLine + 4} text="骺线" color={theme.red} align="end" />
        <Badge x={960} y={880} w={380} text="身高基本定型" at={tFix} />
      </Canvas>
    </Stage>
  );
};

// 圆形缩略图:从底图里裁一块
const Thumb: React.FC<{ src: string; cx: number; cy: number; zoom: number; size: number }> = ({ src, cx, cy, zoom, size }) => (
  <div style={{
    width: size, height: size, borderRadius: size / 2, overflow: "hidden", position: "relative",
    boxShadow: "inset 0 0 0 4px rgba(255,255,255,0.8)", background: "#fff",
  }}>
    <Img src={staticFile(ART + src)} style={{
      position: "absolute", width: 1920 * zoom, height: 1080 * zoom,
      left: size / 2 - cx * zoom, top: size / 2 - cy * zoom,
    }} />
  </div>
);

const Dot: React.FC<{ color: string; label: string; size: number }> = ({ color, label, size }) => (
  <div style={{
    width: size, height: size, borderRadius: size / 2, background: `radial-gradient(circle at 35% 35%, #fff 0%, ${color} 45%)`,
    display: "flex", alignItems: "center", justifyContent: "center", color: "#fff", fontWeight: 900, fontSize: 40,
  }}>{label}</div>
);

// ⑦ 总结链条,每个节点带插画缩略图
export const Summary2: React.FC<P> = ({ text, duration }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const cue = useCue(text, duration);
  const S = 150;
  const nodes: { t: string; c: string; cue: string; pic: React.ReactNode }[] = [
    { t: "垂体", c: theme.accent, cue: "垂体", pic: <Thumb src="1_head.png" cx={805} cy={500} zoom={1.4} size={S} /> },
    { t: "生长激素", c: C.gh, cue: "分泌生长激素", pic: <Dot color={C.gh} label="GH" size={S} /> },
    { t: "肝脏", c: C.liver, cue: "肝脏", pic: <Thumb src="2_body.png" cx={945} cy={372} zoom={1.6} size={S} /> },
    { t: "IGF-1", c: C.igf, cue: "产生", pic: <Dot color={C.igf} label="IGF" size={S} /> },
    { t: "生长板", c: "#5E9BD6", cue: "生长板", pic: <Thumb src="4_plate.png" cx={960} cy={480} zoom={0.55} size={S} /> },
    { t: "骨头变长", c: theme.red, cue: "骨头就变长", pic: <Thumb src="3_bone.png" cx={440} cy={540} zoom={0.3} size={S} /> },
  ];
  const w = 240, gap = 50, x0 = (1920 - (nodes.length * w + (nodes.length - 1) * gap)) / 2;
  return (
    <Stage>
      <Heading kicker="总结" heading="一条链看懂长高" />
      {nodes.map((n, i) => {
        const at = cue(n.cue, 0.1 + i * 0.14);
        const p = pop(frame, fps, at);
        const x = x0 + i * (w + gap);
        return (
          <React.Fragment key={i}>
            <div style={{
              position: "absolute", left: x, top: 360, width: w, height: 300, borderRadius: 28,
              background: theme.card, border: `5px solid ${n.c}`, boxShadow: "0 14px 40px rgba(30,50,80,0.12)",
              display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 22,
              opacity: p, transform: `translateY(${(1 - p) * 50}px)`,
            }}>
              {n.pic}
              <div style={{ fontSize: 42, fontWeight: 900, color: theme.ink }}>{n.t}</div>
            </div>
            {i < nodes.length - 1 ? (
              <div style={{
                position: "absolute", left: x + w, top: 470, width: gap, textAlign: "center",
                fontSize: 52, fontWeight: 900, color: theme.accent,
                opacity: fadeIn(frame, cue(nodes[i + 1].cue, 0.1 + (i + 1) * 0.14) - 6, 8),
              }}>→</div>
            ) : null}
          </React.Fragment>
        );
      })}
      <div style={{
        position: "absolute", left: 0, right: 0, top: 730, textAlign: "center", fontSize: 38, color: theme.sub,
        opacity: fadeIn(frame, cue("软骨细胞", 0.7), 12),
      }}>
        生长板里：软骨细胞 分裂 → 长大 → 变成骨
      </div>
    </Stage>
  );
};

export const growthArtScenes: Record<string, React.FC<P>> = {
  "gh2-pituitary": Pituitary2,
  "gh2-liver": Liver2,
  "gh2-bone": Bone2,
  "gh2-zones": Zones2,
  "gh2-push": Push2,
  "gh2-closure": Closure2,
  "gh2-summary": Summary2,
};
