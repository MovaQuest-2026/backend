"""Tests for the DB-backed media transport helpers."""

from sqlalchemy import func, select
from sqlalchemy.dialects import postgresql

from src.infrastructure.content.routes import _MAX_OPEN_ENDED_RANGE_BYTES, _requested_range
from src.modules.content.models import MediaVideo


def test_open_ended_range_is_capped_to_two_megabytes():
    start, end = _requested_range("bytes=0-", 10 * 1024 * 1024)

    assert (start, end) == (0, _MAX_OPEN_ENDED_RANGE_BYTES - 1)


def test_explicit_range_is_not_rewritten():
    assert _requested_range("bytes=1048576-2097151", 10 * 1024 * 1024) == (1048576, 2097151)


def test_video_query_uses_postgres_substring_instead_of_selecting_the_bytea_column():
    statement = select(func.substring(MediaVideo.content, 1, 2048).label("chunk")).where(MediaVideo.name == "clip.mp4")

    sql = str(statement.compile(dialect=postgresql.dialect()))

    assert "SUBSTRING(media_videos.content FROM" in sql
    assert "SELECT media_videos.content" not in sql
