"""Validation tests for the frontend-owned progress contract."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from src.modules.progress.schemas import ActiveLesson, CompletedLesson, Progress


def test_completed_lesson_rejects_correct_above_total():
    with pytest.raises(ValidationError):
        CompletedLesson(outcome="partial", correct=2, total=1, completed_at=datetime.now(UTC))


def test_progress_validates_lesson_and_unicode_gap_ids():
    progress = Progress(
        completed_lessons={},
        learned_words={"hola": ["día"]},
        active_lessons={},
    )

    assert progress.learned_words["hola"] == ["día"]

    with pytest.raises(ValidationError):
        Progress(completed_lessons={}, learned_words={"Hola": ["día"]}, active_lessons={})


def test_active_machine_is_limited_to_32_kibibytes():
    with pytest.raises(ValidationError):
        ActiveLesson(machine={"heard": "x" * (32 * 1024)}, updated_at=datetime.now(UTC))
