"""Dictionary endpoints: learned words with repetition counters."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from ...infrastructure.auth.deps import CurrentUserDep
from ...infrastructure.dependencies import AsyncSessionDep
from ..progress.models import LearnedWord
from ..progress.schemas import LESSON_ID_PATTERN, LearnedWordsPayload
from .schemas import DictionaryResponse, DictionaryWord

router = APIRouter(prefix="/me/dictionary", tags=["Dictionary"])


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _word(row: LearnedWord) -> DictionaryWord:
    return DictionaryWord.model_validate(
        {
            "lessonId": row.lesson_id,
            "gapId": row.gap_id,
            "learnedAt": _utc(row.learned_at),
            "lastPracticedAt": _utc(row.last_practiced_at or row.learned_at),
            "practiceCount": row.practice_count,
        }
    )


async def _dictionary(db: AsyncSessionDep, user_id: int, lesson_id: str | None = None) -> DictionaryResponse:
    query = select(LearnedWord).where(LearnedWord.account_id == user_id)
    if lesson_id is not None:
        query = query.where(LearnedWord.lesson_id == lesson_id)
    rows = list((await db.execute(query)).scalars().all())
    items = sorted(
        (_word(row) for row in rows),
        key=lambda word: (word.last_practiced_at, word.lesson_id, word.gap_id),
        reverse=True,
    )
    return DictionaryResponse.model_validate(
        {
            "items": items,
            "total": len(items),
            "updatedAt": items[0].last_practiced_at if items else None,
        }
    )


@router.get("", response_model=DictionaryResponse, summary="Get my dictionary")
async def get_dictionary(
    current_user: CurrentUserDep,
    db: AsyncSessionDep,
    lesson_id: Annotated[
        str | None,
        Query(alias="lessonId", pattern=LESSON_ID_PATTERN, description="Only words of this lesson"),
    ] = None,
) -> DictionaryResponse:
    return await _dictionary(db, int(current_user["id"]), lesson_id)


@router.post("/practice", response_model=DictionaryResponse, summary="Record a repetition of learned words")
async def practice_words(
    payload: LearnedWordsPayload,
    current_user: CurrentUserDep,
    db: AsyncSessionDep,
) -> DictionaryResponse:
    user_id = int(current_user["id"])
    rows = {
        (row.lesson_id, row.gap_id): row
        for row in (await db.execute(select(LearnedWord).where(LearnedWord.account_id == user_id))).scalars().all()
    }
    now = datetime.now(UTC)
    for key in dict.fromkeys((item.lesson_id, item.gap_id) for item in payload.items):
        row = rows.get(key)
        if row is None:
            db.add(
                LearnedWord(
                    account_id=user_id,
                    lesson_id=key[0],
                    gap_id=key[1],
                    learned_at=now,
                    last_practiced_at=now,
                )
            )
        else:
            row.practice_count += 1
            row.last_practiced_at = now
    await db.commit()
    return await _dictionary(db, user_id)
