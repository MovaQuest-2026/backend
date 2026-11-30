"""Transport schemas for the account dictionary."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DictionaryWord(BaseModel):
    """A learned word with how often and when it was last practiced."""

    model_config = ConfigDict(populate_by_name=True)

    lesson_id: str = Field(alias="lessonId")
    gap_id: str = Field(alias="gapId")
    learned_at: datetime = Field(alias="learnedAt")
    last_practiced_at: datetime = Field(alias="lastPracticedAt")
    practice_count: int = Field(alias="practiceCount", ge=1)


class DictionaryResponse(BaseModel):
    """All learned words of the account, most recently practiced first."""

    model_config = ConfigDict(populate_by_name=True)

    items: list[DictionaryWord]
    total: int
    updated_at: datetime | None = Field(alias="updatedAt")
