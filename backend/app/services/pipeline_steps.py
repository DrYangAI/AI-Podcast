"""让每个项目的流水线步骤与 PipelineStep.STEP_NAMES 保持一致。

旧项目缺少后来新增的步骤(竖屏合成、发布素材、分镜规划),这里统一补齐,
并按 STEP_NAMES 的顺序重排 step_order。分镜规划只对动画引擎项目有意义,
其他引擎下标记为 skipped。
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import PipelineStep, Project

SCENE_STEP = "scene_planning"


def scene_step_applies(project: Project | None) -> bool:
    return bool(project and project.video_template == "remotion")


async def sync_pipeline_steps(db: AsyncSession, project_id: str) -> None:
    project = await db.get(Project, project_id)
    if project is None:
        return
    result = await db.execute(select(PipelineStep).where(PipelineStep.project_id == project_id))
    steps = {s.step_name: s for s in result.scalars().all()}
    if not steps:
        return

    changed = False
    portrait_on = bool(getattr(project, "portrait_composite_enabled", True))
    for i, name in enumerate(PipelineStep.STEP_NAMES):
        step = steps.get(name)
        if step is None:
            status = "pending"
            if name == "portrait_composite" and not portrait_on:
                status = "skipped"
            step = PipelineStep(project_id=project_id, step_name=name, step_order=i, status=status)
            db.add(step)
            steps[name] = step
            changed = True
        elif step.step_order != i:
            step.step_order = i
            changed = True

    scene = steps[SCENE_STEP]
    if scene_step_applies(project):
        if scene.status == "skipped":
            scene.status = "pending"
            changed = True
    elif scene.status == "pending":
        scene.status = "skipped"
        changed = True

    if changed:
        await db.commit()
