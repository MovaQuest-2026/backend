"""Dictionary behavior without external services."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from src.infrastructure.database.registry import import_models
from src.infrastructure.database.session import Base, DatabaseSession
from src.modules.dictionary.routes import get_dictionary, practice_words
from src.modules.progress.routes import mark_words_learned
from src.modules.progress.schemas import LearnedWordItem, LearnedWordsPayload

pytestmark = pytest.mark.asyncio


@pytest.fixture
def dictionary_db():
    import_models()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = DatabaseSession(Session(engine))
    yield session
    session._session.close()
    engine.dispose()


def _payload(*pairs: tuple[str, str]) -> LearnedWordsPayload:
    return LearnedWordsPayload(items=[LearnedWordItem(lesson_id=lesson, gap_id=gap) for lesson, gap in pairs])


async def test_empty_dictionary_has_no_update_date(dictionary_db: DatabaseSession):
    result = await get_dictionary({"id": 1}, dictionary_db)
    assert result.items == []
    assert result.total == 0
    assert result.updated_at is None


async def test_learning_a_word_starts_the_counter_and_repeat_does_not_inflate_it(dictionary_db: DatabaseSession):
    await mark_words_learned(_payload(("hola", "cafe")), {"id": 1}, dictionary_db)
    await mark_words_learned(_payload(("hola", "cafe")), {"id": 1}, dictionary_db)

    result = await get_dictionary({"id": 1}, dictionary_db)
    assert [(w.lesson_id, w.gap_id, w.practice_count) for w in result.items] == [("hola", "cafe", 1)]
    assert result.items[0].last_practiced_at == result.items[0].learned_at
    assert result.updated_at == result.items[0].last_practiced_at


async def test_practice_counts_repetitions_and_moves_the_last_practice_date(dictionary_db: DatabaseSession):
    await mark_words_learned(_payload(("hola", "cafe")), {"id": 1}, dictionary_db)
    first = (await get_dictionary({"id": 1}, dictionary_db)).items[0]

    result = await practice_words(_payload(("hola", "cafe"), ("hola", "cafe")), {"id": 1}, dictionary_db)
    word = result.items[0]
    assert word.practice_count == 2
    assert word.learned_at == first.learned_at
    assert word.last_practiced_at >= first.last_practiced_at
    assert result.updated_at == word.last_practiced_at


async def test_practice_creates_a_missing_word_and_orders_by_last_practice(dictionary_db: DatabaseSession):
    await mark_words_learned(_payload(("hola", "cafe"), ("hola", "agua")), {"id": 1}, dictionary_db)
    await practice_words(_payload(("hola", "agua")), {"id": 1}, dictionary_db)
    result = await practice_words(_payload(("adios", "nuevo")), {"id": 1}, dictionary_db)

    assert [(w.lesson_id, w.gap_id, w.practice_count) for w in result.items] == [
        ("adios", "nuevo", 1),
        ("hola", "agua", 2),
        ("hola", "cafe", 1),
    ]
    assert result.total == 3


async def test_dictionary_is_scoped_to_account_and_lesson(dictionary_db: DatabaseSession):
    await mark_words_learned(_payload(("hola", "cafe"), ("adios", "agua")), {"id": 1}, dictionary_db)
    await mark_words_learned(_payload(("hola", "otro")), {"id": 2}, dictionary_db)

    mine = await get_dictionary({"id": 1}, dictionary_db, "hola")
    assert [(w.lesson_id, w.gap_id) for w in mine.items] == [("hola", "cafe")]
    assert (await get_dictionary({"id": 2}, dictionary_db)).total == 1
