"""动画引擎(Remotion)渲染服务。

把项目的段落、配图、配音和每段的分镜(Segment.scene_json)整理成分镜表(props),
交给仓库根目录下的 renderer/ 渲染成视频或单帧预览。

渲染器是一个 Node 项目,首次使用前需要在 renderer/ 下执行一次 `npm install`。
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import tempfile
from pathlib import Path
from typing import Any, Callable

from ..config import get_settings

logger = logging.getLogger(__name__)

RENDERER_DIR = Path(__file__).resolve().parents[3] / "renderer"
REMOTION_BIN = RENDERER_DIR / "node_modules" / ".bin" / "remotion"
FPS = 30
MOTIONS = ["zoom-in", "pan-right", "zoom-out", "pan-left"]

# 分镜模板及其必填字段;前端和 AI 规划都以这里为准
SCENE_TYPES: dict[str, str] = {
    "slide": "配图 + 运镜",
    "title": "标题卡",
    "compare": "左右大数字对比",
    "bars": "柱状图",
    "stat": "关键数字(圆环)",
    "bullets": "要点逐条出现",
    "diagram": "机制图解(插画 + 动态标注)",
}


class RendererNotReady(RuntimeError):
    pass


def data_root() -> Path:
    return Path(get_settings().storage.base_dir).resolve()


def to_public(path: str | Path | None) -> str:
    """把数据库里的文件路径转换成相对 data/ 的路径(渲染器以 data/ 为静态根目录)"""
    if not path:
        return ""
    p = Path(path)
    if not p.is_absolute():
        p = (Path.cwd() / p).resolve()
    try:
        return str(p.relative_to(data_root()))
    except ValueError:
        return str(p)


def parse_scene(raw: str | None) -> dict | None:
    if not raw:
        return None
    try:
        scene = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("分镜 JSON 解析失败,改用默认画面")
        return None
    if not isinstance(scene, dict) or scene.get("type") not in SCENE_TYPES:
        return None
    return scene


def default_scene(index: int, image_path: str | None, fallback_title: str) -> dict:
    if image_path:
        return {"type": "slide", "image": to_public(image_path), "motion": MOTIONS[index % len(MOTIONS)]}
    return {"type": "title", "title": fallback_title[:24] or " "}


def _first_sentence(text: str) -> str:
    return re.split(r"[。！？!?]", text.strip(), maxsplit=1)[0]


def build_props(
    *,
    title: str,
    audio_path: str,
    segments: list[dict],
    subtitles: bool,
    aspect_ratio: str = "16:9",
) -> dict:
    """segments: [{text, duration, scene(可为空), image}]"""
    w, h = (1080, 1920) if aspect_ratio == "9:16" else (1920, 1080)
    out = []
    for i, s in enumerate(segments):
        scene = s.get("scene")
        if scene and scene.get("type") == "slide" and not scene.get("image"):
            scene = {**scene, "image": to_public(s.get("image"))} if s.get("image") else None
        if not scene:
            scene = default_scene(i, s.get("image"), _first_sentence(s.get("text", "")))
        out.append({"text": s.get("text", ""), "duration": max(0.1, float(s["duration"])), "scene": scene})
    return {
        "title": title,
        "audio": to_public(audio_path),
        "fps": FPS,
        "width": w,
        "height": h,
        "subtitles": subtitles,
        "segments": out,
    }


def segment_start_frame(props: dict, index: int) -> tuple[int, int]:
    """第 index 段的起始帧和帧数(与渲染器里的取整方式一致)"""
    acc = 0.0
    for i, s in enumerate(props["segments"]):
        start = round(acc * FPS)
        acc += s["duration"]
        if i == index:
            return start, max(1, round(acc * FPS) - start)
    raise IndexError(index)


def _check_ready() -> None:
    if not REMOTION_BIN.exists():
        raise RendererNotReady(
            f"动画引擎还没安装。请在终端执行: cd {RENDERER_DIR} && npm install"
        )


async def _run(args: list[str], on_line: Callable[[str], None] | None = None) -> None:
    _check_ready()
    proc = await asyncio.create_subprocess_exec(
        str(REMOTION_BIN), *args,
        cwd=str(RENDERER_DIR),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    tail: list[str] = []
    assert proc.stdout
    async for raw in proc.stdout:
        line = raw.decode("utf-8", "replace").rstrip()
        if not line:
            continue
        tail = (tail + [line])[-30:]
        if on_line:
            on_line(line)
    code = await proc.wait()
    if code != 0:
        raise RuntimeError("动画引擎渲染失败:\n" + "\n".join(tail[-12:]))


def _write_props(props: dict) -> Path:
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    json.dump(props, f, ensure_ascii=False)
    f.close()
    return Path(f.name)


async def render_video(props: dict, output_path: Path, crf: int | None = None,
                       progress: Callable[[float], Any] | None = None) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    props_file = _write_props(props)
    total = sum(round(s["duration"] * FPS) for s in props["segments"]) or 1
    pat = re.compile(r"(Rendered|Encoded) (\d+)/(\d+)")

    def on_line(line: str) -> None:
        m = pat.search(line)
        if m and progress:
            done = int(m.group(2)) / max(1, int(m.group(3)))
            progress(done * (0.5 if m.group(1) == "Rendered" else 1.0))

    args = ["render", "Episode", str(output_path.resolve()), f"--props={props_file}",
            f"--public-dir={data_root()}"]
    if crf:
        args.append(f"--crf={crf}")
    logger.info("动画引擎开始渲染: %d 段, 约 %d 帧 -> %s", len(props["segments"]), total, output_path)
    try:
        await _run(args, on_line)
    finally:
        props_file.unlink(missing_ok=True)
    return output_path


async def render_still(props: dict, index: int, output_path: Path, at: float = 0.6) -> Path:
    """渲染第 index 段的一帧(默认在该段 60% 处,此时动画基本都已出场)"""
    start, frames = segment_start_frame(props, index)
    frame = start + min(frames - 1, int(frames * at))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    props_file = _write_props(props)
    try:
        await _run(["still", "Episode", str(output_path.resolve()), f"--props={props_file}",
                    f"--public-dir={data_root()}", f"--frame={frame}", "--scale=0.5"])
    finally:
        props_file.unlink(missing_ok=True)
    return output_path


async def project_props(db, project, subtitles: bool | None = None, aspect_ratio: str | None = None) -> dict:
    """从数据库读一个项目,生成完整分镜表。片头/片尾口播会各自成为一段标题卡。"""
    from sqlalchemy import select

    from ..models import AudioAsset, ImageAsset, Segment
    from ..providers.tts.base import TTSProvider
    from .audio_service import clean_script_for_tts

    segs = list((await db.execute(
        select(Segment).where(Segment.project_id == project.id).order_by(Segment.segment_order)
    )).scalars().all())
    if not segs:
        raise ValueError("项目还没有段落")
    images = {
        img.segment_id: img for img in (await db.execute(
            select(ImageAsset).where(ImageAsset.project_id == project.id, ImageAsset.status == "completed")
        )).scalars().all()
    }
    audio = (await db.execute(select(AudioAsset).where(AudioAsset.project_id == project.id))).scalar_one_or_none()
    if not audio or audio.status != "completed":
        raise ValueError("还没有完成语音合成")

    items = [{
        "text": s.script_text or s.content or "",
        "duration": s.duration_hint or 0,
        "scene": parse_scene(s.scene_json),
        "image": images[s.id].file_path if s.id in images else None,
    } for s in segs]

    # 片头 / 片尾
    seg_base = data_root() / "audio" / project.id / "segments"
    for key, text in (("intro", project.intro_text), ("outro", project.outro_text)):
        text = (text or "").strip()
        f = seg_base / f"seg_{key}" / "speech.mp3"
        if text and f.exists():
            item = {"text": clean_script_for_tts(text), "duration": await TTSProvider._probe_duration(f),
                    "scene": {"type": "title", "kicker": "" if key == "intro" else "感谢观看",
                              "title": project.title[:24]}, "image": None}
            items.insert(0, item) if key == "intro" else items.append(item)

    # 没有逐段实际时长时,按字数比例分配整段音频
    if not all(i["duration"] and i["duration"] > 0 for i in items):
        total_chars = sum(max(1, len(i["text"])) for i in items)
        for i in items:
            i["duration"] = (audio.duration or 0) * max(1, len(i["text"])) / total_chars

    return build_props(
        title=project.title,
        audio_path=audio.file_path,
        segments=items,
        subtitles=project.subtitle_enabled if subtitles is None else subtitles,
        aspect_ratio=aspect_ratio or "16:9",
    )
