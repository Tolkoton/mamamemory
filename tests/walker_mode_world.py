"""Shared rig of the walker-mode contract tests (`.engine/slices/walker-mode.md`).

Written by the slice tester from the sealed contract and the public signatures only, without the code.
"""

import importlib
import sys
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from types import ModuleType
from typing import Any, cast
from unittest.mock import MagicMock
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from google.cloud import firestore
from google.oauth2.credentials import Credentials

from mamamemory import access, walker
from mamamemory.access import Session
from mamamemory.config import SCOPES, Config
from mamamemory.http.app import create_app
from mamamemory.integrations.google_auth import Claims, GoogleAuth, Tokens
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.integrations.store import InMemoryStore
from tests.test_one_task_planning import FakeCalendar

BERLIN = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 11, 18, 8, 0, tzinfo=UTC)
"""09:00 in Berlin on 2026-11-18 (CET, UTC+1)."""
KEY = "session-key-for-walker-tests"
TOKEN = "3f9a0c1b2d4e5f60718293a4b5c6d7e8f9a0b1c2d3e4f5061728394a5b6c7d8e"
"""Like `openssl rand -hex 32`."""
WEEK_S = 7 * 24 * 3600
SUB = "1000000000000000001"
MAMA = "mama@example.com"
FORM = {"content-type": "application/x-www-form-urlencoded"}


def make_config(walker_token: str = "") -> Config:
    return Config(
        gcp_project="pocket-lawyer-431614",
        firestore_database="mamamemory",
        vertex_location="eu",
        tts_endpoint="eu-texttospeech.googleapis.com",
        region="europe-west3",
        oauth_client_id="client-id.apps.googleusercontent.com",
        oauth_client_secret="client-secret",
        session_key=KEY,
        session_max_age_s=WEEK_S,
        login_max_age_s=600,
        base_url="https://testserver",
        request_timeout_s=30,
        call_timeout_s=10,
        walker_token=walker_token,
    )


class Clock:
    def __init__(self, at: datetime) -> None:
        self.at = at

    def __call__(self) -> datetime:
        return self.at


class FakeGoogle:
    def authorization_url(self) -> tuple[str, str, str]:
        return "https://accounts.google.com/o/oauth2/auth?state=s1", "s1", "v" * 43

    def exchange(self, code: str, code_verifier: str) -> Tokens:
        return Tokens(access_token="at-1", refresh_token="rt-1", id_token="idt-1", scopes=frozenset(SCOPES))

    def verify_id_token(self, token: str) -> Claims:
        return Claims(sub=SUB, email=MAMA, email_verified=True)

    def refresh(self, tokens: Tokens) -> Credentials:
        return Credentials("fresh-at")


class Rig:
    """One app (with or without `WALKER_TOKEN`); the calendar factory records whom it was built for."""

    def __init__(self, walker_token: str = "") -> None:
        self.config = make_config(walker_token)
        self.store = InMemoryStore()
        self.built_for: list[str] = []

        def calendar(session: Session, started: datetime) -> GoogleWork:
            self.built_for.append(session.account_id)
            return cast(GoogleWork, FakeCalendar())

        self.app = create_app(
            self.config, self.store, cast(GoogleAuth, FakeGoogle()), Clock(NOW), calendar=calendar
        )

    def client(self, sub: str | None = None, email: str = MAMA) -> TestClient:
        http = TestClient(
            self.app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        if sub is not None:
            http.cookies.set("mm_session", access.session_cookie_value(sub, email, NOW, key=KEY))
        return http


def session_cookies(resp: Any) -> list[str]:
    """`Set-Cookie: mm_session=…` headers that set a value (not a removal)."""
    return [
        h
        for h in resp.headers.get_list("set-cookie")
        if h.lower().startswith("mm_session=")
        and "max-age=0" not in h.lower()
        and "expires=thu, 01 jan 1970" not in h.lower()
    ]


def cookie_value(header: str) -> str:
    return header.split(";", 1)[0].split("=", 1)[1].strip('"')


def attributes(header: str) -> set[str]:
    """The cookie's attributes without its value and without `expires` (it moves with the real clock)."""
    parts = {p.strip().lower() for p in header.split(";")[1:]}
    return {p for p in parts if not p.startswith("expires=")}


def work(memory: Any, clock: datetime = NOW) -> GoogleWork:
    return GoogleWork(memory, call_timeout_s=10, deadline=clock + timedelta(days=1), now=Clock(clock))


def berlin_day(year: int, month: int, day: int) -> tuple[datetime, datetime]:
    start = datetime(year, month, day, tzinfo=BERLIN)
    return start, start + timedelta(days=1)


def at_berlin(year: int, month: int, day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=BERLIN)


def seeded(now: datetime = NOW) -> Any:
    return walker.seeded(now)


def environ(**over: str) -> dict[str, str]:
    env = {
        "GCP_PROJECT": "project-from-the-environment",
        "FIRESTORE_DATABASE": "mamamemory",
        "VERTEX_LOCATION": "eu",
        "TTS_ENDPOINT": "eu-texttospeech.googleapis.com",
        "REGION": "europe-west3",
        "OAUTH_CLIENT_ID": "client-id-from-the-environment.apps.googleusercontent.com",
        "OAUTH_CLIENT_SECRET": "client-secret-from-the-environment",
        "SESSION_KEY": KEY,
        "SESSION_MAX_AGE_S": "604800",
        "LOGIN_MAX_AGE_S": "600",
        "BASE_URL": "https://mamamemory-walker.example.run.app",
        "REQUEST_TIMEOUT_S": "30",
        "CALL_TIMEOUT_S": "10",
    }
    env.update(over)
    return env


class CredentialsCalled(Exception):
    """Raised by a session's `google_credentials`: proves the factory asked for Google's credentials."""


def no_credentials() -> Credentials:
    raise CredentialsCalled


def entry_loader(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., ModuleType]]:
    """Imports `mamamemory.main` afresh under an environment; Firestore's client is a mock."""

    def load(**over: str) -> ModuleType:
        monkeypatch.delenv("WALKER_TOKEN", raising=False)
        for name, value in environ(**over).items():
            monkeypatch.setenv(name, value)
        client = MagicMock(name="firestore-client")
        monkeypatch.setattr(firestore, "Client", MagicMock(name="firestore.Client", return_value=client))
        sys.modules.pop("mamamemory.main", None)
        return importlib.import_module("mamamemory.main")

    yield load
    sys.modules.pop("mamamemory.main", None)
