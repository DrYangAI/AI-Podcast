"""Segment model - paragraphs/sections split from the article."""

import uuid
from datetime import datetime

from sqlalchemy import String, Text, Integer, Float, DateTime, ForeignKey, UniqueConstraint, func  # noqa: E501
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base


class Segment(Base):
    __tablename__ = "segments"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid.uuid4().hex)
    article_id: Mapped[str] = mapped_column(String(32), ForeignKey("articles.id", ondelete="CASCADE"), nullable=False)
    project_id: Mapped[str] = mapped_column(String(32), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    segment_order: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    image_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_hint: Mapped[float | None] = mapped_column(Float, nullable=True)
    script_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    audio_file: Mapped[str | None] = mapped_column(Text, nullable=True)
    chapter_title: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # 动画引擎(Remotion)的分镜:这一段用哪个画面模板、填什么内容,JSON 文本。
    # 为空时默认用该段配图 + 运镜。
    scene_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    __table_args__ = (
        UniqueConstraint("article_id", "segment_order", name="uq_segment_order"),
    )

    # Relationships
    article = relationship("Article", back_populates="segments")
    project = relationship("Project", back_populates="segments")
    image = relationship("ImageAsset", back_populates="segment", uselist=False, cascade="all, delete-orphan")
