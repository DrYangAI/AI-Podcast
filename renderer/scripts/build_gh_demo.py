"""机制动画样片:把逐段配音拼成一条(每段后留 0.35 秒停顿),生成分镜表。"""
import json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
D = ROOT / "backend/data/demo/gh"
segs = json.loads((ROOT / "renderer/samples/gh-script.json").read_text("utf-8"))
PAD = 0.35
parts, out = [], []
for i, s in enumerate(segs):
    src = D / f"seg_{i}.wav"
    padded = D / f"pad_{i}.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", f"apad=pad_dur={PAD}", "-ar", "48000", "-ac", "1", str(padded)], check=True)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(padded)],
                               capture_output=True, text=True, check=True).stdout)
    parts.append(padded)
    out.append({"text": s["text"], "duration": dur, "scene": {"type": "custom", "name": f"gh-{s['id']}"}})
lst = D / "list.txt"
lst.write_text("".join(f"file '{p}'\n" for p in parts))
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:a", "libmp3lame", "-b:a", "192k", str(D / "speech.mp3")], check=True)
json.dump({"title": "生长激素怎么让骨头长长", "audio": "demo/gh/speech.mp3", "fps": 30, "width": 1920, "height": 1080,
           "subtitles": True, "segments": out}, sys.stdout, ensure_ascii=False, indent=2)
