"""机制图解的底图:按分镜里的 art_prompt 生成医学插画,再用视觉模型找出每个标注在图上的位置。

流程(每个 diagram 段落):
1. 用项目默认的图片模型生成一张无文字的 16:9 插画,存到 data/scene_art/{project_id}/
2. 把插画和 marks 里的 target / from_target 交给视觉模型,拿回相对坐标(0~1)
3. 坐标写回 scene_json;找不到位置的标注直接丢掉,不瞎标
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import os
import re
import time
from pathlib import Path

import openai
from sqlalchemy import select

from ..config import get_settings
from ..database import async_session_factory
from ..models import ProviderConfig, Segment
from ..providers.base import ProviderType
from ..providers.registry import ProviderRegistry
from .remotion_service import to_public
from .usage_service import record_text_usage, record_usage

logger = logging.getLogger(__name__)

# 视觉定位用豆包(火山方舟)的多模态模型,关掉深度思考后单张约 3 秒
VISION_MODEL = os.environ.get("SCENE_VISION_MODEL", "doubao-seed-2-1-lite-260915")
ARK_BASE = "https://ark.cn-beijing.volces.com/api/v3"

STYLE = (
    "高质量医学科普插画,写实与扁平结合的教科书插图风格,结构清晰、解剖准确,柔和明亮的配色,"
    "干净的浅灰白色背景(#F7F8FA),主体完整、集中在画面中央偏右的区域,画面上下边缘和左上角留出干净空白,"
    "画面中不要出现任何文字、字母、数字、标签、箭头或指示线。"
)
NEGATIVE = "文字, 字母, 数字, 标签, 水印, 箭头, 指示线, 边框, 模糊, 畸形"


def _targets(scene: dict) -> list[str]:
    names: list[str] = []
    for m in scene.get("marks") or []:
        for k in ("target", "from_target"):
            v = (m.get(k) or "").strip()
            if v and v not in names:
                names.append(v)
    return names


async def _ark_key(db) -> str | None:
    """火山方舟的 key:优先豆包文本模型的配置,其次 Seedream 图片模型的配置(同一个方舟账号)"""
    for ptype, key in (("text", "doubao"), ("image", "doubao_seedream")):
        cfg = (await db.execute(
            select(ProviderConfig).where(
                ProviderConfig.provider_type == ptype, ProviderConfig.provider_key == key,
                ProviderConfig.is_active == True,  # noqa: E712
            )
        )).scalars().first()
        if cfg and cfg.api_key:
            return cfg.api_key
    return os.environ.get("ARK_API_KEY")


def _image_data_url(path: Path) -> str:
    from PIL import Image

    img = Image.open(path).convert("RGB")
    img.thumbnail((1280, 1280))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


async def locate(image: Path, names: list[str], api_key: str, project_id: str | None = None) -> dict[str, tuple[float, float]]:
    """返回 {结构名: (x, y)},x、y 为 0~1 的相对坐标"""
    if not names:
        return {}
    listing = "\n".join(f"{i + 1}. {n}" for i, n in enumerate(names))
    prompt = (
        "这是一张医学/科学插画。请找出下列结构在图中的位置,指向该结构最有代表性的中心点。\n"
        "坐标用 0~1000 的相对值(左上角为 0,0,右下角为 1000,1000)。图里确实找不到的结构不要返回。\n"
        f"结构:\n{listing}\n\n"
        '只输出 JSON:{"points":[{"name":"结构名(照抄上面的写法)","x":数字,"y":数字}]}'
    )
    client = openai.AsyncOpenAI(api_key=api_key, base_url=ARK_BASE)
    resp = await client.chat.completions.create(
        model=VISION_MODEL,
        messages=[{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": _image_data_url(image)}},
        ]}],
        extra_body={"thinking": {"type": "disabled"}},
        temperature=0.1,
        max_tokens=800,
    )
    if resp.usage:
        await record_text_usage(
            project_id=project_id, provider_key="doubao", model_id=VISION_MODEL, label="插画标注定位",
            token_usage={"input_tokens": resp.usage.prompt_tokens, "output_tokens": resp.usage.completion_tokens},
        )
    text = resp.choices[0].message.content or ""
    out: dict[str, tuple[float, float]] = {}
    # 模型偶尔吐出不规范的 JSON,所以逐条用正则取 name / x / y
    for name, xs, ys in re.findall(
        r'"name"\s*:\s*"([^"]+)"[^0-9\-]*?(-?\d+(?:\.\d+)?)[^0-9\-]+?(-?\d+(?:\.\d+)?)', text
    ):
        x, y = float(xs) / 1000, float(ys) / 1000
        if not (0 <= x <= 1 and 0 <= y <= 1):
            continue
        name = name.strip()
        # 模型偶尔会改写名字,按包含关系对回原名
        key = name if name in names else next((n for n in names if n in name or name in n), None)
        if key and key not in out:
            out[key] = (round(x, 4), round(y, 4))
    return out


def apply_positions(scene: dict, pos: dict[str, tuple[float, float]]) -> dict:
    marks = []
    for m in scene.get("marks") or []:
        m = dict(m)
        t = (m.get("target") or "").strip()
        if t:
            if t not in pos:
                continue
            m["at"] = list(pos[t])
        f = (m.get("from_target") or "").strip()
        if m.get("kind") in ("arrow", "flow"):
            if f in pos:
                m["from"] = list(pos[f])
            elif not m.get("from"):
                continue
        marks.append(m)
    return {**scene, "marks": marks}


async def _image_provider(db):
    from .script_service import ScriptService

    cfg = await ScriptService()._get_provider(db, "image")
    if not cfg:
        raise ValueError("没有可用的图片模型")
    provider = ProviderRegistry.instantiate(
        provider_type=ProviderType.IMAGE, key=cfg.provider_key, api_key=cfg.api_key or "",
        api_base_url=cfg.api_base_url or "", model_id=cfg.model_id or "",
        config=json.loads(cfg.config_json) if cfg.config_json else None,
    )
    return cfg, provider


async def make_art(project_id: str, segment_id: str, *, regenerate_image: bool = True) -> dict:
    """为一个 diagram 段落生成底图并定位标注,返回更新后的分镜"""
    async with async_session_factory() as db:
        seg = await db.get(Segment, segment_id)
        if not seg or seg.project_id != project_id or not seg.scene_json:
            raise ValueError("这一段没有分镜")
        scene = json.loads(seg.scene_json)
        if scene.get("type") != "diagram":
            raise ValueError("这一段不是机制图解")
        ark_key = await _ark_key(db)

        art_path: Path | None = None
        if scene.get("art") and not regenerate_image:
            art_path = Path(get_settings().storage.base_dir) / scene["art"]
            if not art_path.exists():
                art_path = None
        if art_path is None:
            cfg, provider = await _image_provider(db)
            out_dir = Path(get_settings().storage.base_dir) / "scene_art" / project_id
            out_dir.mkdir(parents=True, exist_ok=True)
            from ..providers.image.base import ImageGenerationRequest

            names = _targets(scene)
            must = f"画面中需要清楚画出:{'、'.join(names)}。" if names else ""
            resp = await provider.generate(
                ImageGenerationRequest(
                    prompt=f"{scene.get('art_prompt', '')}。{must}{STYLE}",
                    negative_prompt=NEGATIVE, width=2560, height=1440,
                ),
                output_dir=out_dir,
            )
            if not resp.file_paths:
                raise RuntimeError("插画生成失败")
            await record_usage(project_id=project_id, provider_type="image", provider_key=cfg.provider_key,
                               model_id=cfg.model_id or "", unit="image", quantity=1, label="机制图解插画")
            src = Path(resp.file_paths[0])
            art_path = out_dir / f"{segment_id}_{int(time.time())}{src.suffix or '.png'}"
            src.rename(art_path)
            scene["art"] = to_public(art_path)

        if ark_key:
            try:
                pos = await locate(art_path, _targets(scene), ark_key, project_id)
                scene = apply_positions(scene, pos)
            except Exception as e:  # noqa: BLE001 - 定位失败就只保留底图和标题
                logger.warning("插画标注定位失败: %s", e)
                scene["marks"] = [m for m in scene.get("marks") or [] if m.get("at")]
        else:
            logger.warning("没有火山方舟 key,跳过标注定位")
            scene["marks"] = [m for m in scene.get("marks") or [] if m.get("at")]

        seg.scene_json = json.dumps(scene, ensure_ascii=False)
        await db.commit()
        return scene


async def ensure_project_art(project_id: str, concurrency: int = 3) -> dict:
    """给项目里所有还没有底图的 diagram 段落补底图"""
    async with async_session_factory() as db:
        segs = list((await db.execute(
            select(Segment).where(Segment.project_id == project_id).order_by(Segment.segment_order)
        )).scalars().all())
    todo = []
    for s in segs:
        try:
            sc = json.loads(s.scene_json) if s.scene_json else None
        except json.JSONDecodeError:
            continue
        if sc and sc.get("type") == "diagram" and not sc.get("art"):
            todo.append(s.id)

    sem = asyncio.Semaphore(concurrency)
    errors: list[str] = []

    async def one(sid: str):
        async with sem:
            try:
                await make_art(project_id, sid)
            except Exception as e:  # noqa: BLE001
                logger.error("机制图解底图失败 %s: %s", sid, e, exc_info=True)
                errors.append(str(e))

    await asyncio.gather(*(one(s) for s in todo))
    if todo and len(errors) == len(todo):
        raise RuntimeError(f"机制图解插画全部生成失败:{errors[0]}")
    return {"diagrams": len(todo), "failed": len(errors)}
