"""Generate frontend lesson JSON drafts from timestamped Spanish clip transcripts."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen


TIMESTAMP = re.compile(r"\[(\d+):(\d{2}\.\d{2})\]")
TOKEN = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+")
STOP_WORDS = {
    "a", "al", "algo", "como", "con", "cuando", "de", "del", "el", "en", "es", "esta",
    "este", "la", "las", "lo", "los", "más", "me", "mi", "muy", "no", "nos", "o", "por",
    "que", "se", "si", "su", "sus", "te", "un", "una", "y", "yo",
}
FALLBACK_OPTIONS = ["casa", "tiempo", "amigo", "día", "mundo"]
GROUP_TITLES = {
    "1": ("Conversación política", "Political conversation", "Політична розмова"),
    "2": ("Conversaciones cotidianas", "Everyday conversations", "Повсякденні розмови"),
    "3": ("Escenas familiares", "Family scenes", "Сімейні сцени"),
    "4": ("Conversaciones sobre comida", "Food conversations", "Розмови про їжу"),
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def duration(path: Path) -> int:
    command = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path),
    ]
    try:
        value = float(subprocess.check_output(command, text=True).strip())
        return max(1, round(value))
    except (OSError, ValueError, subprocess.CalledProcessError):
        return 0


def parse_transcript(path: Path, clip_duration: int) -> list[dict[str, object]]:
    raw = re.sub(r"\s+", " ", path.read_text(encoding="utf-8", errors="replace")).strip()
    matches = list(TIMESTAMP.finditer(raw))
    cues: list[dict[str, object]] = []
    texts: list[str] = []
    for index, match in enumerate(matches):
        limit = matches[index + 1].start() if index + 1 < len(matches) else len(raw)
        text = raw[match.end():limit].strip(" ,.;:-")
        if not text:
            continue
        texts.append(text)

    if not texts:
        return cues

    # The clip generator concatenates source fragments. The timestamps in the
    # per-clip txt file belong to the original source video, so they cannot be
    # used directly in the lesson JSON. Rebase cues onto the rendered clip by
    # distributing its measured duration according to transcript length.
    padding = min(0.15 * (len(texts) + 1), max(0.0, clip_duration * 0.2))
    usable = max(0.5, clip_duration - padding)
    weights = [max(1, len(text)) for text in texts]
    total_weight = sum(weights)
    cursor = min(0.1, clip_duration / 10)
    for text, weight in zip(texts, weights, strict=True):
        span = usable * weight / total_weight
        start = cursor
        end = min(float(clip_duration) - 0.05, start + span)
        cues.append({"start": round(start, 2), "end": round(max(start + 0.2, end), 2), "es": text})
        cursor = end
    return cues


class Translator:
    def __init__(self) -> None:
        self.cache: dict[tuple[str, str], str] = {}

    def translate(self, text: str, target: str) -> str:
        key = (target, text)
        if key in self.cache:
            return self.cache[key]
        url = (
            "https://translate.googleapis.com/translate_a/single?client=gtx&sl=es&tl="
            f"{target}&dt=t&q={quote(text)}"
        )
        try:
            with urlopen(url, timeout=20) as response:
                payload = json.loads(response.read().decode("utf-8"))
            translated = "".join(part[0] for part in payload[0] if part and part[0])
        except Exception:
            translated = text
        self.cache[key] = translated or text
        time.sleep(0.04)
        return self.cache[key]


def words_from(text: str) -> list[str]:
    result: list[str] = []
    for token in TOKEN.findall(text.lower()):
        if len(token) >= 4 and token not in STOP_WORDS and token not in result:
            result.append(token)
    return result


def make_gaps(cues: list[dict[str, object]], translator: Translator) -> list[dict[str, object]]:
    candidates: list[str] = []
    for cue in cues:
        for word in words_from(str(cue["es"])):
            if word not in candidates:
                candidates.append(word)
    if not candidates:
        return []
    indexes = list(range(len(cues)))[:3]
    gaps: list[dict[str, object]] = []
    for number, index in enumerate(indexes, start=1):
        cue = cues[index]
        target = next((word for word in words_from(str(cue["es"])) if word in candidates), candidates[0])
        options = [target]
        for candidate in candidates:
            if candidate not in options:
                options.append(candidate)
            if len(options) == 3:
                break
        for fallback in FALLBACK_OPTIONS:
            if len(options) == 3:
                break
            if fallback not in options:
                options.append(fallback)
        context = re.sub(rf"\b{re.escape(target)}\b", "___", str(cue["es"]), count=1, flags=re.IGNORECASE)
        start = float(cue["start"])
        end = float(cue["end"])
        gaps.append(
            {
                "id": target,
                "kind": "quiz",
                "pauseAt": round(max(start + 0.1, end - 0.1), 2),
                "context": context,
                "options": options,
                "answer": target,
                "accept": [],
                "translation": {
                    "en": translator.translate(target, "en"),
                    "uk": translator.translate(target, "uk"),
                },
                "maxAttempts": 3,
            }
        )
    return gaps


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--uploaded", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    args.output.mkdir(parents=True, exist_ok=True)
    uploaded_by_hash = {sha256(path): path.stem for path in args.uploaded.glob("*.mp4")}
    translator = Translator()
    # Reuse translations from a previous run when only cue timing is being
    # corrected; this avoids making the same external translation requests.
    for existing in args.output.glob("spanish-clip-*.json"):
        try:
            previous = json.loads(existing.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for cue in previous.get("cues", []):
            spanish = cue.get("es")
            translated = cue.get("tr", {})
            if spanish and isinstance(translated, dict):
                for language in ("en", "uk"):
                    if translated.get(language):
                        translator.cache[(language, spanish)] = translated[language]
        for gap in previous.get("gaps", []):
            spanish = gap.get("answer")
            translated = gap.get("translation", {})
            if spanish and isinstance(translated, dict):
                for language in ("en", "uk"):
                    if translated.get(language):
                        translator.cache[(language, spanish)] = translated[language]
    generated = 0
    missing: list[str] = []

    for source_video in sorted(args.sources.rglob("*.mp4")):
        uploaded_slug = uploaded_by_hash.get(sha256(source_video))
        if not uploaded_slug:
            continue
        transcript = source_video.with_suffix(".txt")
        if not transcript.exists():
            missing.append(uploaded_slug)
            continue
        clip_duration = duration(source_video)
        cues = parse_transcript(transcript, clip_duration)
        if not cues:
            missing.append(uploaded_slug)
            continue
        group = source_video.parent.name
        title_es, title_en, title_uk = GROUP_TITLES.get(group, ("Clip de español", "Spanish clip", "Іспанський кліп"))
        number = uploaded_slug.rsplit("-", 1)[-1]
        title_es = f"{title_es} {number}"
        title_en = f"{title_en} {number}"
        title_uk = f"{title_uk} {number}"
        for cue in cues:
            text = str(cue["es"])
            cue["tr"] = {"en": translator.translate(text, "en"), "uk": translator.translate(text, "uk")}
        lesson = {
            "id": uploaded_slug,
            "title": {"es": title_es, "en": title_en, "uk": title_uk},
            "description": {
                "es": "Escucha la escena y elige la palabra correcta en las pausas.",
                "en": "Listen to the scene and choose the correct word during the pauses.",
                "uk": "Слухай сцену та обирай правильне слово під час пауз.",
            },
            "targetLanguage": "es",
            "level": "A2",
            "durationSec": clip_duration,
            "cover": f"/clips/{uploaded_slug}/cover.jpg",
            "video": {"type": "file", "src": f"/clips/{uploaded_slug}/video.mp4"},
            "cues": cues,
            "gaps": make_gaps(cues, translator),
        }
        (args.output / f"{uploaded_slug}.json").write_text(
            json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        generated += 1

    (args.output / "_report.json").write_text(
        json.dumps({"generated": generated, "missing_transcripts": missing}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"generated": generated, "missing_transcripts": missing}, ensure_ascii=False))


if __name__ == "__main__":
    main()
