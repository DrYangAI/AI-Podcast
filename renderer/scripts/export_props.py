"""把一个现有项目导出成 Remotion 分镜表(props JSON)。

只读数据库,不改任何数据。用法(在仓库根目录):
    python3 renderer/scripts/export_props.py <project_id> [scenes.json] > renderer/out/props.json

scenes.json 可选:按段落序号指定画面模板;没写的段落用原图片 + 运镜。
"""

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "backend" / "data"
DB = DATA / "db" / "ai_podcast.db"
MOTIONS = ["zoom-in", "pan-right", "zoom-out", "pan-left"]


def rel(path: str) -> str:
    """数据库里存的是 data/... 相对路径,渲染器以 backend/data 为根"""
    p = Path(path)
    return str(p.relative_to("data")) if p.parts and p.parts[0] == "data" else str(p)


def main() -> None:
    project_id = sys.argv[1]
    scenes = json.loads(Path(sys.argv[2]).read_text("utf-8")) if len(sys.argv) > 2 else {}

    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    project = con.execute("select * from projects where id=?", (project_id,)).fetchone()
    if not project:
        sys.exit(f"找不到项目 {project_id}")
    audio = con.execute(
        "select file_path from audio_assets where project_id=? and status='completed'", (project_id,)
    ).fetchone()
    rows = con.execute(
        """select s.segment_order, s.script_text, s.content, s.duration_hint, i.file_path as image
           from segments s
           left join image_assets i on i.segment_id = s.id and i.status = 'completed'
           where s.project_id = ? order by s.segment_order""",
        (project_id,),
    ).fetchall()

    segments = []
    for n, r in enumerate(rows):
        if not r["duration_hint"]:
            sys.exit(f"段落 {n + 1} 没有实际配音时长,先完成语音合成")
        scene = scenes.get(str(n))
        if not scene:
            if not r["image"]:
                sys.exit(f"段落 {n + 1} 既没有配图也没有指定模板")
            scene = {"type": "slide", "image": rel(r["image"]), "motion": MOTIONS[n % len(MOTIONS)]}
        segments.append(
            {"text": r["script_text"] or r["content"] or "", "duration": r["duration_hint"], "scene": scene}
        )

    w, h = (1080, 1920) if project["aspect_ratio"] == "9:16" else (1920, 1080)
    props = {
        "title": project["title"],
        "audio": rel(audio["file_path"]) if audio else "",
        "fps": 30,
        "width": w,
        "height": h,
        "subtitles": bool(project["subtitle_enabled"]),
        "segments": segments,
    }
    json.dump(props, sys.stdout, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
