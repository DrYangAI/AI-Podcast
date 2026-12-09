"""Project CRUD API routes."""

import json
import logging
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, UploadFile, File, Form
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..config import get_settings
from ..database import get_db, async_session_factory
from ..models import Project, PipelineStep, Article, Segment, ImageAsset, Script, AudioAsset, VideoOutput, PublishAsset
from ..schemas.project import (
    ProjectCreate, ProjectUpdate, ProjectResponse, ProjectDetailResponse,
    PipelineStepResponse, ArticleResponse, ArticleUpdate,
    SegmentResponse, SegmentUpdate, SegmentCreate, ImageAssetResponse, ImageRegenerateRequest,
    ScriptResponse, ScriptUpdate, AudioAssetResponse, VideoOutputResponse,
    PaginatedResponse, AudioChunkResponse, AudioChunksListResponse,
    AudioChunkTextUpdate, AudioChunkUpdateResponse,
)
from ..schemas.publish import (
    PublishAssetResponse, PublishAssetUpdate,
    CoverRegenerateRequest, CoverPromptResponse, CoverPromptUpdate,
)
from ..schemas.prompt_template import (
    ProjectPromptOverride,
    ResolvedPromptConfig as ResolvedPromptConfigSchema,
)

from ..services.pipeline_steps import sync_pipeline_steps
logger = logging.getLogger(__name__)

router = APIRouter()

PORTRAIT_SETTING_FIELDS = tuple(
    field_name
    for field_name in ProjectCreate.model_fields
    if field_name.startswith("portrait_")
)


def _escape_like(term: str) -> str:
    """转义 LIKE 的通配符,让用户输入的 % _ \\ 按字面匹配。"""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _resolve_portrait_settings(
    data: ProjectCreate, defaults: dict[str, object]
) -> dict[str, object]:
    return {
        field_name: defaults.get(field_name, getattr(data, field_name))
        for field_name in PORTRAIT_SETTING_FIELDS
    }


@router.get("", response_model=PaginatedResponse)
async def list_projects(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = None,
    search: str | None = Query(None, max_length=200),
    db: AsyncSession = Depends(get_db),
):
    """List all projects with pagination, optionally filtered by a title/topic keyword."""
    query = select(Project).order_by(Project.created_at.desc())
    if status:
        query = query.where(Project.status == status)
    if search and search.strip():
        # 标题和话题都搜,中文没有大小写之分,英文用 ilike 顺带不区分大小写
        pattern = f"%{_escape_like(search.strip())}%"
        query = query.where(or_(
            Project.title.ilike(pattern, escape="\\"),
            Project.topic.ilike(pattern, escape="\\"),
        ))

    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    # Paginate
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    projects = result.scalars().all()

    return PaginatedResponse(
        items=[ProjectResponse.model_validate(p) for p in projects],
        total=total,
        page=page,
        page_size=page_size,
    )


async def _create_project_and_steps(data: ProjectCreate, db: AsyncSession) -> Project:
    """Create a Project row and seed its pipeline steps. Caller commits/flushes."""
    # Load global portrait defaults for new projects
    from ..models.global_setting import GlobalSetting
    gresult = await db.execute(
        select(GlobalSetting).where(GlobalSetting.category == "portrait")
    )
    gsetting = gresult.scalar_one_or_none()
    portrait_defaults = json.loads(gsetting.settings_json) if gsetting else {}
    portrait_settings = _resolve_portrait_settings(data, portrait_defaults)

    project = Project(
        title=data.title,
        topic=data.topic,
        source_type=data.source_type,
        source_url=data.source_url,
        aspect_ratio=data.aspect_ratio,
        video_template=data.video_template,
        image_prompt_language=data.image_prompt_language,
        **portrait_settings,
        intro_text=data.intro_text,
        outro_text=data.outro_text,
        reference_content=data.reference_content,
        use_reference_content=data.use_reference_content if data.reference_content else False,
        user_notes=data.user_notes,
    )
    db.add(project)
    await db.flush()

    # Initialize pipeline steps
    portrait_enabled = project.portrait_composite_enabled
    for i, step_name in enumerate(PipelineStep.STEP_NAMES):
        if step_name == "topic_input":
            initial_status = "completed"
        elif step_name == "portrait_composite" and not portrait_enabled:
            initial_status = "skipped"
        else:
            initial_status = "pending"

        step = PipelineStep(
            project_id=project.id,
            step_name=step_name,
            step_order=i,
            status=initial_status,
        )
        db.add(step)

    await db.flush()
    return project


@router.post("", response_model=ProjectResponse, status_code=201)
async def create_project(data: ProjectCreate, db: AsyncSession = Depends(get_db)):
    """Create a new project and initialize pipeline steps."""
    project = await _create_project_and_steps(data, db)
    return ProjectResponse.model_validate(project)


@router.post("/import-ppt", response_model=ProjectResponse, status_code=201)
async def import_ppt_project(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str = Form(...),
    aspect_ratio: str = Form("16:9"),
    video_template: str = Form("slideshow"),
    subtitle_enabled: bool = Form(True),
    tts_voice_id: str | None = Form(None),
    tts_voice_clone_id: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
):
    """Create a project from a PPT: slides → images, speaker notes → narration.

    Renders slides with LibreOffice (slow), so the import runs as a background
    task; the project is returned immediately with status "processing". When the
    import finishes the first four pipeline steps are marked completed and the
    user can run the pipeline from `tts_audio`.
    """
    name = (file.filename or "").lower()
    if not (name.endswith(".pptx") or name.endswith(".ppt")):
        raise HTTPException(status_code=400, detail="请上传 .pptx 或 .ppt 文件")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="上传的文件为空")
    if len(content) > 50 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="文件过大（上限 50MB）")

    data = ProjectCreate(
        title=title,
        topic=title,
        source_type="ppt",
        aspect_ratio=aspect_ratio,
        video_template=video_template,
        subtitle_enabled=subtitle_enabled,
        tts_voice_id=tts_voice_id or None,
        tts_voice_clone_id=tts_voice_clone_id or None,
    )
    project = await _create_project_and_steps(data, db)
    project.status = "processing"
    # Commit so the background import (which uses its own session) sees the
    # project, then refresh to reload server-generated columns (created_at/
    # updated_at) that the commit expires — otherwise model_validate below would
    # trigger a lazy load on the async session and raise MissingGreenlet.
    await db.commit()
    await db.refresh(project)
    project_id = project.id
    response = ProjectResponse.model_validate(project)

    async def _run_import():
        from ..services.ppt_import_service import PPTImportService
        service = PPTImportService()
        try:
            await service.import_ppt(project_id, content, file.filename or "presentation.pptx")
        except Exception as e:
            logger.error("PPT import failed for %s: %s", project_id, e, exc_info=True)
            # Surface the failure on the pipeline steps so the user sees why,
            # instead of being left with a silent, empty project.
            try:
                await service._set_prefilled_steps(project_id, "failed", error_message=f"PPT 导入失败：{e}")
            except Exception:
                logger.exception("Failed to mark PPT steps failed for %s", project_id)
            async with async_session_factory() as db2:
                proj = await db2.get(Project, project_id)
                if proj:
                    proj.status = "failed"
                    await db2.commit()

    background_tasks.add_task(_run_import)
    return response


@router.get("/{project_id}", response_model=ProjectDetailResponse)
async def get_project(project_id: str, db: AsyncSession = Depends(get_db)):
    """Get project detail with all related data."""
    await sync_pipeline_steps(db, project_id)
    result = await db.execute(
        select(Project)
        .where(Project.id == project_id)
        .options(
            selectinload(Project.pipeline_steps),
            selectinload(Project.article),
            selectinload(Project.script),
        )
    )
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return ProjectDetailResponse.model_validate(project)


@router.put("/{project_id}", response_model=ProjectResponse)
async def update_project(project_id: str, data: ProjectUpdate, db: AsyncSession = Depends(get_db)):
    """Update project settings."""
    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    update_fields = data.model_dump(exclude_unset=True)
    for field, value in update_fields.items():
        setattr(project, field, value)

    # 当切换竖屏合成开关时，同步更新 pipeline step 状态
    if "portrait_composite_enabled" in update_fields:
        step_result = await db.execute(
            select(PipelineStep).where(
                PipelineStep.project_id == project_id,
                PipelineStep.step_name == "portrait_composite",
            )
        )
        portrait_step = step_result.scalar_one_or_none()
        if portrait_step:
            if update_fields["portrait_composite_enabled"]:
                # 启用：从 skipped 恢复为 pending（仅当当前是 skipped 时）
                if portrait_step.status == "skipped":
                    portrait_step.status = "pending"
            else:
                # 禁用：标记为 skipped（除非正在运行）
                if portrait_step.status not in ("in_progress",):
                    portrait_step.status = "skipped"

    # 切换成片引擎时,同步"分镜规划"步骤是否跳过
    if "video_template" in update_fields:
        await db.flush()
        await sync_pipeline_steps(db, project_id)

    # 当更新了图片宽高时，自动同步 aspect_ratio
    if "image_width" in update_fields or "image_height" in update_fields:
        w = project.image_width
        h = project.image_height
        if w and h:
            ratio = w / h
            if abs(ratio - 16 / 9) < 0.05:
                project.aspect_ratio = "16:9"
            elif abs(ratio - 9 / 16) < 0.05:
                project.aspect_ratio = "9:16"
            elif abs(ratio - 1) < 0.05:
                project.aspect_ratio = "1:1"
            else:
                project.aspect_ratio = f"{w}:{h}"

    await db.flush()
    await db.refresh(project)
    return ProjectResponse.model_validate(project)


@router.delete("/{project_id}", status_code=204)
async def delete_project(project_id: str, db: AsyncSession = Depends(get_db)):
    """Delete project and all associated data."""
    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    await db.delete(project)


@router.post("/{project_id}/duplicate", response_model=ProjectResponse, status_code=201)
async def duplicate_project(project_id: str, db: AsyncSession = Depends(get_db)):
    """Clone a project."""
    result = await db.execute(select(Project).where(Project.id == project_id))
    original = result.scalar_one_or_none()
    if not original:
        raise HTTPException(status_code=404, detail="Project not found")

    new_project = Project(
        title=f"{original.title} (copy)",
        topic=original.topic,
        source_type=original.source_type,
        aspect_ratio=original.aspect_ratio,
        video_template=original.video_template,
        portrait_composite_enabled=getattr(original, "portrait_composite_enabled", True),
        portrait_bg_color=getattr(original, "portrait_bg_color", "#1A1A2E"),
        portrait_title_text=getattr(original, "portrait_title_text", None),
    )
    db.add(new_project)
    await db.flush()

    portrait_enabled = getattr(original, "portrait_composite_enabled", True)
    for i, step_name in enumerate(PipelineStep.STEP_NAMES):
        if step_name == "topic_input":
            initial_status = "completed"
        elif step_name == "portrait_composite" and not portrait_enabled:
            initial_status = "skipped"
        else:
            initial_status = "pending"

        step = PipelineStep(
            project_id=new_project.id,
            step_name=step_name,
            step_order=i,
            status=initial_status,
        )
        db.add(step)

    await db.flush()
    return ProjectResponse.model_validate(new_project)


# --- Article endpoints ---

@router.get("/{project_id}/article", response_model=ArticleResponse)
async def get_article(project_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Article).where(Article.project_id == project_id))
    article = result.scalar_one_or_none()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    return ArticleResponse.model_validate(article)


@router.put("/{project_id}/article", response_model=ArticleResponse)
async def update_article(project_id: str, data: ArticleUpdate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Article).where(Article.project_id == project_id))
    article = result.scalar_one_or_none()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(article, field, value)
    article.is_manual = True
    article.version += 1
    if data.content:
        article.word_count = len(data.content)

    await db.flush()
    return ArticleResponse.model_validate(article)


# --- Segment endpoints ---

@router.get("/{project_id}/segments", response_model=list[SegmentResponse])
async def list_segments(project_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Segment)
        .where(Segment.project_id == project_id)
        .order_by(Segment.segment_order)
    )
    return [SegmentResponse.model_validate(s) for s in result.scalars().all()]


@router.post("/{project_id}/segments/generate-chapter-titles")
async def generate_chapter_titles(project_id: str, db: AsyncSession = Depends(get_db)):
    """Use AI to generate chapter titles for all segments."""
    seg_result = await db.execute(
        select(Segment)
        .where(Segment.project_id == project_id)
        .order_by(Segment.segment_order)
    )
    segments = list(seg_result.scalars().all())
    if not segments:
        raise HTTPException(status_code=404, detail="No segments found")

    # Get default text provider
    from ..models import ProviderConfig
    from ..providers.registry import ProviderRegistry, ProviderType
    provider_result = await db.execute(
        select(ProviderConfig)
        .where(ProviderConfig.provider_type == "text", ProviderConfig.is_default == True)
    )
    text_config = provider_result.scalar_one_or_none()
    if not text_config:
        raise HTTPException(status_code=400, detail="No text provider configured")

    extra_config = json.loads(text_config.config_json) if text_config.config_json else None
    text_provider = ProviderRegistry.instantiate(
        provider_type=ProviderType.TEXT,
        key=text_config.provider_key,
        api_key=text_config.api_key or "",
        api_base_url=text_config.api_base_url or "",
        model_id=text_config.model_id or "",
        config=extra_config,
    )

    # Build prompt
    numbered = "\n".join(f"[段落{i+1}]: {seg.content[:200]}" for i, seg in enumerate(segments))
    from ..providers.text.base import TextGenerationRequest
    response = await text_provider.generate(TextGenerationRequest(
        prompt=(
            f"请为以下{len(segments)}个段落各生成一个简短的章节标题（8字以内），用于视频章节导航。\n"
            f"要求：简洁有力、吸引点击、概括段落核心内容。\n"
            f"严格按格式输出，每行一个：\n"
            f"1. 标题\n2. 标题\n...\n\n{numbered}"
        ),
        system_prompt="你是一个专业的视频章节标题撰写者。只输出编号和标题，不要任何其他内容。",
        temperature=0.7,
        max_tokens=1024,
    ))

    # Parse titles
    import re
    lines = [l.strip() for l in response.content.strip().split("\n") if l.strip()]
    titles = []
    for line in lines:
        m = re.match(r"^\d+[\.\、\)\)]\s*(.+)", line)
        titles.append(m.group(1).strip() if m else line.strip())

    # Update segments
    for i, seg in enumerate(segments):
        seg.chapter_title = titles[i] if i < len(titles) else f"第{i+1}章"

    await db.flush()
    return [SegmentResponse.model_validate(s) for s in segments]


@router.post("/{project_id}/segments", response_model=SegmentResponse)
async def create_segment(project_id: str, data: SegmentCreate,
                         db: AsyncSession = Depends(get_db)):
    """Manually add a segment, optionally inserting it at a given position.

    Segments downstream (image, script, audio) sync per-segment: the new row
    appears in the image gallery for AI generation/upload, and its script can
    be generated or edited individually.
    """
    article_result = await db.execute(
        select(Article).where(Article.project_id == project_id)
    )
    article = article_result.scalar_one_or_none()
    if not article:
        raise HTTPException(status_code=404, detail="Article not found; generate or import content first")

    seg_result = await db.execute(
        select(Segment)
        .where(Segment.project_id == project_id)
        .order_by(Segment.segment_order)
    )
    segments = list(seg_result.scalars().all())

    # Resolve target order: clamp the requested position into [0, len]; append when omitted.
    if data.position is None:
        target_order = len(segments)
    else:
        target_order = max(0, min(data.position, len(segments)))

    # Shift existing segments at/after the target down by one. Process in
    # descending order and flush per row so the (article_id, segment_order)
    # unique constraint never transiently collides.
    for seg in sorted(
        (s for s in segments if s.segment_order >= target_order),
        key=lambda s: s.segment_order,
        reverse=True,
    ):
        seg.segment_order += 1
        await db.flush()

    segment = Segment(
        article_id=article.id,
        project_id=project_id,
        segment_order=target_order,
        content=data.content,
        image_prompt=data.image_prompt,
        chapter_title=data.chapter_title,
        script_text=data.script_text,
    )
    db.add(segment)
    await db.flush()
    await db.refresh(segment)
    return SegmentResponse.model_validate(segment)


@router.put("/{project_id}/segments/{segment_id}", response_model=SegmentResponse)
async def update_segment(project_id: str, segment_id: str, data: SegmentUpdate,
                          db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Segment).where(Segment.id == segment_id, Segment.project_id == project_id)
    )
    segment = result.scalar_one_or_none()
    if not segment:
        raise HTTPException(status_code=404, detail="Segment not found")

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(segment, field, value)

    await db.flush()
    return SegmentResponse.model_validate(segment)


@router.delete("/{project_id}/segments/{segment_id}")
async def delete_segment(project_id: str, segment_id: str,
                         db: AsyncSession = Depends(get_db)):
    """Delete a segment along with everything derived from it.

    段落删掉之后,它在整篇口播稿里的那一段、音频分段(chunks.json + mp3)和拼好的
    整段语音也要一起去掉,否则视频里还会念到已删的内容。图片走 cascade。
    """
    result = await db.execute(
        select(Segment).where(Segment.id == segment_id, Segment.project_id == project_id)
    )
    segment = result.scalar_one_or_none()
    if not segment:
        raise HTTPException(status_code=404, detail="Segment not found")

    removed_order = segment.segment_order
    count_result = await db.execute(
        select(func.count()).select_from(Segment).where(Segment.project_id == project_id)
    )
    previous_count = count_result.scalar() or 0

    await db.delete(segment)
    await db.flush()

    # Pull every later segment up by one. Process ascending with a flush per row
    # so the unique constraint never transiently collides.
    later_result = await db.execute(
        select(Segment)
        .where(Segment.project_id == project_id, Segment.segment_order > removed_order)
        .order_by(Segment.segment_order)
    )
    for seg in later_result.scalars().all():
        seg.segment_order -= 1
        await db.flush()

    from ..services.audio_service import sync_after_segment_removed
    try:
        sync = await sync_after_segment_removed(db, project_id, removed_order, previous_count)
    except Exception:
        # 段落本身已经删掉了,同步没做完不该让整个删除失败。口播稿的写入在
        # sync 的最前面,能走到这里说明它要么没执行、要么已经成功但后续炸了 ——
        # 两种都不能断言"没动它",所以报 None(未知),别让前端说反话。
        logger.exception("Failed to sync script/audio after deleting segment")
        sync = {"script_synced": None, "chunks_synced": False, "audio_duration": None}
    await db.flush()

    return {"status": "ok", **sync}


@router.post("/{project_id}/segments/{segment_id}/script/regenerate", response_model=SegmentResponse)
async def regenerate_segment_script(project_id: str, segment_id: str,
                                    db: AsyncSession = Depends(get_db)):
    """AI-generate the oral broadcast script (口播稿) for a single segment."""
    result = await db.execute(
        select(Segment).where(Segment.id == segment_id, Segment.project_id == project_id)
    )
    segment = result.scalar_one_or_none()
    if not segment:
        raise HTTPException(status_code=404, detail="Segment not found")

    from ..services.script_service import ScriptService
    try:
        await ScriptService().regenerate_segment_script(project_id, segment_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Failed to regenerate segment script")
        raise HTTPException(status_code=500, detail=str(e))

    await db.refresh(segment)
    return SegmentResponse.model_validate(segment)


# --- Image endpoints ---

@router.get("/{project_id}/images", response_model=list[ImageAssetResponse])
async def list_images(project_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(ImageAsset).where(ImageAsset.project_id == project_id)
    )
    return [ImageAssetResponse.model_validate(i) for i in result.scalars().all()]


@router.post("/{project_id}/generate-prompts")
async def generate_image_prompts(project_id: str, db: AsyncSession = Depends(get_db)):
    """Generate image prompts for all segments without generating images."""
    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    from ..services.image_service import ImageService
    service = ImageService()
    try:
        prompts = await service.generate_prompts_only(project_id)
        return {"status": "ok", "prompts": prompts}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{project_id}/segments/{segment_id}/image/regenerate", response_model=ImageAssetResponse)
async def regenerate_segment_image(
    project_id: str,
    segment_id: str,
    data: ImageRegenerateRequest | None = None,
    background_tasks: BackgroundTasks = BackgroundTasks(),
    db: AsyncSession = Depends(get_db),
):
    """Regenerate a single image for a segment with optional custom prompt."""
    # Validate segment exists
    result = await db.execute(
        select(Segment).where(Segment.id == segment_id, Segment.project_id == project_id)
    )
    segment = result.scalar_one_or_none()
    if not segment:
        raise HTTPException(status_code=404, detail="Segment not found")

    # Update prompt if provided (immediately visible)
    custom_prompt = data.prompt if data else None
    if custom_prompt is not None:
        segment.image_prompt = custom_prompt
        await db.flush()

    # Mark existing image as generating
    img_result = await db.execute(
        select(ImageAsset).where(ImageAsset.segment_id == segment_id)
    )
    image_asset = img_result.scalars().first()
    if image_asset:
        image_asset.status = "generating"
        await db.flush()

    await db.commit()

    # Run regeneration in background
    from ..services.image_service import ImageService
    service = ImageService()
    background_tasks.add_task(service.regenerate_single_image, project_id, segment_id, custom_prompt)

    return ImageAssetResponse.model_validate(image_asset) if image_asset else ImageAssetResponse(
        id="", segment_id=segment_id, file_path="", prompt_used=custom_prompt,
        width=None, height=None, is_manual=False, status="generating",
        created_at=datetime.now(),
    )


@router.post("/{project_id}/segments/{segment_id}/image/upload", response_model=ImageAssetResponse)
async def upload_segment_image(
    project_id: str,
    segment_id: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """Upload a custom image for a segment."""
    # Validate segment exists
    result = await db.execute(
        select(Segment).where(Segment.id == segment_id, Segment.project_id == project_id)
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Segment not found")

    # Validate file type
    allowed_types = {"image/png", "image/jpeg", "image/webp", "image/gif"}
    if file.content_type not in allowed_types:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {file.content_type}")

    # Save file
    settings = get_settings()
    output_dir = Path(settings.storage.base_dir) / "images" / project_id
    output_dir.mkdir(parents=True, exist_ok=True)

    ext = file.filename.rsplit(".", 1)[-1] if file.filename and "." in file.filename else "png"
    filename = f"{segment_id}_manual_{uuid.uuid4().hex[:8]}.{ext}"
    file_path = output_dir / filename

    content = await file.read()
    file_path.write_bytes(content)

    # Update or create ImageAsset
    result = await db.execute(
        select(ImageAsset).where(ImageAsset.segment_id == segment_id)
    )
    image_asset = result.scalars().first()

    rel_path = str(file_path.relative_to(Path(settings.storage.base_dir).parent))

    if image_asset:
        image_asset.file_path = rel_path
        image_asset.is_manual = True
        image_asset.status = "completed"
        image_asset.file_size = len(content)
        image_asset.prompt_used = None
        image_asset.provider_id = None
    else:
        image_asset = ImageAsset(
            segment_id=segment_id,
            project_id=project_id,
            file_path=rel_path,
            is_manual=True,
            status="completed",
            file_size=len(content),
        )
        db.add(image_asset)

    await db.flush()
    await db.refresh(image_asset)
    return ImageAssetResponse.model_validate(image_asset)


# --- Script endpoints ---

@router.get("/{project_id}/script", response_model=ScriptResponse)
async def get_script(project_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Script).where(Script.project_id == project_id))
    script = result.scalar_one_or_none()
    if not script:
        raise HTTPException(status_code=404, detail="Script not found")
    return ScriptResponse.model_validate(script)


@router.put("/{project_id}/script", response_model=ScriptResponse)
async def update_script(project_id: str, data: ScriptUpdate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Script).where(Script.project_id == project_id))
    script = result.scalar_one_or_none()
    if not script:
        raise HTTPException(status_code=404, detail="Script not found")

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(script, field, value)
    script.is_manual = True
    script.version += 1

    # Sync per-segment script_text from the updated full script
    script_parts = []
    if data.content:
        seg_result = await db.execute(
            select(Segment)
            .where(Segment.project_id == project_id)
            .order_by(Segment.segment_order)
        )
        segments = list(seg_result.scalars().all())
        if segments:
            # Split script by double newline to match segments
            script_parts = [p.strip() for p in data.content.split("\n\n") if p.strip()]
            for i, seg in enumerate(segments):
                if i < len(script_parts):
                    seg.script_text = script_parts[i]
                # If fewer script parts than segments, leave remaining unchanged

        # Also sync chunks.json so audio chunk UI and regeneration use new text
        if script_parts:
            from ..services.audio_service import clean_script_for_tts
            settings = get_settings()
            chunks_json_path = Path(settings.storage.base_dir) / "audio" / project_id / "chunks" / "chunks.json"
            if chunks_json_path.exists():
                import json as _json
                meta = _json.loads(chunks_json_path.read_text())
                seg_idx = 0
                for chunk in meta["chunks"]:
                    if chunk.get("type") in ("intro", "outro"):
                        continue
                    if seg_idx < len(script_parts):
                        clean_text = clean_script_for_tts(script_parts[seg_idx])
                        if clean_text != chunk.get("text"):
                            # 文字变了但音频还是旧的,标脏让音频页提示"待重新生成"
                            chunk["stale"] = True
                        chunk["text"] = clean_text
                        chunk["chars"] = len(clean_text)
                    seg_idx += 1
                chunks_json_path.write_text(_json.dumps(meta, ensure_ascii=False, indent=2))

    await db.flush()
    return ScriptResponse.model_validate(script)


# --- Audio endpoints ---

@router.get("/{project_id}/audio", response_model=AudioAssetResponse)
async def get_audio(project_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AudioAsset).where(AudioAsset.project_id == project_id))
    audio = result.scalar_one_or_none()
    if not audio:
        raise HTTPException(status_code=404, detail="Audio not found")
    return AudioAssetResponse.model_validate(audio)


# --- Audio chunk endpoints ---

@router.get("/{project_id}/audio/chunks", response_model=AudioChunksListResponse)
async def get_audio_chunks(project_id: str):
    """List all TTS chunks with playable URLs."""
    from ..services.audio_service import AudioService
    service = AudioService()
    meta = await service.get_audio_chunks(project_id)
    if not meta:
        raise HTTPException(status_code=404, detail="No chunks found")

    settings = get_settings()
    chunks_base = f"{settings.storage.base_dir}/audio/{project_id}/chunks"

    chunk_responses = []
    for c in meta["chunks"]:
        chunk_responses.append(AudioChunkResponse(
            index=c["index"],
            text=c["text"],
            file=c["file"],
            file_url=f"/{chunks_base}/{c['file']}",
            duration=c.get("duration", 0),
            speed=c.get("speed", 0),
            chars=c.get("chars", len(c["text"])),
            stale=c.get("stale", False),
        ))

    return AudioChunksListResponse(
        chunks=chunk_responses,
        voice_id=meta.get("voice_display", meta.get("voice_id", "")),
        use_icl=meta.get("use_icl", False),
    )


@router.get("/{project_id}/audio/tts-progress")
async def get_tts_progress(project_id: str, db: AsyncSession = Depends(get_db)):
    """语音合成实时进度:数已逐段落盘的段落音频 / 总段落数。

    段落音频在合成时就一段段写入 segments/seg_XXX/speech.mp3,前端可在合成
    进行中轮询本接口显示"已完成 X/N 段",并逐个试听已完成段落。
    """
    settings = get_settings()

    total_result = await db.execute(
        select(func.count()).select_from(Segment).where(Segment.project_id == project_id)
    )
    total = total_result.scalar() or 0

    step_result = await db.execute(
        select(PipelineStep).where(
            PipelineStep.project_id == project_id,
            PipelineStep.step_name == "tts_audio",
        )
    )
    step = step_result.scalar_one_or_none()
    status = step.status if step else "pending"

    # 只数【本次运行】新生成的段:段落音频在合成时逐个覆盖写入,重跑已完成的项目时
    # 旧文件仍在盘上,若全数进去会瞬间显示 100%。用步骤 started_at(UTC)作分界,
    # 只计 mtime ≥ started_at 的段(留 2s 容差)。started_at 缺失则回退为全数。
    start_epoch = None
    if step and step.started_at:
        start_epoch = step.started_at.replace(tzinfo=timezone.utc).timestamp() - 2

    seg_dir = Path(settings.storage.base_dir) / "audio" / project_id / "segments"
    done_segments = []
    if seg_dir.exists():
        for d in sorted(seg_dir.iterdir()):
            name = d.name
            if not (name.startswith("seg_") and name[4:].isdigit()):
                continue
            speech = d / "speech.mp3"
            if not speech.exists():
                continue
            if start_epoch is not None and speech.stat().st_mtime < start_epoch:
                continue  # 上一次运行留下的旧文件,不计入本次进度
            done_segments.append({
                "order": int(name[4:]),
                "url": f"/{settings.storage.base_dir}/audio/{project_id}/segments/{name}/speech.mp3",
            })

    return {
        "total": total,
        "done": len(done_segments),
        "status": status,
        "segments": done_segments,
    }


@router.post("/{project_id}/audio/chunks/{chunk_index}/regenerate", response_model=AudioChunkResponse)
async def regenerate_audio_chunk(project_id: str, chunk_index: int):
    """Re-synthesize a single chunk."""
    from ..services.audio_service import AudioService
    service = AudioService()
    try:
        chunk = await service.regenerate_chunk(project_id, chunk_index)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    settings = get_settings()
    chunks_base = f"{settings.storage.base_dir}/audio/{project_id}/chunks"
    return AudioChunkResponse(
        index=chunk["index"],
        text=chunk["text"],
        file=chunk["file"],
        file_url=f"/{chunks_base}/{chunk['file']}",
        duration=chunk.get("duration", 0),
        speed=chunk.get("speed", 0),
        chars=chunk.get("chars", len(chunk["text"])),
        stale=chunk.get("stale", False),
    )


@router.put("/{project_id}/audio/chunks/{chunk_index}/text", response_model=AudioChunkUpdateResponse)
async def update_audio_chunk_text(project_id: str, chunk_index: int, data: AudioChunkTextUpdate):
    """直接改写某个分段的文字,并同步回口播稿(段落 + 整篇)。"""
    from ..services.audio_service import AudioService
    service = AudioService()
    try:
        chunk = await service.update_chunk_text(project_id, chunk_index, data.text)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    settings = get_settings()
    chunks_base = f"{settings.storage.base_dir}/audio/{project_id}/chunks"
    return AudioChunkUpdateResponse(
        index=chunk["index"],
        text=chunk["text"],
        file=chunk["file"],
        file_url=f"/{chunks_base}/{chunk['file']}",
        duration=chunk.get("duration", 0),
        speed=chunk.get("speed", 0),
        chars=chunk.get("chars", len(chunk["text"])),
        stale=chunk.get("stale", False),
        script_synced=chunk.get("script_synced", True),
    )


@router.post("/{project_id}/audio/concatenate")
async def concatenate_audio_chunks(project_id: str):
    """Re-concatenate all persisted chunks into final audio."""
    from ..services.audio_service import AudioService
    service = AudioService()
    try:
        result = await service.concatenate_chunks(project_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return result


def _safe_filename_part(text: str, max_len: int = 40) -> str:
    """把任意文本清成能当文件名的片段(去掉非法字符、折叠空白、限长)。"""
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '', text or '')
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    return cleaned[:max_len] or "untitled"


def _chunk_label(chunk: dict, index: int) -> str:
    """分段的可读名:片头 / 片尾 / 第NN段。"""
    ctype = chunk.get("type")
    if ctype == "intro":
        return "片头"
    if ctype == "outro":
        return "片尾"
    return f"第{index + 1:02d}段"


def _chunk_download_name(chunk: dict, index: int, project_title: str) -> str:
    """单段音频的下载文件名,如「骨龄科普_第02段.mp3」「骨龄科普_片头.mp3」。"""
    return f"{_safe_filename_part(project_title)}_{_chunk_label(chunk, index)}.mp3"


async def _load_chunks_or_404(project_id: str) -> tuple[list[dict], Path]:
    """取出某项目的分段列表和 chunks 目录,没有则 404。"""
    from ..services.audio_service import AudioService
    service = AudioService()
    meta = await service.get_audio_chunks(project_id)
    if not meta or not meta.get("chunks"):
        raise HTTPException(status_code=404, detail="该项目还没有分段音频,请先生成语音")
    chunks_dir = Path(get_settings().storage.base_dir) / "audio" / project_id / "chunks"
    return meta["chunks"], chunks_dir


@router.get("/{project_id}/audio/chunks/download-all")
async def download_all_audio_chunks(project_id: str, db: AsyncSession = Depends(get_db)):
    """把所有分段音频打包成一个 zip 下载,文件名按段落编号/片头片尾命名。"""
    import io
    import zipfile

    chunks, chunks_dir = await _load_chunks_or_404(project_id)
    project = await db.get(Project, project_id)
    title = project.title if project else project_id

    buf = io.BytesIO()
    used: set[str] = set()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, chunk in enumerate(chunks):
            src = chunks_dir / chunk["file"]
            if not src.exists():
                continue
            name = _chunk_download_name(chunk, i, title)
            # 避免同名(清洗后标题相同、编号相同的极端情况)覆盖
            if name in used:
                stem, ext = name.rsplit(".", 1)
                name = f"{stem}_{i}.{ext}"
            used.add(name)
            zf.write(src, arcname=name)
    if not used:
        raise HTTPException(status_code=404, detail="分段音频文件缺失,请重新生成语音")
    buf.seek(0)

    zip_name = f"{_safe_filename_part(title)}_分段音频.zip"
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"segments.zip\"; "
                f"filename*=UTF-8''{quote(zip_name)}"
            )
        },
    )


@router.get("/{project_id}/audio/chunks/{chunk_index}/download")
async def download_audio_chunk(project_id: str, chunk_index: int,
                               db: AsyncSession = Depends(get_db)):
    """下载单个分段的音频文件(带可读的中文文件名)。"""
    chunks, chunks_dir = await _load_chunks_or_404(project_id)
    if chunk_index < 0 or chunk_index >= len(chunks):
        raise HTTPException(status_code=404, detail="分段序号超出范围")

    chunk = chunks[chunk_index]
    src = chunks_dir / chunk["file"]
    if not src.exists():
        raise HTTPException(status_code=404, detail="该分段音频文件不存在,请重新生成")

    project = await db.get(Project, project_id)
    title = project.title if project else project_id
    return FileResponse(
        path=str(src),
        media_type="audio/mpeg",
        filename=_chunk_download_name(chunk, chunk_index, title),
    )


@router.post("/{project_id}/audio/chunks/export")
async def export_audio_chunks(project_id: str):
    """把所有分段音频复制成一个「分段音频」文件夹(文件名可读:第01段.mp3 / 片头.mp3),
    并直接在系统文件管理器里打开该文件夹。

    磁盘上的分段本是 chunk_000.mp3 这种无意义名字,这里统一导出成可读名,方便直接
    从文件夹里取用、拖拽、批量处理,免去逐个「另存为」。
    """
    import platform
    import shutil
    import subprocess

    chunks, chunks_dir = await _load_chunks_or_404(project_id)
    export_dir = (Path(get_settings().storage.base_dir) / "audio" / project_id / "分段音频")

    # 每次导出前清空,避免删过/改过的段落留下残留文件
    if export_dir.exists():
        shutil.rmtree(export_dir, ignore_errors=True)
    export_dir.mkdir(parents=True, exist_ok=True)

    count = 0
    used: set[str] = set()
    for i, chunk in enumerate(chunks):
        src = chunks_dir / chunk["file"]
        if not src.exists():
            continue
        name = f"{_chunk_label(chunk, i)}.mp3"
        if name in used:  # 极端情况下的重名保护
            name = f"{_chunk_label(chunk, i)}_{i}.mp3"
        used.add(name)
        shutil.copy2(src, export_dir / name)
        count += 1

    if count == 0:
        raise HTTPException(status_code=404, detail="分段音频文件缺失,请重新生成语音")

    # 导出好之后直接打开文件夹;打不开也不影响文件已就绪
    opened = True
    try:
        system = platform.system()
        if system == "Darwin":
            subprocess.Popen(["open", str(export_dir)])
        elif system == "Windows":
            subprocess.Popen(["explorer", str(export_dir)])
        else:
            subprocess.Popen(["xdg-open", str(export_dir)])
    except Exception as e:
        opened = False
        logger.warning("导出分段音频后打开文件夹失败: %s", e)

    return {"folder": str(export_dir), "count": count, "opened": opened}


# --- Video endpoints ---

@router.get("/{project_id}/videos", response_model=list[VideoOutputResponse])
async def list_videos(project_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(VideoOutput).where(VideoOutput.project_id == project_id)
    )
    return [VideoOutputResponse.model_validate(v) for v in result.scalars().all()]


@router.delete("/{project_id}/videos/{video_id}", status_code=204)
async def delete_video(project_id: str, video_id: str, db: AsyncSession = Depends(get_db)):
    """Delete a single video output and its file."""
    result = await db.execute(
        select(VideoOutput).where(VideoOutput.id == video_id, VideoOutput.project_id == project_id)
    )
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    # Delete file from disk
    if video.file_path:
        file_path = Path(video.file_path)
        if file_path.exists():
            file_path.unlink()

    await db.delete(video)
    await db.flush()


# --- Project-level prompt config ---

@router.get("/{project_id}/prompt-config", response_model=list[ResolvedPromptConfigSchema])
async def get_project_prompt_config(project_id: str, db: AsyncSession = Depends(get_db)):
    """Get resolved prompt configs for all steps of a project."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    from ..services.prompt_template_service import PromptTemplateService, DEFAULTS, VARIABLE_DESCRIPTIONS
    configs = []
    for step_name in DEFAULTS:
        config = await PromptTemplateService.resolve(db, step_name, project.metadata_json)
        if config:
            variable_descs = {v: VARIABLE_DESCRIPTIONS.get(v, v) for v in config.variables}
            configs.append(ResolvedPromptConfigSchema(
                step_name=config.step_name,
                system_prompt=config.system_prompt,
                user_prompt_template=config.user_prompt_template,
                temperature=config.temperature,
                max_tokens=config.max_tokens,
                variables=config.variables,
                variable_descriptions=variable_descs,
                is_override=config.is_override,
                description=DEFAULTS[step_name]["description"],
            ))
    return configs


@router.get("/{project_id}/prompt-config/{step_name}", response_model=ResolvedPromptConfigSchema)
async def get_project_prompt_config_step(project_id: str, step_name: str,
                                           db: AsyncSession = Depends(get_db)):
    """Get resolved prompt config for a single step."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    from ..services.prompt_template_service import PromptTemplateService, DEFAULTS, VARIABLE_DESCRIPTIONS
    config = await PromptTemplateService.resolve(db, step_name, project.metadata_json)
    if not config:
        raise HTTPException(status_code=404, detail=f"No template for step: {step_name}")

    variable_descs = {v: VARIABLE_DESCRIPTIONS.get(v, v) for v in config.variables}
    return ResolvedPromptConfigSchema(
        step_name=config.step_name,
        system_prompt=config.system_prompt,
        user_prompt_template=config.user_prompt_template,
        temperature=config.temperature,
        max_tokens=config.max_tokens,
        variables=config.variables,
        variable_descriptions=variable_descs,
        is_override=config.is_override,
        description=DEFAULTS.get(step_name, {}).get("description", ""),
    )


@router.put("/{project_id}/prompt-config/{step_name}")
async def update_project_prompt_config(project_id: str, step_name: str,
                                         data: ProjectPromptOverride,
                                         db: AsyncSession = Depends(get_db)):
    """Set project-level prompt override for a step."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    metadata = json.loads(project.metadata_json) if project.metadata_json else {}
    if "prompt_overrides" not in metadata:
        metadata["prompt_overrides"] = {}

    override = data.model_dump(exclude_none=True)
    if override:
        metadata["prompt_overrides"][step_name] = override

    project.metadata_json = json.dumps(metadata, ensure_ascii=False)
    await db.flush()
    return {"ok": True}


@router.delete("/{project_id}/prompt-config/{step_name}")
async def delete_project_prompt_config(project_id: str, step_name: str,
                                         db: AsyncSession = Depends(get_db)):
    """Remove project-level prompt override for a step (revert to system default)."""
    project = await db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    metadata = json.loads(project.metadata_json) if project.metadata_json else {}
    overrides = metadata.get("prompt_overrides", {})
    if step_name in overrides:
        del overrides[step_name]
        metadata["prompt_overrides"] = overrides
        project.metadata_json = json.dumps(metadata, ensure_ascii=False)
        await db.flush()
    return {"ok": True}


# --- Publish assets endpoints ---
# NOTE: Static path endpoints (regenerate-cover, cover-prompt, from-segment)
# MUST be defined before dynamic {platform} endpoints to avoid routing conflicts.

@router.get("/{project_id}/publish-assets", response_model=list[PublishAssetResponse])
async def list_publish_assets(project_id: str, db: AsyncSession = Depends(get_db)):
    """Get publish assets for all platforms."""
    result = await db.execute(
        select(PublishAsset).where(PublishAsset.project_id == project_id)
    )
    return [PublishAssetResponse.model_validate(a) for a in result.scalars().all()]


@router.post("/{project_id}/publish-assets/regenerate-cover")
async def regenerate_cover(
    project_id: str,
    data: CoverRegenerateRequest | None = None,
    background_tasks: BackgroundTasks = BackgroundTasks(),
    db: AsyncSession = Depends(get_db),
):
    """Regenerate AI cover images for all platforms."""
    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    custom_prompt = data.prompt if data else None
    from ..services.publish_service import PublishService
    service = PublishService()
    background_tasks.add_task(service.regenerate_covers, project_id, custom_prompt)

    return {"status": "ok", "message": "Cover regeneration started"}


@router.get("/{project_id}/publish-assets/cover-prompt")
async def get_cover_prompt(project_id: str, db: AsyncSession = Depends(get_db)):
    """Get the cover image generation prompt."""
    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return CoverPromptResponse(prompt=project.cover_prompt)


@router.put("/{project_id}/publish-assets/cover-prompt")
async def update_cover_prompt(
    project_id: str,
    data: CoverPromptUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Update the cover prompt without regenerating."""
    result = await db.execute(select(Project).where(Project.id == project_id))
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    project.cover_prompt = data.prompt
    await db.flush()
    return CoverPromptResponse(prompt=project.cover_prompt)


@router.post("/{project_id}/publish-assets/from-segment/{segment_id}")
async def use_segment_as_cover(
    project_id: str,
    segment_id: str,
    background_tasks: BackgroundTasks = BackgroundTasks(),
    db: AsyncSession = Depends(get_db),
):
    """Use a segment image as cover base and re-derive all platform covers."""
    # Validate segment image exists
    result = await db.execute(
        select(ImageAsset).where(
            ImageAsset.segment_id == segment_id,
            ImageAsset.project_id == project_id,
        )
    )
    image_asset = result.scalar_one_or_none()
    if not image_asset or not image_asset.file_path:
        raise HTTPException(status_code=404, detail="No image found for this segment")

    from ..services.publish_service import PublishService
    service = PublishService()
    background_tasks.add_task(service.regenerate_from_segment, project_id, segment_id)

    return {"status": "ok", "message": "Cover re-generation started"}


@router.put("/{project_id}/publish-assets/{platform}", response_model=PublishAssetResponse)
async def update_publish_asset(
    project_id: str,
    platform: str,
    data: PublishAssetUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Update title, description or tags for a platform."""
    result = await db.execute(
        select(PublishAsset).where(
            PublishAsset.project_id == project_id,
            PublishAsset.platform == platform,
        )
    )
    asset = result.scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=404, detail=f"Publish asset not found for platform: {platform}")

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(asset, field, value)

    await db.flush()
    await db.refresh(asset)
    return PublishAssetResponse.model_validate(asset)


@router.post("/{project_id}/publish-assets/{platform}/upload-cover", response_model=PublishAssetResponse)
async def upload_cover(
    project_id: str,
    platform: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
):
    """Upload a custom cover image for a specific platform."""
    valid_platforms = {"weixin", "xiaohongshu", "douyin", "tencent_video", "toutiao"}
    if platform not in valid_platforms:
        raise HTTPException(status_code=400, detail=f"Invalid platform: {platform}")

    allowed_types = {"image/png", "image/jpeg", "image/webp"}
    if file.content_type not in allowed_types:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {file.content_type}")

    content = await file.read()

    from ..services.publish_service import PublishService
    service = PublishService()
    await service.handle_cover_upload(project_id, platform, content, file.filename or "upload.png")

    # Return updated asset
    result = await db.execute(
        select(PublishAsset).where(
            PublishAsset.project_id == project_id,
            PublishAsset.platform == platform,
        )
    )
    asset = result.scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=404, detail="Publish asset not found")
    await db.refresh(asset)
    return PublishAssetResponse.model_validate(asset)
