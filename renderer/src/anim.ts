import { Easing, interpolate, spring } from "remotion";

// 从 startFrame 开始的弹性入场(0→1)
export function pop(frame: number, fps: number, startFrame = 0, damping = 14): number {
  return spring({ frame: frame - startFrame, fps, config: { damping, mass: 0.7 } });
}

// 线性淡入(0→1),durationFrames 帧完成
export function fadeIn(frame: number, startFrame: number, durationFrames = 12): number {
  return interpolate(frame, [startFrame, startFrame + durationFrames], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.out(Easing.cubic),
  });
}

// 数字从 0 滚动到 target
export function countUp(frame: number, startFrame: number, durationFrames: number, target: number): number {
  return interpolate(frame, [startFrame, startFrame + durationFrames], [0, target], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.out(Easing.cubic),
  });
}

export function fmt(n: number, decimals = 0): string {
  return n.toLocaleString("zh-CN", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
}
