"""Налаштування продукту — лише зі змінних середовища, з відмовою стартувати поза Європою чи на чужій базі.

Джерело: docs/architecture.md — 2.1 «Основа», «Спільні домовленості» («Налаштування»), 3.5, 6.2; docs/goals.md C1;
docs/adr/0004; назви змінних і перевірка регіонів — `load_config` і `_check_regions` старого `config.py`
(гілка `backup/before-rewrite-2026-12-17`).

Не робить: не ходить у Secret Manager — секрети приходять змінними середовища (у Cloud Run їх ставить сервіс,
поза ним — Пульт); гілки «поза Cloud Run» тут немає.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass

EU_VERTEX_LOCATION = "eu"
EU_TTS_ENDPOINT = "eu-texttospeech.googleapis.com"
PROD_DATABASE = "mamamemory"
PROD_SERVICE = "mamamemory"
"""Назва сервісу Cloud Run продукції: лише в ньому (`K_SERVICE`) відкриваються продукційна база й бакет."""

DEFAULT_MODEL_TALK = "gemini-4-hydrogen"
DEFAULT_MODEL_HEAR = "gemini-3.8-flash"
DEFAULT_MODEL_READ = "gemini-3.5-flash-lite"
DEFAULT_VOICE = "Charon"
"""Голос озвучення: «Голос та Харона.» [власник, 2026-11-27]; необов'язковий `VOICE` перекриває."""
MODEL_SPEAK = "gemini-2.5-flash-tts"
"""Модель озвучення (docs/architecture.md 2.10; `MODEL` старого `integrations/tts.py`)."""
TALK_KEEP_DAYS = 30
"""Скільки днів після ходу лежать розмова й хід (`expire_at` під TTL): число агента — власник днів не називав
(docs/architecture.md 3.2, 9.3 Є-6); легко змінити."""
PLANNING_DAYS = (0, 1, 2, 3, 4, 5, 6)
PLANNING_START_LOCAL = "08:00"
PLANNING_END_LOCAL = "21:00"
"""Межі дня для «сплануй тиждень», коли документа `planning/limits` немає: усі дні (0 — понеділок), 08:00–21:00 —
технічне значення (docs/architecture.md 3.1, 4.3 крок 4, 9.3 Є-16 закрито; це ж значення вже лежить у мами й
власника); ніхто про нього не питає."""
LOCAL_REVISION = "local"
"""Ревізія поза Cloud Run: `K_REVISION` ставить лише Cloud Run."""

_REQUIRED = (
    "GCP_PROJECT",
    "FIRESTORE_DATABASE",
    "REGION",
    "VERTEX_LOCATION",
    "TTS_ENDPOINT",
    "OAUTH_CLIENT_ID",
    "BASE_URL",
    "SESSION_MAX_AGE_S",
    "LOGIN_MAX_AGE_S",
    "REQUEST_TIMEOUT_S",
    "CALL_TIMEOUT_S",
)


class ConfigRefused(ValueError):
    """Налаштування не прийнято; у тексті — причина (назва змінної і що з нею не так), без значень секретів."""


@dataclass(frozen=True)
class Settings:
    gcp_project: str
    firestore_database: str
    files_bucket: str
    region: str
    vertex_location: str
    tts_endpoint: str
    oauth_client_id: str
    base_url: str
    session_max_age_s: int
    login_max_age_s: int
    request_timeout_s: int
    call_timeout_s: int
    model_talk: str
    model_hear: str
    model_read: str
    voice: str
    revision: str


def prod_bucket(gcp_project: str) -> str:
    """Назва продукційного бакета файлів; вона ж — типова для `FILES_BUCKET`."""
    return f"{gcp_project}-mamamemory-files"


def load(environ: Mapping[str, str] = os.environ) -> Settings:
    """Читає Settings із середовища; поза Європою, без назви бази чи з продукційними назвами поза сервісом
    `mamamemory` — ConfigRefused з причиною."""
    missing = [name for name in _REQUIRED if name not in environ]
    if missing:
        raise ConfigRefused(f"немає обов'язкових змінних: {', '.join(missing)}")
    gcp_project = environ["GCP_PROJECT"]
    settings = Settings(
        gcp_project=gcp_project,
        firestore_database=environ["FIRESTORE_DATABASE"],
        files_bucket=environ.get("FILES_BUCKET") or prod_bucket(gcp_project),
        region=environ["REGION"],
        vertex_location=environ["VERTEX_LOCATION"],
        tts_endpoint=environ["TTS_ENDPOINT"],
        oauth_client_id=environ["OAUTH_CLIENT_ID"],
        base_url=environ["BASE_URL"].rstrip("/"),
        session_max_age_s=_seconds(environ, "SESSION_MAX_AGE_S"),
        login_max_age_s=_seconds(environ, "LOGIN_MAX_AGE_S"),
        request_timeout_s=_seconds(environ, "REQUEST_TIMEOUT_S"),
        call_timeout_s=_seconds(environ, "CALL_TIMEOUT_S"),
        model_talk=environ.get("MODEL_TALK") or DEFAULT_MODEL_TALK,
        model_hear=environ.get("MODEL_HEAR") or DEFAULT_MODEL_HEAR,
        model_read=environ.get("MODEL_READ") or DEFAULT_MODEL_READ,
        voice=environ.get("VOICE") or DEFAULT_VOICE,
        revision=environ.get("K_REVISION") or LOCAL_REVISION,
    )
    _check(settings, environ.get("K_SERVICE", ""))
    return settings


def secret(name: str, environ: Mapping[str, str] = os.environ) -> str:
    """Значення секрету зі змінної середовища байт у байт, без `strip`; немає — ConfigRefused з назвою."""
    value = environ.get(name)
    if not value:
        raise ConfigRefused(f"немає секрету {name}")
    return value


def _seconds(environ: Mapping[str, str], name: str) -> int:
    raw = environ[name]
    try:
        return int(raw)
    except ValueError:
        raise ConfigRefused(f"{name} не ціле число секунд: {raw!r}") from None


def _check(settings: Settings, k_service: str) -> None:
    if not _is_europe(settings.region):
        raise ConfigRefused(f"REGION поза Європою: {settings.region!r}")
    if settings.vertex_location != EU_VERTEX_LOCATION:
        raise ConfigRefused(f"VERTEX_LOCATION має бути {EU_VERTEX_LOCATION!r}: {settings.vertex_location!r}")
    if settings.tts_endpoint != EU_TTS_ENDPOINT:
        raise ConfigRefused(f"TTS_ENDPOINT має бути {EU_TTS_ENDPOINT!r}: {settings.tts_endpoint!r}")
    if settings.firestore_database in ("", "(default)"):
        # у проєкті є база `(default)` у us-central1: клієнт без назви мовчки писав би у США (2.1)
        raise ConfigRefused(f"FIRESTORE_DATABASE без назви: {settings.firestore_database!r}")
    if k_service != PROD_SERVICE:
        if settings.firestore_database == PROD_DATABASE:
            raise ConfigRefused(f"продукційна база {PROD_DATABASE!r} поза сервісом {PROD_SERVICE!r}")
        if settings.files_bucket == prod_bucket(settings.gcp_project):
            raise ConfigRefused(f"продукційний бакет {settings.files_bucket!r} поза сервісом {PROD_SERVICE!r}")


def _is_europe(value: str) -> bool:
    return value.startswith("europe-") and len(value) > len("europe-")
