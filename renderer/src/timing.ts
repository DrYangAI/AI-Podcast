// 段内的"逐字时间轴"。
// 目前没有逐字的语音时间戳,先按字数在该段时长里平均分配:
// 标点算半个字的停顿,这样字幕高亮大致跟得上口播。
// 以后接入 ASR 逐词时间戳时,只需替换这里。

const PAUSE = /[，。！？、；：,.!?;:…—]/;

export function charTimes(text: string, duration: number): number[] {
  const weights: number[] = Array.from(text).map((c) => (PAUSE.test(c) ? 0.5 : /\s/.test(c) ? 0 : 1));
  const total = weights.reduce((a, b) => a + b, 0) || 1;
  const times: number[] = [];
  let acc = 0;
  for (const w of weights) {
    times.push((acc / total) * duration);
    acc += w;
  }
  return times;
}

// 口播念到 cue 这几个字的时刻(秒);找不到就返回 fallback
export function cueTime(text: string, duration: number, cue: string | undefined, fallback: number): number {
  if (!cue) return fallback;
  const idx = Array.from(text).join("").indexOf(cue);
  if (idx < 0) return fallback;
  // indexOf 按 UTF-16 计,中文都在 BMP 内,和 Array.from 下标一致
  return charTimes(text, duration)[idx] ?? fallback;
}

// 把一段口播切成适合一屏显示的字幕行(按标点断开,每行不超过 maxChars)
export function splitLines(text: string, maxChars: number): { start: number; end: number }[] {
  const chars = Array.from(text);
  const lines: { start: number; end: number }[] = [];
  let start = 0;
  let lastBreak = -1;
  for (let i = 0; i < chars.length; i++) {
    if (PAUSE.test(chars[i])) lastBreak = i;
    const len = i - start + 1;
    const hardStop = /[。！？!?]/.test(chars[i]);
    if (hardStop || len >= maxChars) {
      const cut = hardStop ? i : lastBreak > start ? lastBreak : i;
      lines.push({ start, end: cut + 1 });
      start = cut + 1;
      lastBreak = -1;
      i = cut;
    }
  }
  if (start < chars.length) lines.push({ start, end: chars.length });
  return lines.filter((l) => chars.slice(l.start, l.end).join("").replace(PAUSE, "").trim().length > 0);
}
