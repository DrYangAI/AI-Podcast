// 「生长激素怎么让骨头长长」的 7 段专属机制动画。
// 这是"一次性定制动画"的示范:每个画面单独设计,但都用 kit.tsx 里的通用积木。
import React from "react";
import { interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { fadeIn, pop } from "../anim";
import { theme } from "../theme";
import { Heading, Stage } from "../scenes/common";
import { Burst, C, Callout, Canvas, Flow, Glow, Pt, pathD, useCue } from "./kit";

type P = { text: string; duration: number };

// ① 垂体:头部侧面剖视,垂体在夜里一阵阵释放生长激素
export const Pituitary: React.FC<P> = ({ text, duration }) => {
  const frame = useCurrentFrame();
  const cue = useCue(text, duration);
  const tPit = cue("垂体", 0.3);
  const tGH = cue("生长激素", 0.5);
  const tNight = cue("夜里", 0.65);
  const tPulse = cue("一阵一阵", 0.8);
  const head = pop(frame, 30, 0);
  const pit: Pt = [905, 640];
  const neck: Pt[] = [pit, [880, 720], [850, 830], [830, 960]];
  const night = fadeIn(frame, tNight, 15);
  return (
    <Stage>
      <Heading kicker="第一步" heading="总指挥：垂体" />
      <Canvas>
        {/* 夜晚:右侧一张"夜里深睡"卡片 */}
        <g opacity={night} transform={`translate(0, ${(1 - night) * 20})`}>
          <rect x={1250} y={250} width={520} height={330} rx={30} fill="#18264A" />
          <circle cx={1400} cy={390} r={70} fill="#F6E7A8" />
          <circle cx={1432} cy={370} r={62} fill="#18264A" />
          {[0, 1, 2].map((i) => (
            <text key={i} x={1530 + i * 50} y={420 - i * 40} fontSize={40 + i * 10} fill="#C8D3EE" fontWeight={800}
              opacity={fadeIn(frame, tNight + 10 + i * 8, 10)}>z</text>
          ))}
          <text x={1510} y={540} fontSize={44} fill="#F6E7A8" fontWeight={800} textAnchor="middle">夜里深睡时分泌最多</text>
        </g>
        <g transform="translate(130, 120) scale(0.78)">
        <g opacity={head} transform={`translate(0, ${(1 - head) * 30})`}>
          {/* 头部侧面 */}
          <path
            d="M720,1000 C650,900 610,760 615,600 C622,420 760,320 900,325 C1050,330 1125,440 1112,560 L1135,640 L1170,700 L1125,718 C1130,760 1115,800 1095,820 C1075,860 1015,870 975,860 L960,1000 Z"
            fill={C.skin}
            stroke={C.skinEdge}
            strokeWidth={5}
          />
          {/* 大脑 */}
          <ellipse cx={860} cy={500} rx={205} ry={140} fill={C.brain} stroke="#D98EA2" strokeWidth={4} />
          {[0, 1, 2, 3].map((i) => (
            <path key={i} d={`M${700 + i * 90},${420 + (i % 2) * 30} q30,40 0,80`} stroke="#D98EA2" strokeWidth={4} fill="none" />
          ))}
          {/* 垂体柄 + 垂体 */}
          <line x1={895} y1={630 - 22} x2={pit[0]} y2={pit[1]} stroke="#D98EA2" strokeWidth={6} />
          <Glow x={pit[0]} y={pit[1]} r={45} color={C.gh} from={tPit} />
          <circle cx={pit[0]} cy={pit[1]} r={18} fill={theme.accent} stroke="#B97A1E" strokeWidth={3} />
        </g>
        {/* 生长激素释放:一阵一阵的脉冲 */}
        {[0, 1, 2, 3, 4, 5].map((i) => (
          <Burst key={i} x={pit[0]} y={pit[1]} at={(i < 2 ? tGH : tPulse) + (i % 3) * 22} color={C.gh} n={9} dist={110} />
        ))}
        <Flow pts={neck} start={tGH} every={10} travel={45} color={C.gh} r={14} label="GH" />
        </g>
        <Callout from={[130 + pit[0] * 0.78 + 16, 120 + pit[1] * 0.78 + 8]} to={[1080, 760]} at={tPit} text="垂体" sub="豌豆大小，在大脑底部" />
        <g opacity={fadeIn(frame, tGH, 12)}>
          <circle cx={1272} cy={666} r={20} fill={C.gh} />
          <text x={1305} y={680} fontSize={42} fontWeight={800} fill={theme.ink}>生长激素（GH）</text>
        </g>
      </Canvas>
    </Stage>
  );
};

// ② 血液运输 + 肝脏产生 IGF-1,两者送到骨头
export const Liver: React.FC<P> = ({ text, duration }) => {
  const frame = useCurrentFrame();
  const cue = useCue(text, duration);
  const tLiver = cue("肝脏", 0.3);
  const tIgf = cue("简称", 0.55);
  const tBone = cue("送到骨头", 0.85);
  const body = pop(frame, 30, 0);
  const pit: Pt = [760, 300];
  const toLiver: Pt[] = [pit, [760, 410], [735, 470], [700, 545]];
  const ghToBone: Pt[] = [pit, [770, 410], [800, 600], [818, 760], [818, 870]];
  const igfToBone: Pt[] = [[700, 560], [690, 660], [700, 760], [702, 870]];
  const liverOn = fadeIn(frame, tLiver, 12);
  return (
    <Stage>
      <Heading kicker="第二步" heading="血液运输，肝脏接力" />
      <Canvas>
        <g opacity={body} transform="translate(0, 20)">
          {/* 身体 */}
          <circle cx={760} cy={300} r={78} fill={C.skin} stroke={C.skinEdge} strokeWidth={5} />
          <rect x={720} y={372} width={80} height={40} fill={C.skin} />
          <path d="M610,420 Q760,395 910,420 L890,760 L630,760 Z" fill={C.skin} stroke={C.skinEdge} strokeWidth={5} />
          <rect x={645} y={755} width={112} height={300} rx={40} fill={C.skin} stroke={C.skinEdge} strokeWidth={5} />
          <rect x={763} y={755} width={112} height={300} rx={40} fill={C.skin} stroke={C.skinEdge} strokeWidth={5} />
          {/* 腿骨 */}
          <rect x={688} y={800} width={28} height={220} rx={14} fill={C.bone} stroke={C.boneEdge} strokeWidth={3} />
          <rect x={805} y={800} width={28} height={220} rx={14} fill={C.bone} stroke={C.boneEdge} strokeWidth={3} />
          {/* 血管 */}
          <path d={pathD(toLiver)} stroke={C.vessel} strokeWidth={10} fill="none" strokeLinecap="round" />
          <path d={pathD(ghToBone)} stroke={C.vessel} strokeWidth={10} fill="none" strokeLinecap="round" />
          <path d={pathD(igfToBone)} stroke={C.vessel} strokeWidth={10} fill="none" strokeLinecap="round" />
          {/* 肝脏 */}
          <Glow x={690} y={565} r={70} color={C.igf} from={tIgf} />
          <path d="M620,545 Q660,500 760,520 Q790,540 760,580 Q700,620 640,600 Q605,580 620,545 Z" fill={C.liver}
            opacity={0.55 + 0.45 * liverOn} />
          <circle cx={pit[0]} cy={pit[1] - 10} r={12} fill={theme.accent} />
        </g>
        <g transform="translate(0, 20)">
          <Flow pts={toLiver} start={0} every={9} travel={40} color={C.gh} r={12} label="GH" />
          <Flow pts={ghToBone} start={tBone - 20} every={10} travel={50} color={C.gh} r={12} label="GH" />
          <Flow pts={igfToBone} start={tIgf} every={9} travel={45} color={C.igf} r={12} />
          <Glow x={760} y={940} r={110} color={theme.accent} from={tBone} />
        </g>
        <Callout from={[600, 585]} to={[380, 640]} at={tLiver} text="肝脏" align="end" />
        <Callout from={[825, 930]} to={[1010, 960]} at={tBone} text="骨头" />
        {/* 图例 */}
        <g transform="translate(1180, 380)">
          <g opacity={fadeIn(frame, 5, 12)}>
            <circle cx={0} cy={0} r={22} fill={C.gh} />
            <text x={40} y={14} fontSize={44} fontWeight={800} fill={theme.ink}>生长激素 GH</text>
            <text x={40} y={64} fontSize={30} fill={theme.sub}>来自垂体</text>
          </g>
          <g opacity={fadeIn(frame, tIgf, 12)} transform="translate(0, 160)">
            <circle cx={0} cy={0} r={22} fill={C.igf} />
            <text x={40} y={14} fontSize={44} fontWeight={800} fill={theme.ink}>IGF-1</text>
            <text x={40} y={64} fontSize={30} fill={theme.sub}>胰岛素样生长因子-1，主要由肝脏产生</text>
          </g>
          <g opacity={fadeIn(frame, tBone, 12)} transform="translate(0, 320)">
            <rect x={-22} y={-30} width={600} height={80} rx={20} fill="#FFF4E0" stroke={theme.accent} strokeWidth={3} />
            <text x={0} y={22} fontSize={40} fontWeight={800} fill={theme.ink}>两者一起 → 把"长高"信号送到骨头</text>
          </g>
        </g>
      </Canvas>
    </Stage>
  );
};

// 一根横放的长骨示意图,plate=生长板厚度(像素)
const LongBone: React.FC<{ plate: number; plateColor?: string; y?: number }> = ({ plate, plateColor = C.cartilage, y = 600 }) => (
  <g>
    <rect x={500} y={y - 70} width={920} height={140} fill={C.bone} stroke={C.boneEdge} strokeWidth={5} />
    <ellipse cx={420} cy={y} rx={150} ry={175} fill={C.bone} stroke={C.boneEdge} strokeWidth={5} />
    <ellipse cx={1500} cy={y} rx={150} ry={175} fill={C.bone} stroke={C.boneEdge} strokeWidth={5} />
    <rect x={500} y={y - 69} width={920} height={138} fill={C.bone} />
    {/* 生长板 */}
    <rect x={520 - plate / 2} y={y - 150} width={plate} height={300} rx={Math.min(8, plate / 2)} fill={plateColor} stroke={C.cartilageEdge} strokeWidth={plate > 6 ? 3 : 0} />
    <rect x={1400 - plate / 2} y={y - 150} width={plate} height={300} rx={Math.min(8, plate / 2)} fill={plateColor} stroke={C.cartilageEdge} strokeWidth={plate > 6 ? 3 : 0} />
  </g>
);

// ③ 骨头从两端变长:生长板的位置
export const Bone: React.FC<P> = ({ text, duration }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const cue = useCue(text, duration);
  const tMid = cue("不是中间", 0.2);
  const tEnds = cue("而是两端", 0.3);
  const tPlate = cue("生长板", 0.55);
  const tXray = cue("骨龄片", 0.85);
  const b = pop(frame, fps, 0);
  const cross = fadeIn(frame, tMid, 8);
  const arr = fadeIn(frame, tEnds, 12);
  const wob = Math.sin(frame / 5) * 12 * arr;
  return (
    <Stage>
      <Heading kicker="第三步" heading="骨头从两端变长" />
      <Canvas>
        <g opacity={b} transform={`translate(0, ${(1 - b) * 40})`}>
          <LongBone plate={30} y={620} />
        </g>
        <Glow x={520} y={620} r={60} color={C.gh} from={tPlate} />
        <Glow x={1400} y={620} r={60} color={C.gh} from={tPlate} />
        {/* 中间打叉 */}
        <g opacity={cross} transform={`translate(960, 620) scale(${0.6 + 0.4 * cross})`}>
          <circle r={70} fill="#fff" stroke={theme.red} strokeWidth={8} />
          <path d="M-35,-35 L35,35 M35,-35 L-35,35" stroke={theme.red} strokeWidth={12} strokeLinecap="round" />
        </g>
        {/* 两端箭头 */}
        <g opacity={arr}>
          <path d={`M${250 - wob},620 l60,-45 l0,28 l90,0 l0,34 l-90,0 l0,28 Z`} fill={theme.accent} />
          <path d={`M${1670 + wob},620 l-60,-45 l0,28 l-90,0 l0,34 l90,0 l0,28 Z`} fill={theme.accent} />
        </g>
        <Callout from={[520, 470]} to={[640, 330]} at={tPlate} text="生长板（骺板）" sub="一层软骨" color={C.gh} />
        <Callout from={[1400, 470]} to={[1280, 330]} at={tPlate + 6} text="生长板" color={C.gh} align="end" />
        <g opacity={fadeIn(frame, tXray, 12)}>
          <rect x={660} y={850} width={600} height={80} rx={40} fill={theme.ink} />
          <text x={960} y={903} fontSize={40} fontWeight={800} fill="#fff" textAnchor="middle">拍骨龄片，看的正是它</text>
        </g>
      </Canvas>
    </Stage>
  );
};

// 生长板放大视图里的一个软骨细胞,y 从上到下:静止 → 增殖(扁) → 肥大(大圆) → 骨化
function cellLook(y: number) {
  // 区带边界
  const z1 = 340, z2 = 560, z3 = 720;
  if (y < z1) return { rx: 18, ry: 14, fill: "#DCEBFA", bone: 0 };
  if (y < z2) return { rx: 34, ry: 13, fill: C.cartilage, bone: 0 };
  if (y < z3) {
    const k = (y - z2) / (z3 - z2);
    return { rx: 34 + 6 * k, ry: 13 + 25 * k, fill: "#A9CBEA", bone: 0 };
  }
  return { rx: 40, ry: 38, fill: C.bone, bone: Math.min(1, (y - z3) / 60) };
}

const ZONES = [
  { y0: 260, y1: 340, name: "静止区", note: "储备细胞" },
  { y0: 340, y1: 560, name: "增殖区", note: "分裂：一个变两个" },
  { y0: 560, y1: 720, name: "肥大区", note: "细胞长大" },
  { y0: 720, y1: 860, name: "成骨区", note: "被新骨替代" },
];

const PlateCloseup: React.FC<{ speed: number; highlight: number; hlOpacity: number; split?: number }> = ({
  speed,
  highlight,
  hlOpacity,
  split = 0,
}) => {
  const frame = useCurrentFrame();
  const cols = [680, 780, 880, 980, 1080, 1180];
  const spacing = 34;
  const shift = (frame * speed) % spacing;
  const cells: React.ReactNode[] = [];
  cols.forEach((cx, ci) => {
    for (let k = -1; k < 20; k++) {
      const base = 275 + k * spacing + shift + (ci % 2) * 9;
      // 越往下间距越大(细胞变大),用非线性映射
      const y = base < 560 ? base : 560 + (base - 560) * 1.9;
      if (y < 270 || y > 850) continue;
      const lk = cellLook(y);
      cells.push(
        <ellipse key={`${ci}-${k}`} cx={cx} cy={y} rx={lk.rx} ry={lk.ry} fill={lk.fill}
          stroke={lk.bone > 0.5 ? C.boneEdge : C.cartilageEdge} strokeWidth={2.5} />,
      );
    }
  });
  const z = ZONES[highlight];
  // 演示"一个变两个":在增殖区中间放一个正在分裂的细胞
  const gap = 16 * split;
  return (
    <g>
      <defs>
        <clipPath id="plate">
          <rect x={600} y={260} width={660} height={600} rx={24} />
        </clipPath>
      </defs>
      <rect x={600} y={260} width={660} height={600} rx={24} fill="#F2F7FC" stroke={C.cartilageEdge} strokeWidth={4} />
      <rect x={600} y={720} width={660} height={140} fill={C.bone} clipPath="url(#plate)" />
      <g clipPath="url(#plate)">{cells}</g>
      {split > 0 ? (
        <g>
          <circle cx={930} cy={450} r={80} fill="#fff" stroke={theme.accent} strokeWidth={5} />
          <ellipse cx={930} cy={450 - gap} rx={42} ry={16} fill={C.cartilage} stroke={C.cartilageEdge} strokeWidth={3} />
          <ellipse cx={930} cy={450 + gap} rx={42} ry={16} fill={C.cartilage} stroke={C.cartilageEdge} strokeWidth={3} />
        </g>
      ) : null}
      {z ? (
        <rect x={590} y={z.y0} width={680} height={z.y1 - z.y0} rx={14} fill="none" stroke={theme.accent} strokeWidth={6}
          opacity={hlOpacity} />
      ) : null}
    </g>
  );
};

// ④ 生长板里的四个区
export const Zones: React.FC<P> = ({ text, duration }) => {
  const frame = useCurrentFrame();
  const cue = useCue(text, duration);
  const tCols = cue("一列一列", 0.2);
  const tSplit = cue("分裂", 0.35);
  const tBig = cue("长大", 0.6);
  const tBone = cue("骨头替代", 0.85);
  const marks = [tCols, tSplit, tBig, tBone];
  let hl = 0;
  marks.forEach((m, i) => (frame >= m ? (hl = i) : null));
  const split = frame >= tSplit && frame < tBig ? interpolate((frame - tSplit) % 40, [0, 25, 40], [0, 1, 1]) : 0;
  return (
    <Stage>
      <Heading kicker="第四步" heading="放大看生长板" />
      <Canvas>
        <g opacity={pop(frame, 30, 0)}>
          <PlateCloseup speed={0} highlight={hl} hlOpacity={fadeIn(frame, tCols, 10)} split={split} />
        </g>
        {ZONES.map((z, i) => {
          const o = fadeIn(frame, marks[i], 12);
          const active = hl === i && frame >= marks[i];
          return (
            <g key={i} opacity={o} transform={`translate(${1310 + (1 - o) * 30}, ${(z.y0 + z.y1) / 2})`}>
              <text x={0} y={0} fontSize={46} fontWeight={800} fill={active ? theme.accent : theme.ink}>{z.name}</text>
              <text x={0} y={46} fontSize={32} fill={theme.sub}>{z.note}</text>
            </g>
          );
        })}
        <g opacity={fadeIn(frame, 0, 10)}>
          <text x={560} y={300} fontSize={30} fill={theme.sub} textAnchor="end">靠骨骺一侧 ↑</text>
          <text x={560} y={845} fontSize={30} fill={theme.sub} textAnchor="end">靠骨干一侧 ↓</text>
        </g>
      </Canvas>
    </Stage>
  );
};

// ⑤ 持续推进:上面生新软骨、下面变成骨,骨头被推长
export const Push: React.FC<P> = ({ text, duration }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const cue = useCue(text, duration);
  const tTop = cue("上面", 0.3);
  const tBottom = cue("下面", 0.55);
  const tLong = cue("推长", 0.8);
  const grow = interpolate(frame, [0, durationInFrames], [0, 110], { extrapolateRight: "clamp" });
  return (
    <Stage>
      <Heading kicker="第五步" heading="日复一日，骨头被推长" />
      <Canvas>
        <PlateCloseup speed={1.2} highlight={-1} hlOpacity={0} />
        <g opacity={fadeIn(frame, tTop, 12)} transform="translate(1310, 310)">
          <text fontSize={44} fontWeight={800} fill={C.gh}>↓ 不断生出新软骨</text>
        </g>
        <g opacity={fadeIn(frame, tBottom, 12)} transform="translate(1310, 800)">
          <text fontSize={44} fontWeight={800} fill={C.boneEdge}>↓ 不断变成骨头</text>
        </g>
        {/* 左边:一根竖着的骨头,顶端的生长板随时间往上走 */}
        <g transform="translate(300, -60)">
          <rect x={-40} y={900 - 340 - grow} width={80} height={340 + grow} rx={20} fill={C.bone} stroke={C.boneEdge} strokeWidth={4} />
          <ellipse cx={0} cy={900 - 360 - grow} rx={78} ry={60} fill={C.bone} stroke={C.boneEdge} strokeWidth={4} />
          <rect x={-62} y={900 - 340 - grow - 8} width={124} height={16} rx={6} fill={C.cartilage} stroke={C.cartilageEdge} strokeWidth={2} />
          <ellipse cx={0} cy={920} rx={80} ry={50} fill={C.bone} stroke={C.boneEdge} strokeWidth={4} />
          <line x1={140} y1={900 - 340} x2={140} y2={900 - 340 - grow} stroke={theme.accent} strokeWidth={8} opacity={fadeIn(frame, tLong, 10)} />
          <text x={165} y={900 - 340 - grow / 2 + 14} fontSize={40} fontWeight={800} fill={theme.accent} opacity={fadeIn(frame, tLong, 10)}>变长</text>
        </g>
      </Canvas>
    </Stage>
  );
};

// ⑥ 青春期后期:性激素让生长板变薄、闭合成骺线
export const Closure: React.FC<P> = ({ text, duration }) => {
  const frame = useCurrentFrame();
  const cue = useCue(text, duration);
  const tE = cue("雌激素", 0.25);
  const tThin = cue("越来越薄", 0.35);
  const tLine = cue("骺线", 0.7);
  const tFix = cue("定型", 0.9);
  const plate = interpolate(frame, [tThin, tLine], [30, 4], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const plateColor = frame > tLine ? C.boneEdge : C.cartilage;
  return (
    <Stage>
      <Heading kicker="第六步" heading="生长板闭合，身高定型" />
      <Canvas>
        <LongBone plate={plate} plateColor={plateColor} y={620} />
        <Flow pts={[[960, 300], [700, 420], [540, 560]]} start={tE} stop={tLine} every={9} travel={40} color={C.estrogen} r={12} label="E" />
        <Flow pts={[[960, 300], [1220, 420], [1380, 560]]} start={tE + 4} stop={tLine} every={9} travel={40} color={C.estrogen} r={12} label="E" />
        <g opacity={fadeIn(frame, tE, 12)}>
          <circle cx={900} cy={280} r={20} fill={C.estrogen} />
          <text x={935} y={294} fontSize={40} fontWeight={800} fill={theme.ink}>性激素（尤其雌激素）</text>
        </g>
        <Callout from={[520, 760]} to={[650, 800]} at={tLine} text="骺线" sub="生长板闭合后留下的痕迹" color={theme.red} />
        <g opacity={fadeIn(frame, tFix, 12)}>
          <rect x={1180} y={780} width={420} height={80} rx={40} fill={theme.ink} />
          <text x={1390} y={833} fontSize={40} fontWeight={800} fill="#fff" textAnchor="middle">身高基本定型</text>
        </g>
      </Canvas>
    </Stage>
  );
};

// ⑦ 总结链条
export const Summary: React.FC<P> = ({ text, duration }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const cue = useCue(text, duration);
  const nodes = [
    { t: "垂体", c: theme.accent, cue: "垂体" },
    { t: "生长激素", c: C.gh, cue: "分泌生长激素" },
    { t: "肝脏", c: C.liver, cue: "肝脏" },
    { t: "IGF-1", c: C.igf, cue: "产生" },
    { t: "生长板", c: C.cartilageEdge, cue: "生长板" },
    { t: "骨头变长", c: theme.red, cue: "骨头就变长" },
  ];
  const w = 230, gap = 64, x0 = (1920 - (nodes.length * w + (nodes.length - 1) * gap)) / 2;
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
              position: "absolute", left: x, top: 470, width: w, height: 150, borderRadius: 24,
              background: theme.card, border: `5px solid ${n.c}`, boxShadow: "0 14px 40px rgba(30,50,80,0.10)",
              display: "flex", alignItems: "center", justifyContent: "center",
              fontSize: 46, fontWeight: 900, color: theme.ink,
              opacity: p, transform: `translateY(${(1 - p) * 50}px)`,
            }}>{n.t}</div>
            {i < nodes.length - 1 ? (
              <div style={{
                position: "absolute", left: x + w + 6, top: 510, width: gap - 12, textAlign: "center",
                fontSize: 56, fontWeight: 900, color: theme.accent, opacity: fadeIn(frame, cue(nodes[i + 1].cue, 0.1 + (i + 1) * 0.14) - 6, 8),
              }}>→</div>
            ) : null}
          </React.Fragment>
        );
      })}
      <div style={{
        position: "absolute", left: 0, right: 0, top: 700, textAlign: "center", fontSize: 38, color: theme.sub,
        opacity: fadeIn(frame, cue("软骨细胞", 0.7), 12),
      }}>
        生长板里：软骨细胞 分裂 → 长大 → 变成骨
      </div>
    </Stage>
  );
};

export const growthScenes: Record<string, React.FC<P>> = {
  "gh-pituitary": Pituitary,
  "gh-liver": Liver,
  "gh-bone": Bone,
  "gh-zones": Zones,
  "gh-push": Push,
  "gh-closure": Closure,
  "gh-summary": Summary,
};
