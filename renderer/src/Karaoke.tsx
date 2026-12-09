import React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { charTimes, splitLines } from "./timing";
import { theme } from "./theme";

// 逐字高亮字幕:当前这一行显示在底部,已念到的字变成橙色
export const Karaoke: React.FC<{ text: string; duration: number }> = ({ text, duration }) => {
  const frame = useCurrentFrame();
  const { fps, width } = useVideoConfig();
  const t = frame / fps;
  const chars = Array.from(text);
  const times = charTimes(text, duration);
  const fontSize = Math.round(width / 34);
  const maxChars = Math.floor((width * 0.86) / fontSize);
  const lines = splitLines(text, maxChars);

  // 当前行:最后一个"起始字时间 <= t"的行
  let current = lines[0];
  for (const l of lines) if (times[l.start] <= t) current = l;
  if (!current) return null;

  return (
    <div
      style={{
        position: "absolute",
        left: 0,
        right: 0,
        bottom: Math.round(width * 0.03),
        display: "flex",
        justifyContent: "center",
      }}
    >
      <div
        style={{
          fontFamily: theme.font,
          fontSize,
          fontWeight: 600,
          lineHeight: 1.3,
          padding: `${fontSize * 0.25}px ${fontSize * 0.6}px`,
          borderRadius: fontSize * 0.3,
          background: "rgba(20, 30, 48, 0.78)",
          letterSpacing: 1,
        }}
      >
        {chars.slice(current.start, current.end).map((c, i) => {
          const idx = current.start + i;
          const spoken = times[idx] <= t;
          return (
            <span key={idx} style={{ color: spoken ? theme.accent : "#FFFFFF" }}>
              {c}
            </span>
          );
        })}
      </div>
    </div>
  );
};
