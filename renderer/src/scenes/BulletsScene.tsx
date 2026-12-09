import React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { pop } from "../anim";
import { theme } from "../theme";
import { cueTime } from "../timing";
import type { BulletsScene as T } from "../types";
import { Heading, Stage } from "./common";

// 要点逐条出现:每条在口播念到它的 cue 时滑入,当前这条高亮
export const BulletsScene: React.FC<{ scene: T; text: string; duration: number }> = ({ scene, text, duration }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const n = scene.items.length;
  const starts = scene.items.map((it, i) =>
    Math.round(cueTime(text, duration, it.cue, (duration * (i + 0.3)) / (n + 0.5)) * fps),
  );
  const rowH = Math.min(150, 560 / n);
  return (
    <Stage>
      <Heading kicker={scene.kicker} heading={scene.heading} />
      {scene.items.map((it, i) => {
        const p = pop(frame, fps, starts[i]);
        const active = frame >= starts[i] && (i === n - 1 || frame < starts[i + 1]);
        return (
          <div
            key={i}
            style={{
              position: "absolute",
              left: 150,
              right: 150,
              top: 290 + i * rowH,
              height: rowH - 24,
              display: "flex",
              alignItems: "center",
              gap: 34,
              padding: "0 40px",
              borderRadius: 22,
              background: active ? "#FFF4E0" : theme.card,
              border: `3px solid ${active ? theme.accent : "#E3E8EF"}`,
              opacity: p,
              transform: `translateX(${(1 - p) * -120}px)`,
            }}
          >
            <div
              style={{
                width: 70,
                height: 70,
                borderRadius: 35,
                background: active ? theme.accent : theme.ink,
                color: "#fff",
                fontSize: 40,
                fontWeight: 900,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                flexShrink: 0,
              }}
            >
              {i + 1}
            </div>
            <div style={{ fontSize: 46, fontWeight: 700, color: theme.ink }}>{it.text}</div>
          </div>
        );
      })}
    </Stage>
  );
};
