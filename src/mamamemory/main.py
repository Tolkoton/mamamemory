"""Точка входу Cloud Run: збирає справжні залежності з середовища (`uvicorn mamamemory.main:app`)."""

import os
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from google import genai
from google.auth.transport.requests import AuthorizedSession
from google.cloud import firestore, texttospeech
from google.cloud.storage import Client as StorageClient
from google.genai import types

from mamamemory import walker
from mamamemory.access import Session
from mamamemory.config import Config, load_config
from mamamemory.http.app import create_app
from mamamemory.integrations.ai import AI
from mamamemory.integrations.files import Files
from mamamemory.integrations.google_auth import GoogleAuth
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.integrations.store import FirestoreStore
from mamamemory.integrations.tts import Speaker


def _now() -> datetime:
    return datetime.now(UTC)


def _genai_client(config: Config) -> Any:
    """Клієнт Gemini з межею `CALL_TIMEOUT_S` на виклик (мс): модель, що мовчить, не тримає запит."""
    return genai.Client(
        vertexai=True,
        project=config.gcp_project,
        location=config.vertex_location,
        http_options=types.HttpOptions(timeout=config.call_timeout_s * 1000),
    )


def _calendar(config: Config) -> Any:
    """Календар запиту: дедлайн ланцюжка `REQUEST_TIMEOUT_S − 2 × CALL_TIMEOUT_S` від початку запиту (M2)."""

    emulator: list[walker.MemoryGoogle] = []

    def build(session: Session, started: datetime) -> GoogleWork:
        deadline = started + timedelta(seconds=config.request_timeout_s - 2 * config.call_timeout_s)
        if config.walker_token and session.account_id == walker.WALKER_ACCOUNT:
            # Емулятор у пам'яті не зависає — його годинник стоїть на початку запиту.
            return GoogleWork(_walker_google(emulator, started), call_timeout_s=config.call_timeout_s,
                              deadline=deadline, now=lambda: started)  # fmt: skip
        authorized = AuthorizedSession(session.google_credentials())
        return GoogleWork(authorized, call_timeout_s=config.call_timeout_s, deadline=deadline, now=_now)

    return build


def _walker_google(emulator: list[walker.MemoryGoogle], started: datetime) -> walker.MemoryGoogle:
    """Один емулятор Google на процес для `walker` (walker-mode); новий день у зоні — засів наново."""
    if not emulator or emulator[0].day != started.astimezone(ZoneInfo(emulator[0].zone)).date():
        emulator[:] = [walker.journey_data(walker.seeded(started))]
    return emulator[0]


config = load_config(os.environ)
app = create_app(
    config,
    FirestoreStore(config.gcp_project, config.firestore_database, firestore.Client),
    GoogleAuth(config),
    _now,
    ai=AI(lambda: _genai_client(config), config),
    calendar=_calendar(config),
    files=Files(
        lambda: StorageClient(project=config.gcp_project),
        config.files_bucket,
        call_timeout_s=config.call_timeout_s,
    ),
    speaker=Speaker(
        lambda **options: texttospeech.TextToSpeechClient(**options),
        endpoint=config.tts_endpoint,
        call_timeout_s=config.call_timeout_s,
    ),
)
