"""Upload and stream lesson videos stored in PostgreSQL."""

from hashlib import sha256
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, File, Query, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from ...infrastructure.auth.deps import CurrentSuperUserDep
from ...infrastructure.dependencies import AsyncSessionDep
from ...infrastructure.http_exceptions import HTTPException
from ...modules.content.models import Lesson, LessonContent, MediaVideo
from ...wiring.settings import settings
from .schemas import LessonCueResponse, LessonGapResponse, LessonResponse, LessonVideoResponse, MediaFileResponse

router = APIRouter(tags=["Content"])

VideoName = Annotated[
    str,
    Query(
        min_length=5,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{4,127}$",
        description="Stable video object name, including extension",
    ),
]

_ALLOWED_EXTENSIONS = frozenset({".mp4", ".m4v", ".mov", ".webm"})
_CHUNK_SIZE = 1024 * 1024
_MAX_OPEN_ENDED_RANGE_BYTES = 2 * 1024 * 1024


def _content_type(name: str, submitted: str | None = None) -> str:
    if submitted and submitted.startswith("video/"):
        return submitted
    extension = Path(name).suffix.lower()
    return {
        ".mp4": "video/mp4",
        ".m4v": "video/mp4",
        ".mov": "video/quicktime",
        ".webm": "video/webm",
    }.get(extension, "application/octet-stream")


def _validate_name(name: str) -> None:
    if Path(name).suffix.lower() not in _ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Unsupported video format.")


def _response(video: MediaVideo) -> MediaFileResponse:
    return MediaFileResponse(
        name=video.name,
        size_bytes=video.size_bytes,
        content_type=video.content_type,
        checksum_sha256=video.checksum_sha256,
    )


def _lesson_response(lesson: Lesson, content: LessonContent | None = None) -> LessonResponse:
    """Map the normalized database row to the frontend's catalog contract."""
    response = LessonResponse(
        id=lesson.slug,
        title={"es": lesson.title_es, "en": lesson.title_en, "uk": lesson.title_uk},
        description={"es": lesson.description_es, "en": lesson.description_en, "uk": lesson.description_uk},
        level=lesson.level,
        duration_seconds=lesson.duration_seconds,
        cover=lesson.cover_path,
        added_at=lesson.added_at.isoformat() if lesson.added_at else None,
        pinned=lesson.pinned,
        coming_soon=lesson.coming_soon,
        video_url=f"/api/v1/content/videos/{quote(lesson.video_name)}" if lesson.video_name else None,
    )
    if content is None:
        return response

    payload = content.payload
    response.target_language = str(payload.get("targetLanguage", "es"))
    response.video = LessonVideoResponse(
        type="file",
        src=response.video_url or str(payload.get("video", {}).get("src", "")),
    )
    response.cues = [LessonCueResponse.model_validate(cue) for cue in payload.get("cues", [])]
    response.gaps = [LessonGapResponse.model_validate(gap) for gap in payload.get("gaps", [])]
    return response


@router.get(
    "/lessons",
    response_model=list[LessonResponse],
    response_model_exclude_none=True,
    summary="List lessons",
)
async def list_lessons(db: AsyncSessionDep) -> list[LessonResponse]:
    """Return the lesson catalog in the same shape the mobile frontend already consumes."""
    lessons = (
        (await db.execute(select(Lesson).order_by(Lesson.pinned.desc(), Lesson.added_at.desc(), Lesson.slug.asc())))
        .scalars()
        .all()
    )
    return [_lesson_response(lesson) for lesson in lessons]


@router.get(
    "/lessons/{lesson_id}",
    response_model=LessonResponse,
    response_model_exclude_none=True,
    summary="Get a lesson",
)
async def get_lesson(lesson_id: str, db: AsyncSessionDep) -> LessonResponse:
    """Return the lesson card and, when imported, its complete JSON content."""
    lesson = await db.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(status_code=404, detail="Lesson not found.")
    content = await db.get(LessonContent, lesson_id)
    return _lesson_response(lesson, content)


@router.get("/videos", response_model=list[MediaFileResponse], summary="List stored videos")
async def list_videos(_: CurrentSuperUserDep, db: AsyncSessionDep) -> list[MediaFileResponse]:
    """List video metadata; the binary payload is never included in this response."""
    videos = (await db.execute(select(MediaVideo).order_by(MediaVideo.created_at, MediaVideo.id))).scalars().all()
    return [_response(video) for video in videos]


@router.post("/videos", response_model=MediaFileResponse, status_code=status.HTTP_201_CREATED, summary="Upload a video")
async def upload_video(
    _: CurrentSuperUserDep,
    db: AsyncSessionDep,
    video: Annotated[UploadFile, File(description="MP4, M4V, MOV or WebM lesson video")],
    name: VideoName,
    replace: Annotated[bool, Query(description="Replace an existing object with the same name")] = False,
) -> MediaFileResponse:
    """Read a bounded upload and commit it as one PostgreSQL BYTEA value."""
    _validate_name(name)
    submitted_content_type = video.content_type
    if submitted_content_type and not submitted_content_type.startswith("video/"):
        raise HTTPException(status_code=415, detail="Upload must be a video file.")

    payload = bytearray()
    try:
        while chunk := await video.read(_CHUNK_SIZE):
            payload.extend(chunk)
            if len(payload) > settings.MEDIA_MAX_FILE_BYTES:
                raise HTTPException(status_code=413, detail="Video file is too large.")
    finally:
        await video.close()

    content = bytes(payload)
    content_type = _content_type(name, submitted_content_type)
    existing = await db.scalar(select(MediaVideo).where(MediaVideo.name == name))
    if existing is not None:
        if not replace:
            raise HTTPException(status_code=409, detail="A video with this name already exists.")
        existing.content_type = content_type
        existing.size_bytes = len(content)
        existing.checksum_sha256 = sha256(content).hexdigest()
        existing.content = content
        await db.commit()
        await db.refresh(existing)
        return _response(existing)

    stored = MediaVideo(
        name=name,
        content_type=content_type,
        size_bytes=len(content),
        checksum_sha256=sha256(content).hexdigest(),
        content=content,
    )
    db.add(stored)
    try:
        await db.commit()
    except IntegrityError as error:
        await db.rollback()
        raise HTTPException(status_code=409, detail="A video with this name already exists.") from error
    await db.refresh(stored)
    return _response(stored)


@router.get("/videos/{name}", response_model=None, summary="Stream a video")
async def stream_video(name: str, request: Request, db: AsyncSessionDep) -> Response:
    """Serve a DB-backed video without loading its whole BYTEA into application memory."""
    _validate_name(name)
    metadata = await db.execute(
        select(
            MediaVideo.name,
            MediaVideo.content_type,
            MediaVideo.size_bytes,
            MediaVideo.checksum_sha256,
        ).where(MediaVideo.name == name)
    )
    video = metadata.one_or_none()
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found.")

    range_header = request.headers.get("range")
    start, end = _requested_range(range_header, video.size_bytes)
    body = await db.scalar(
        select(func.substring(MediaVideo.content, start + 1, end - start + 1)).where(MediaVideo.name == name)
    )
    if body is None:
        raise HTTPException(status_code=404, detail="Video not found.")

    # The dependency closes the session after the handler returns as a safety net. Close
    # it here as well so the connection is returned before Starlette sends the body.
    await db.close()
    body = bytes(body)
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(len(body)),
        "Content-Disposition": f'inline; filename="{video.name}"',
        "ETag": f'"{video.checksum_sha256}"',
    }
    if range_header is not None:
        headers["Content-Range"] = f"bytes {start}-{end}/{video.size_bytes}"
        return Response(
            content=body,
            status_code=status.HTTP_206_PARTIAL_CONTENT,
            media_type=video.content_type,
            headers=headers,
        )
    return Response(content=body, media_type=video.content_type, headers=headers)


@router.delete("/videos/{name}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a video")
async def delete_video(name: str, _: CurrentSuperUserDep, db: AsyncSessionDep) -> None:
    _validate_name(name)
    result = await db.execute(delete(MediaVideo).where(MediaVideo.name == name))
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Video not found.")
    await db.commit()


def _requested_range(value: str | None, size: int) -> tuple[int, int]:
    """Parse one ``bytes=start-end`` range; malformed or multi-range requests are refused."""
    if size <= 0:
        raise HTTPException(status_code=416, detail="Video has no content.", headers={"Content-Range": "bytes */0"})
    if not value:
        return 0, size - 1
    if not value.startswith("bytes=") or "," in value:
        raise HTTPException(status_code=416, detail="Invalid byte range.", headers={"Content-Range": f"bytes */{size}"})
    raw_start, raw_end = value.removeprefix("bytes=").split("-", 1)
    try:
        if raw_start == "":
            suffix = int(raw_end)
            if suffix <= 0:
                raise ValueError
            return max(0, size - suffix), size - 1
        start = int(raw_start)
        end = int(raw_end) if raw_end else min(size - 1, start + _MAX_OPEN_ENDED_RANGE_BYTES - 1)
    except ValueError as error:
        raise HTTPException(
            status_code=416,
            detail="Invalid byte range.",
            headers={"Content-Range": f"bytes */{size}"},
        ) from error
    if start < 0 or start >= size or end < start:
        raise HTTPException(status_code=416, detail="Invalid byte range.", headers={"Content-Range": f"bytes */{size}"})
    return start, min(end, size - 1)
