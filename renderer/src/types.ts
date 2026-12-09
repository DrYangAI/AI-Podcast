// 分镜表(props)的数据结构。后端导出脚本生成这份 JSON,渲染器只负责照着画。
// 每一段 = 一段配音 + 一个画面(scene),一一对应,和现有流水线的"段落"相同。

export type SlideScene = {
  type: "slide";
  image: string; // 相对 backend/data 的路径
  motion?: "zoom-in" | "zoom-out" | "pan-left" | "pan-right";
};

export type TitleScene = {
  type: "title";
  kicker?: string;
  title: string;
  subtitle?: string;
};

export type CompareSide = {
  label: string;
  value: number;
  decimals?: number;
  unit: string;
  color?: string;
};

export type CompareScene = {
  type: "compare";
  kicker?: string;
  heading: string;
  left: CompareSide;
  right: CompareSide;
  footnote?: string;
  cue?: string; // 右侧出现的时机:口播念到这几个字时
};

export type BarItem = { label: string; value: number; cue?: string };

export type BarsScene = {
  type: "bars";
  kicker?: string;
  heading: string;
  unit: string;
  decimals?: number;
  items: BarItem[];
  highlight?: number; // 高亮第几根(从 0 开始)
  footnote?: string;
};

export type BulletItem = { text: string; cue?: string };

export type BulletsScene = {
  type: "bullets";
  kicker?: string;
  heading: string;
  items: BulletItem[];
};

export type StatScene = {
  type: "stat";
  kicker?: string;
  heading: string;
  value: number;
  decimals?: number;
  suffix: string;
  caption: string;
  color?: string;
  // 可选的第二个数字(例如"次数 4% vs 辐射 80%")
  versus?: { value: number; suffix: string; caption: string; color?: string; cue?: string };
};

// 机制图解:AI 插画底图 + 按口播节奏出现的标注。坐标是 0~1 的相对位置
export type DiagramMark = {
  kind: "point" | "arrow" | "flow" | "zoom";
  text?: string;
  cue?: string;
  at?: [number, number]; // point/zoom 的位置;arrow/flow 的终点
  from?: [number, number]; // arrow/flow 的起点
  color?: string;
  scale?: number; // zoom 推近倍数
};

export type DiagramScene = {
  type: "diagram";
  kicker?: string;
  heading: string;
  art?: string; // 相对 backend/data 的底图路径
  marks: DiagramMark[];
};

// 定制机制动画:name 对应 src/custom/ 里注册的组件
export type CustomScene = { type: "custom"; name: string };

export type Scene =
  | CustomScene
  | SlideScene
  | TitleScene
  | CompareScene
  | BarsScene
  | BulletsScene
  | StatScene
  | DiagramScene;

export type Segment = {
  text: string; // 口播原文(字幕用)
  duration: number; // 秒,来自该段实际配音时长
  scene: Scene;
};

export type EpisodeProps = {
  title: string;
  audio: string; // 相对 backend/data 的整段配音
  fps: number;
  width: number;
  height: number;
  subtitles: boolean;
  segments: Segment[];
};
