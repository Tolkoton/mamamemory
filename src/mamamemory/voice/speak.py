"""Озвучення: текст → частини до `PART_CHARS` знаків → звук частини за номером (OGG Opus) з Cloud Text-to-Speech.

Джерело: docs/architecture.md — 2.10 «Голос» (endpoint `eu-texttospeech.googleapis.com`, `gemini-2.5-flash-tts`,
`uk-UA`, Charon, OGG_OPUS; частини ≤ 100 знаків — довший текст сервіс не встигає; межі довжини немає),
«Спільні домовленості» («Налаштування», «Збій для мами»), 4.7 крок 4; docs/essence.md — E-68, E-69, урок 37;
«Суть має бути вся, скільки б знаків вона не мала» [власник, 2026-11-12]; «Голос та Харона.» [власник, 2026-11-27].
Основа — `parts`, `_sentences`, `_units`, `_pack`, `Speaker.say`, `PART_CHARS` у `src/mamamemory/integrations/tts.py`
гілки `backup/before-rewrite-2026-12-17`.

Не робить: звук ніде не зберігається; автоозвучення, кешування й вибору голосу немає; межі довжини тексту немає.
"""

import functools
import re
from datetime import UTC, datetime

from google.api_core import exceptions as api_exceptions
from google.api_core.client_options import ClientOptions
from google.auth import exceptions as auth_exceptions
from google.cloud import texttospeech

from mamamemory.base import config
from mamamemory.base.errors import GoogleFailed, TooSlow

PART_CHARS = 100
LANGUAGE = "uk-UA"
SENTENCE_SPLIT = re.compile(r"(?<=[.!?…])\s+|\s*\n\s*")


class BadPart(ValueError):
    """Порожній текст або номера `part` серед частин немає."""


def parts(text: str) -> list[str]:
    """Частини всього тексту без обрізання: речення жадібно в частини ≤ `PART_CHARS`."""
    units = [unit for sentence in _sentences(text.strip()) for unit in _units(sentence)]
    return _pack(units)


def _sentences(text: str) -> list[str]:
    return [sentence for sentence in (s.strip() for s in SENTENCE_SPLIT.split(text)) if sentence]


def _units(sentence: str) -> list[str]:
    """Речення ≤ `PART_CHARS` — саме; довше — його слова, а слово довше — шматки по `PART_CHARS`."""
    if len(sentence) <= PART_CHARS:
        return [sentence]
    return [word[i : i + PART_CHARS] for word in sentence.split() for i in range(0, len(word), PART_CHARS)]


def _pack(units: list[str]) -> list[str]:
    """Жадібно: сусідні шматки через пробіл в одну частину, поки вона не довша за `PART_CHARS`."""
    packed: list[str] = []
    for unit in units:
        if packed and len(packed[-1]) + 1 + len(unit) <= PART_CHARS:
            packed[-1] = f"{packed[-1]} {unit}"
        else:
            packed.append(unit)
    return packed


@functools.cache
def client() -> texttospeech.TextToSpeechClient:
    """Один клієнт на процес, endpoint — `TTS_ENDPOINT` налаштувань (лише ЄС, його тримає `config.load`)."""
    settings = config.load()
    return texttospeech.TextToSpeechClient(client_options=ClientOptions(api_endpoint=settings.tts_endpoint))


def speak(text: str, part: int, deadline: datetime) -> tuple[bytes, int]:
    """Звук частини `part` (з 0) тексту `text` і кількість частин. Порожній текст чи номера немає — `BadPart`;
    дедлайн минув — `TooSlow` без виклику; збій сервісу — `GoogleFailed` (лише вид)."""
    found = parts(text)
    if not 0 <= part < len(found):
        raise BadPart(part)
    settings = config.load()
    left = (deadline - datetime.now(UTC)).total_seconds()
    if left <= 0:
        raise TooSlow("speak: час вийшов")
    try:
        response = client().synthesize_speech(
            input=texttospeech.SynthesisInput(text=found[part]),
            voice=texttospeech.VoiceSelectionParams(
                language_code=LANGUAGE, name=settings.voice, model_name=config.MODEL_SPEAK
            ),
            audio_config=texttospeech.AudioConfig(audio_encoding=texttospeech.AudioEncoding.OGG_OPUS),
            timeout=min(settings.call_timeout_s, left),
        )
    except (api_exceptions.GoogleAPICallError, api_exceptions.RetryError, auth_exceptions.GoogleAuthError) as error:
        raise GoogleFailed(f"speak: {type(error).__name__}") from error
    return bytes(response.audio_content), len(found)
