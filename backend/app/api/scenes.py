"""分镜(动画引擎)接口:查看/修改每段的画面模板、AI 规划、单段预览。"""

import hashlib
import json
import logging
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_db
from ..models import ImageAsset, Project, Segment
from ..services import remotion_service
from ..services.scene_art_service import ensure_project_art, make_art
from ..services.scene_planner_service import illustrate_segment, plan_scenes

logger = logging.getLogger(__name__)
router = APIRouter()


def _url(path: str | None) -> str | None:
    rel = remotion_service.to_public(path) if path else ""
    return f"/data/{rel}" if rel and not rel.startswith("/") else None


@router.get("/scene-types")
async def scene_types():
    return [{"type": k, "label": v} for k, v in remotion_service.SCENE_TYPES.items()]


@router.get("/projects/{project_id}/scenes")
async def list_scenes(project_id: str, db: AsyncSession = Depends(get_db)):
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(404, "项目不存在")
    segs = (await db.execute(
        select(Segment).where(Segment.project_id == project_id).order_by(Segment.segment_order)
    )).scalars().all()
    images = {
        i.segment_id: i for i in (await db.execute(
            select(ImageAsset).where(ImageAsset.project_id == project_id, ImageAsset.status == "completed")
        )).scalars().all()
    }
    return {
        "engine": project.video_template,
        "segments": [{
            "id": s.id,
            "order": s.segment_order,
            "text": s.script_text or s.content or "",
            "duration": s.duration_hint,
            "image_url": _url(images[s.id].file_path) if s.id in images else None,
            "scene": remotion_service.parse_scene(s.scene_json),
        } for s in segs],
    }


class ScenePayload(BaseModel):
    scene: dict | None = None


@router.put("/projects/{project_id}/segments/{segment_id}/scene")
async def save_scene(project_id: str, segment_id: str, payload: ScenePayload, db: AsyncSession = Depends(get_db)):
    seg = await db.get(Segment, segment_id)
    if not seg or seg.project_id != project_id:
        raise HTTPException(404, "段落不存在")
    if payload.scene is not None and payload.scene.get("type") not in remotion_service.SCENE_TYPES:
        raise HTTPException(400, "未知的画面模板")
    seg.scene_json = json.dumps(payload.scene, ensure_ascii=False) if payload.scene else None
    await db.commit()
    return {"ok": True, "scene": remotion_service.parse_scene(seg.scene_json)}


class PlanPayload(BaseModel):
    overwrite: bool = False


@router.post("/projects/{project_id}/scenes/plan")
async def plan(project_id: str, payload: PlanPayload):
    try:
        result = await plan_scenes(project_id, overwrite=payload.overwrite)
    except ValueError as e:
        raise HTTPException(400, str(e))
    # 机制图解段落接着生成插画底图;失败不影响其他分镜
    try:
        result["art"] = await ensure_project_art(project_id)
    except Exception as e:  # noqa: BLE001
        result["art_error"] = str(e)
    return result


@router.post("/projects/{project_id}/segments/{segment_id}/scene/illustrate")
async def illustrate(project_id: str, segment_id: str):
    """让 AI 把这一段改成插画图解并直接画出来"""
    try:
        scene = await illustrate_segment(project_id, segment_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"插画生成失败:{e}")
    return {"scene": scene}


class ArtPayload(BaseModel):
    regenerate_image: bool = True


@router.post("/projects/{project_id}/segments/{segment_id}/scene/art")
async def make_scene_art(project_id: str, segment_id: str, payload: ArtPayload):
    """机制图解:重新生成插画(或只重新定位标注)"""
    try:
        scene = await make_art(project_id, segment_id, regenerate_image=payload.regenerate_image)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"插画生成失败:{e}")
    return {"scene": scene}


@router.post("/projects/{project_id}/segments/{segment_id}/scene/preview")
async def preview(project_id: str, segment_id: str, db: AsyncSession = Depends(get_db)):
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(404, "项目不存在")
    try:
        # 和成片保持一致:开启竖屏合成时,横屏画面里不放字幕
        subs = bool(project.subtitle_enabled) and not bool(project.portrait_composite_enabled)
        props = await remotion_service.project_props(db, project, subtitles=subs)
    except ValueError as e:
        raise HTTPException(400, str(e))
    segs = (await db.execute(
        select(Segment.id).where(Segment.project_id == project_id).order_by(Segment.segment_order)
    )).scalars().all()
    if segment_id not in segs:
        raise HTTPException(404, "段落不存在")
    # 片头存在时,分镜表里第一段是片头标题卡,段落下标要后移一位
    offset = len(props["segments"]) - len(segs)
    has_intro = offset > 0 and bool((project.intro_text or "").strip()) and props["segments"][0]["scene"].get("type") == "title" \
        and remotion_service.data_root().joinpath("audio", project_id, "segments", "seg_intro", "speech.mp3").exists()
    index = segs.index(segment_id) + (1 if has_intro else 0)

    key = hashlib.md5(json.dumps(props["segments"][index], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:10]
    out = remotion_service.data_root() / "temp" / "scene_previews" / project_id / f"{segment_id}_{key}.png"
    if not out.exists():
        t0 = time.time()
        try:
            await remotion_service.render_still(props, index, out)
        except remotion_service.RendererNotReady as e:
            raise HTTPException(503, str(e))
        except RuntimeError as e:
            logger.error("分镜预览失败: %s", e)
            raise HTTPException(500, str(e)[-600:])
        logger.info("分镜预览 %s 用时 %.1fs", segment_id, time.time() - t0)
    return {"url": f"/data/{out.relative_to(remotion_service.data_root())}"}
