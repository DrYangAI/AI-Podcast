"""Video composition service."""

import logging
import re
import uuid
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from ..database import async_session_factory
from ..models import Project, Segment, Script, ImageAsset, AudioAsset, VideoOutput
from ..config import get_settings
from ..video.composer import VideoComposer, calculate_segment_durations
from ..video.image_processor import ImageProcessor
from ..video.subtitle_renderer import (
    SubtitleRenderer, chars_per_line, SUBTITLE_SIDE_MARGIN,
)
from .audio_service import clean_script_for_tts

logger = logging.getLogger(__name__)

logger = logging.getLogger(__name__)


def _split_script_to_paragraphs(script, num_segments: int) -> list[str] | None:
    """Split the Script content into paragraphs matching the number of segments.

    The script (口播稿) is what TTS actually speaks, so using it for subtitles
    ensures subtitles match the narration audio.
    """
    if not script or not script.content:
        return None

    cleaned = clean_script_for_tts(script.content)
    # Split by double newlines (paragraph breaks)
    paragraphs = [p.strip() for p in re.split(r'\n\s*\n', cleaned) if p.strip()]

    if not paragraphs:
        return None

    # If paragraph count matches segment count, perfect 1:1 mapping
    if len(paragraphs) == num_segments:
        return paragraphs

    # If more paragraphs than segments, distribute evenly by character count
    if len(paragraphs) > num_segments:
        # Greedy merge: assign paragraphs to segments so total chars are balanced
        total_chars = sum(len(p) for p in paragraphs)
        target_per_segment = total_chars / num_segments
        merged = []
        current_group = []
        current_chars = 0
        seg_idx = 0
        for p in paragraphs:
            current_group.append(p)
            current_chars += len(p)
            # Move to next segment if we've reached the target (but keep at least 1 for remaining)
            remaining_segments = num_segments - seg_idx - 1
            remaining_paras = len(paragraphs) - (len(merged) + len(current_group))  # not yet consumed
            if remaining_segments > 0 and current_chars >= target_per_segment and remaining_paras >= remaining_segments:
                merged.append('\n'.join(current_group))
                current_group = []
                current_chars = 0
                seg_idx += 1
        # Append whatever is left as the last segment
        if current_group:
            merged.append('\n'.join(current_group))
        return merged

    # If fewer paragraphs than segments, try splitting long paragraphs by single newline
    lines = [line.strip() for line in cleaned.split('\n') if line.strip()]
    if len(lines) == num_segments:
        return lines

    # If still not matching, distribute lines across segments proportionally
    if len(lines) > num_segments:
        total_chars = sum(len(l) for l in lines)
        target_per_segment = total_chars / num_segments
        merged = []
        current_group = []
        current_chars = 0
        seg_idx = 0
        for l in lines:
            current_group.append(l)
            current_chars += len(l)
            remaining_segments = num_segments - seg_idx - 1
            remaining_lines = len(lines) - (len(merged) + len(current_group))
            if remaining_segments > 0 and current_chars >= target_per_segment and remaining_lines >= remaining_segments:
                merged.append('\n'.join(current_group))
                current_group = []
                current_chars = 0
                seg_idx += 1
        if current_group:
            merged.append('\n'.join(current_group))
        return merged

    # Fewer lines than segments: pad with empty strings is bad,
    # fall back to original paragraphs (better than nothing)
    return paragraphs


class VideoService:
    """Handles video composition from images + audio."""

    async def compose_video(self, project_id: str):
        """Compose the final video for a project."""
        settings = get_settings()

        async with async_session_factory() as db:
            project = await db.get(Project, project_id)
            if not project:
                raise ValueError(f"Project {project_id} not found")

            # 当竖屏合成启用时，步骤 7 强制使用 16:9 + 无字幕
            portrait_enabled = getattr(project, "portrait_composite_enabled", False)
            effective_aspect_ratio = project.aspect_ratio
            effective_subtitle_enabled = getattr(project, "subtitle_enabled", True)

            if portrait_enabled:
                effective_aspect_ratio = "16:9"
                effective_subtitle_enabled = False

            # Get segments
            result = await db.execute(
                select(Segment)
                .where(Segment.project_id == project_id)
                .order_by(Segment.segment_order)
            )
            segments = list(result.scalars().all())
            if not segments:
                raise ValueError("No segments found")

            # Get script (口播稿) for subtitle text — matches TTS audio
            result = await db.execute(select(Script).where(Script.project_id == project_id))
            script = result.scalar_one_or_none()

            # Get images
            result = await db.execute(
                select(ImageAsset)
                .where(ImageAsset.project_id == project_id, ImageAsset.status == "completed")
            )
            images = {img.segment_id: img for img in result.scalars().all()}

            # Get audio
            result = await db.execute(select(AudioAsset).where(AudioAsset.project_id == project_id))
            audio = result.scalar_one_or_none()
            if not audio or audio.status != "completed":
                raise ValueError("No completed audio found")

            # Check if segments have per-segment script_text and actual durations.
            # PPT-imported projects keep the per-segment path even when some slides
            # have empty notes (blank subtitle + silent still-frame).
            is_ppt = getattr(project, "source_type", "") == "ppt"
            has_segment_scripts = bool(segments) and (
                is_ppt or all(seg.script_text for seg in segments)
            )
            has_segment_durations = all(
                seg.duration_hint and seg.duration_hint > 0 for seg in segments
            )

            if has_segment_scripts:
                logger.info("Using per-segment script_text for subtitles")
            else:
                logger.info("Falling back to _split_script_to_paragraphs for subtitles")

            if has_segment_durations:
                actual_durations = [seg.duration_hint for seg in segments]
                logger.info("Using actual per-segment durations: %s",
                            [f"{d:.1f}s" for d in actual_durations])

            # Build subtitle texts from script (口播稿) so subtitles match narration
            script_paragraphs = None
            if not has_segment_scripts:
                script_paragraphs = _split_script_to_paragraphs(script, len(segments)) if script else None

            # Collect image paths in segment order
            image_paths = []
            segment_texts = []
            for i, segment in enumerate(segments):
                img = images.get(segment.id)
                if img and img.file_path:
                    image_paths.append(Path(img.file_path))
                    # Priority: segment.script_text > script_paragraphs > segment.content
                    if has_segment_scripts:
                        segment_texts.append(segment.script_text or "")
                    elif script_paragraphs and i < len(script_paragraphs):
                        segment_texts.append(script_paragraphs[i])
                    else:
                        segment_texts.append(segment.content)

            if not image_paths and project.video_template != "remotion":
                raise ValueError("No images available for video composition")

            # --- Inject intro/outro ---
            intro_text_val = (getattr(project, 'intro_text', None) or '').strip()
            outro_text_val = (getattr(project, 'outro_text', None) or '').strip()

            if intro_text_val and image_paths:
                image_paths.insert(0, image_paths[0])
                segment_texts.insert(0, clean_script_for_tts(intro_text_val))

            if outro_text_val and image_paths:
                image_paths.append(image_paths[-1])
                segment_texts.append(clean_script_for_tts(outro_text_val))

            # Adjust durations for intro/outro
            if has_segment_durations and (intro_text_val or outro_text_val):
                audio_seg_base = Path(settings.storage.base_dir) / "audio" / project_id / "segments"
                if intro_text_val:
                    intro_audio_file = audio_seg_base / "seg_intro" / "speech.mp3"
                    if intro_audio_file.exists():
                        from ..providers.tts.base import TTSProvider
                        actual_durations.insert(0, await TTSProvider._probe_duration(intro_audio_file))
                    else:
                        has_segment_durations = False
                if outro_text_val and has_segment_durations:
                    outro_audio_file = audio_seg_base / "seg_outro" / "speech.mp3"
                    if outro_audio_file.exists():
                        from ..providers.tts.base import TTSProvider
                        actual_durations.append(await TTSProvider._probe_duration(outro_audio_file))
                    else:
                        has_segment_durations = False

            # Build output path
            output_dir = Path(settings.storage.output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)

            file_name = self._build_filename(project, settings.output.naming_rule)
            output_path = output_dir / f"{file_name}.{settings.output.default_format}"

            # 每行字数按字号算,不能用配置里那个写死的 20:字幕字号可调到 96,
            # 20×96 已经是 1920 整幅画面宽 —— 竖屏那边修过同样的问题。
            frame_w = ImageProcessor.get_resolution(effective_aspect_ratio)[0]
            sub_font_size = getattr(project, "subtitle_font_size", 18) or 18
            per_line = chars_per_line(sub_font_size, frame_w, SUBTITLE_SIDE_MARGIN)
            max_lines = max(1, settings.subtitles.max_lines)

            if project.video_template == "remotion":
                # 动画引擎:按每段分镜渲染,字幕由渲染器逐字高亮,不走 ASR
                from . import remotion_service
                props = await remotion_service.project_props(
                    db, project, subtitles=effective_subtitle_enabled, aspect_ratio=effective_aspect_ratio,
                )
                await remotion_service.render_video(props, output_path, crf=settings.output.video_quality.crf)
                segment_texts = [seg["text"] for seg in props["segments"]]
                actual_durations = [seg["duration"] for seg in props["segments"]]
                has_segment_durations = True
                w, h = props["width"], props["height"]
            else:
                # Try ASR-based precise subtitles
                asr_srt_path = None
                if effective_subtitle_enabled:
                    from .asr_service import transcribe_and_generate_srt
                    asr_srt_dir = Path(settings.storage.base_dir) / "subtitles" / project_id
                    asr_srt_dir.mkdir(parents=True, exist_ok=True)
                    # 字幕文字用口播稿(TTS 念的原文),ASR 只提供时间轴 —— 否则
                    # Whisper 的同音词错误(骨龄→古灵)会直接进成片。segment_texts
                    # 此时已按播放顺序排好,片头/片尾也在里面。
                    asr_srt_path = await transcribe_and_generate_srt(
                        audio_path=Path(audio.file_path),
                        output_path=asr_srt_dir / "asr_subtitles.srt",
                        max_chars_per_line=max(per_line, per_line * max_lines - 2),
                        reference_texts=[clean_script_for_tts(t) for t in segment_texts],
                    )

                # Compose video
                composer = VideoComposer()
                await composer.compose(
                    image_paths=image_paths,
                    audio_path=Path(audio.file_path),
                    segments=segment_texts,
                    output_path=output_path,
                    aspect_ratio=effective_aspect_ratio,
                    template_name=project.video_template,
                    audio_duration=audio.duration,
                    segment_durations=actual_durations if has_segment_durations else None,
                    subtitle_config={
                        "enabled": effective_subtitle_enabled,
                        "font_size": getattr(project, "subtitle_font_size", 18),
                        "font_color": getattr(project, "subtitle_font_color", "#FFFFFF"),
                        "outline_width": getattr(project, "subtitle_outline_width", 1),
                        "margin_bottom": getattr(project, "subtitle_margin_bottom", 30),
                        "max_chars_per_line": per_line,
                        "max_lines": max_lines,
                    },
                    video_quality={
                        "crf": settings.output.video_quality.crf,
                        "preset": settings.output.video_quality.preset,
                        "codec": settings.output.video_quality.codec,
                        "audio_codec": settings.output.video_quality.audio_codec,
                        "fps": settings.output.video_quality.fps,
                    },
                    external_srt_path=asr_srt_path,
                )
                w, h = composer.image_processor.get_resolution(effective_aspect_ratio)

            # Get file size
            file_size = output_path.stat().st_size if output_path.exists() else 0

            # 当竖屏合成启用时，独立生成 SRT 字幕文件供步骤 8 使用
            subtitle_file_path = None
            if portrait_enabled and audio.duration:
                srt_dir = Path(settings.storage.base_dir) / "subtitles" / project_id
                srt_dir.mkdir(parents=True, exist_ok=True)
                srt_path = srt_dir / "portrait_subtitles.srt"

                durations = actual_durations if has_segment_durations else calculate_segment_durations(segment_texts, audio.duration)
                renderer = SubtitleRenderer()
                renderer.generate_srt(
                    segments=segment_texts,
                    durations=durations,
                    output_path=srt_path,
                    max_chars_per_line=settings.subtitles.max_chars_per_line,
                    max_lines=settings.subtitles.max_lines,
                )
                subtitle_file_path = str(srt_path)

            # Save video output record
            video = VideoOutput(
                project_id=project_id,
                file_path=str(output_path),
                file_name=output_path.name,
                aspect_ratio=effective_aspect_ratio,
                template_used=project.video_template,
                duration=audio.duration,
                resolution=f"{w}x{h}",
                file_size=file_size,
                has_subtitles=effective_subtitle_enabled,
                subtitle_file=subtitle_file_path,
                video_type="standard",
                status="completed",
            )
            db.add(video)
            await db.commit()
            return video

    def _build_filename(self, project: Project, naming_rule: str) -> str:
        """Build output filename from naming rule template."""
        now = datetime.now()
        replacements = {
            "{date}": now.strftime("%Y%m%d"),
            "{timestamp}": now.strftime("%Y%m%d_%H%M%S"),
            "{topic}": self._sanitize_filename(project.topic[:30]),
            "{aspect_ratio}": project.aspect_ratio.replace(":", "x"),
            "{template}": project.video_template,
            "{id}": project.id[:8],
        }
        result = naming_rule
        for key, value in replacements.items():
            result = result.replace(key, value)
        return result

    @staticmethod
    def _sanitize_filename(name: str) -> str:
        """Remove characters not safe for filenames or URLs."""
        # Strip markdown headings and leading whitespace
        name = re.sub(r'^[\s#]+', '', name)
        # Remove chars unsafe for filenames/URLs: ASCII specials, #, and full-width punctuation
        name = re.sub(r'[<>:"/\\|?*\s#？！：""''【】（）]+', '_', name)
        return name.strip('_')
