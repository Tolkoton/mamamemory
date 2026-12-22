"""Бакет файлів у Cloud Storage: поки лише клієнт і місце бакета (для `mm about --ready`).

Джерело: docs/architecture.md — 2.2 «Сховище», 3.1 (рядок «бакет»), 6.2; docs/essence.md урок 45 (явні credentials).
Файли людини (`{sub}/{material_id}`) кладе й відкриває наступна картка про файли.
"""

import functools
import importlib
from typing import Any

import google.auth

from mamamemory.base import config

storage: Any = importlib.import_module("google.cloud.storage")
"""`google-cloud-storage` без позначки `py.typed`: mypy його не читає, тому модуль — `Any`."""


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
