"""Import complete lesson JSON files into the backend lesson catalog."""

import argparse
import asyncio
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

backend_dir = Path(__file__).parent.parent
sys.path.append(str(backend_dir))

from src.infrastructure.database.initialize import close_database  # noqa: E402
from src.infrastructure.database.registry import import_models  # noqa: E402
from src.infrastructure.database.session import local_session  # noqa: E402
from src.modules.content.models import Lesson, LessonContent  # noqa: E402


def _localized(value: Any, field: str, lesson_id: str) -> dict[str, str]:
    if not isinstance(value, dict) or not all(isinstance(value.get(key), str) for key in ("es", "en", "uk")):
        raise ValueError(f"{lesson_id}: {field} must contain es, en and uk strings")
    return {key: value[key] for key in ("es", "en", "uk")}


def _payload(path: Path) -> tuple[str, dict[str, Any], dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    lesson_id = payload.get("id")
    if not isinstance(lesson_id, str) or not lesson_id:
        raise ValueError(f"{path.name}: id is required")
    title = _localized(payload.get("title"), "title", lesson_id)
    description = _localized(payload.get("description"), "description", lesson_id)
    if payload.get("targetLanguage") != "es":
        raise ValueError(f"{lesson_id}: only targetLanguage=es is currently supported")
    if not isinstance(payload.get("cues"), list) or not isinstance(payload.get("gaps"), list):
        raise ValueError(f"{lesson_id}: cues and gaps must be arrays")
    if not isinstance(payload.get("video"), dict):
        raise ValueError(f"{lesson_id}: video must be an object")
    card = {
        "slug": lesson_id,
        "title_es": title["es"],
        "title_en": title["en"],
        "title_uk": title["uk"],
        "description_es": description["es"],
        "description_en": description["en"],
        "description_uk": description["uk"],
        "level": str(payload.get("level", "A2")),
        "duration_seconds": int(payload.get("durationSec", 0)),
        "cover_path": payload.get("cover"),
        "added_at": date.today(),
        "pinned": False,
        "coming_soon": False,
        "video_name": f"{lesson_id}.mp4",
    }
    return lesson_id, card, payload


async def import_directory(directory: Path) -> tuple[int, int]:
    import_models()
    created = 0
    updated = 0
    now = datetime.now(UTC)
    async with local_session() as db:
        for path in sorted(directory.glob("spanish-clip-*.json")):
            lesson_id, card, payload = _payload(path)
            lesson = await db.get(Lesson, lesson_id)
            if lesson is None:
                db.add(Lesson(**card))
                created += 1
            else:
                for field, value in card.items():
                    setattr(lesson, field, value)
                updated += 1
            content = await db.get(LessonContent, lesson_id)
            if content is None:
                db.add(LessonContent(lesson_id=lesson_id, payload=payload))
            else:
                content.payload = payload
                content.updated_at = now
        await db.commit()
    return created, updated


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        created, updated = await import_directory(args.directory)
    finally:
        await close_database()
    print(f"Imported lesson content: {created} created, {updated} updated")


if __name__ == "__main__":
    asyncio.run(main())
