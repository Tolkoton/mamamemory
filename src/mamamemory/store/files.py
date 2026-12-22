"""Бакет файлів у Cloud Storage: оригінал фото чи файла — об'єкт `{sub}/{material_id}` без розширення.

Джерело: docs/architecture.md — 2.2 «Сховище», 3.1 (рядок «бакет», «Ідентифікатори» — повна `gs_uri`), 4.5 (крок 3),
4.7 (крок 2), 6.2, розділ 8 рядки 02 і 04; docs/essence.md урок 45 (явні credentials), E-60 (чужий файл не
відкривається й не видає свого існування); docs/journeys/J-3-pokazaty-dokument.md; старий код (гілка
`backup/before-rewrite-2026-12-17`): `integrations/files.py` — `Files.put`, `Files.get`, `_segment`.

Той самий `material_id` перезаписує той самий об'єкт (повтор без дубля). Не робить: видалення.
"""

import functools
import importlib
from typing import Any

import google.auth
from google.api_core import exceptions as api_exceptions

from mamamemory.base import config

storage: Any = importlib.import_module("google.cloud.storage")
"""`google-cloud-storage` без позначки `py.typed`: mypy його не читає, тому модуль — `Any`."""

NOT_FOUND = "файла немає"
"""Одна відмова на неіснуючий, чужий і неприйнятний id: з неї не видно, чи файл існує (E-60)."""


@functools.cache
def storage_client() -> Any:
    """Єдине місце, де створюється клієнт Cloud Storage: явні `project=` і `credentials=` (урок 45)."""
    settings = config.load()
    credentials, _ = google.auth.default()
    return storage.Client(project=settings.gcp_project, credentials=credentials)


def bucket_location() -> str | None:
    """Місце бакета `FILES_BUCKET` (як його називає Cloud Storage); бакета немає — None."""
    bucket = storage_client().lookup_bucket(config.load().files_bucket)
    if bucket is None:
        return None
    location: str = bucket.location
    return location


def _segment(value: str) -> str:
    """Ті самі правила, що в `store/account.py`: не порожнє, без `/`, не `.` чи `..`."""
    if value in ("", ".", "..") or "/" in value:
        raise ValueError(f"неприйнятний сегмент шляху: {value!r}")
    return value


def object_name(sub: str, material_id: str) -> str:
    """Назва об'єкта `{sub}/{material_id}` — без розширення (3.1)."""
    return f"{_segment(sub)}/{_segment(material_id)}"


def put(sub: str, material_id: str, data: bytes, mime: str) -> str:
    """Записати оригінал з `Content-Type` = `mime`; повертає повну `gs://БАКЕТ/{sub}/{material_id}`."""
    settings = config.load()
    name = object_name(sub, material_id)
    blob = storage_client().bucket(settings.files_bucket).blob(name)
    blob.upload_from_string(data, content_type=mime, timeout=settings.call_timeout_s)
    return f"gs://{settings.files_bucket}/{name}"


def open_own(sub: str, material_id: str) -> tuple[bytes, str]:
    """Байти й `Content-Type` лише з `{sub}/{material_id}`. Неіснуючий, чужий чи неприйнятний id —
    `FileNotFoundError(NOT_FOUND)`, та сама для всіх трьох."""
    settings = config.load()
    try:
        name = object_name(sub, material_id)
    except ValueError:
        raise FileNotFoundError(NOT_FOUND) from None
    bucket = storage_client().bucket(settings.files_bucket)
    try:
        blob = bucket.get_blob(name, timeout=settings.call_timeout_s)
        if blob is None:
            raise FileNotFoundError(NOT_FOUND)
        data = blob.download_as_bytes(timeout=settings.call_timeout_s)
    except api_exceptions.NotFound:
        raise FileNotFoundError(NOT_FOUND) from None
    content_type: str = blob.content_type or "application/octet-stream"
    return bytes(data), content_type
