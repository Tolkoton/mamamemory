"""Розпізнавання: запис webm чи ogg opus до `MAX_BYTES` → текст моделлю розпізнавання через `models/gemini.py`.

Джерело: docs/architecture.md — 2.10 «Голос» (webm чи ogg opus, ≤ 6 MB; тишу відрізняє від збою — 400 «нічого не
почуто»; `gemini-3.8-flash` `low` через Моделі; підказка — основа `_speech_prompt`), 2.4 («звук ≤ 6 MB вбудовано»),
«Спільні домовленості» («Збій для мами»), 4.9 п. 5; docs/essence.md — E-11, урок 35. Основа — `speech`,
`_speech_prompt`, `_audio_type`, `ALLOWED_AUDIO` у `src/mamamemory/integrations/ai.py`, `_body_up_to`, `_not_heard`
у `src/mamamemory/http/app.py` гілки `backup/before-rewrite-2026-12-17`; межа — `max_audio_bytes` старого
`config.py`.

Не робить: звук ніде не зберігається; мови з профілю не читає — мова `uk` стала.
"""

from datetime import datetime

from mamamemory.base.errors import BadFile
from mamamemory.models import gemini

ALLOWED_AUDIO = ("audio/webm", "audio/ogg")
MAX_BYTES = 6 * 1024 * 1024
"""Межа запису (2.4, 2.10: «≤ 6 MB»; `max_audio_bytes` старого `config.py`)."""
LANGUAGE = "uk"
NOT_HEARD = "not_heard"
"""Причина `BadFile` для всього, що не почуто: тип, порожній, понад межу, порожня відповідь моделі (`_not_heard`)."""


def _speech_prompt(language: str) -> str:
    # дослівно `_speech_prompt` старого `integrations/ai.py`
    return (
        f"Перепиши дослівно, що сказано в записі. Мова — {language}; імена людей, назви ліків "
        "і медичні терміни можуть бути німецькими — пиши їх так, як їх пишуть. Лише текст, без коментарів."
    )


def accepted(audio: bytes, mime: str) -> str:
    """Тип запису без параметрів (`;codecs=opus` зрізано), якщо його можна слухати; інший тип, порожній запис чи
    понад `MAX_BYTES` — `BadFile("not_heard")`. Це єдина перевірка перед моделлю."""
    kind = mime.split(";", 1)[0].strip().lower()
    if kind not in ALLOWED_AUDIO or not audio or len(audio) > MAX_BYTES:
        raise BadFile(NOT_HEARD)
    return kind


def hear(audio: bytes, mime: str, deadline: datetime) -> str:
    """Розпізнаний текст запису `audio` типу `mime`; не той запис (`accepted`) — `BadFile("not_heard")` без виклику
    моделі; модель нічого не почула — теж `BadFile("not_heard")`; збій моделі — `ModelFailed` з Моделей."""
    kind = accepted(audio, mime)
    text = gemini.transcribe(audio, kind, _speech_prompt(LANGUAGE), deadline)
    if not text:
        raise BadFile(NOT_HEARD)
    return text
