"""API schemas for the lesson catalog and database-backed media."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LessonVideoResponse(BaseModel):
    type: Literal["file"] = "file"
    src: str


class LessonCueResponse(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    es: str
    tr: dict[str, str]


class LessonGapResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    kind: Literal["quiz", "nextWord", "answer", "repeat"]
    pause_at: float = Field(ge=0, alias="pauseAt", serialization_alias="pauseAt")
    context: str = ""
    options: list[str] = Field(default_factory=list)
    answer: str
    accept: list[str] = Field(default_factory=list)
    translation: dict[str, str]
    max_attempts: int = Field(default=3, ge=1, alias="maxAttempts", serialization_alias="maxAttempts")


class LessonResponse(BaseModel):
    """Frontend-compatible lesson catalog entry."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    title: dict[str, str]
    description: dict[str, str]
    level: str
    duration_seconds: int | None = Field(default=None, serialization_alias="durationSec")
    cover: str | None = None
    added_at: str | None = Field(default=None, serialization_alias="addedAt")
    pinned: bool = False
    coming_soon: bool = Field(default=False, serialization_alias="comingSoon")
    video_url: str | None = Field(default=None, serialization_alias="videoUrl")
    target_language: str | None = Field(default=None, serialization_alias="targetLanguage")
    video: LessonVideoResponse | None = None
    cues: list[LessonCueResponse] | None = None
    gaps: list[LessonGapResponse] | None = None


class MediaFileResponse(BaseModel):
    """Video metadata returned by the content API."""

    name: str
    size_bytes: int = Field(ge=0)
    content_type: str
    checksum_sha256: str = Field(min_length=64, max_length=64)
