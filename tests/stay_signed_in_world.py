"""Shared rig of the stay-signed-in contract tests (`.engine/slices/stay-signed-in.md`).

Written by the slice tester from the sealed contract and the public signatures only, without the code.
The clock is the one handed to `create_app` (it is `app.state.now`); the client speaks https, so a
`Secure` cookie the app sets is sent back by the client's cookie jar.
"""

from datetime import UTC, datetime, timedelta
from typing import Any, cast

from fastapi.testclient import TestClient
from google.oauth2.credentials import Credentials
from itsdangerous import URLSafeSerializer

from mamamemory import access
from mamamemory.access import SessionClaims
from mamamemory.config import SCOPES, Config
from mamamemory.http.app import create_app
from mamamemory.integrations.google_auth import Claims, GoogleAuth, Tokens
from mamamemory.integrations.store import InMemoryStore

KEY = "session-key-for-stay-signed-in-tests"
OTHER_KEY = "another-session-key"
SUB = "1000000000000000001"
MAMA = "mama@example.com"
T0 = datetime(2026, 11, 5, 12, 0, 0, tzinfo=UTC)
"""Whole seconds: the age of a cookie is `now - iat` in seconds, `iat` an integer."""
DAY_S = 24 * 3600
WEEK_S = 7 * DAY_S
FOUR_HUNDRED_DAYS_S = 34560000
WALKER_TOKEN = "3f9a0c1b2d4e5f60718293a4b5c6d7e8f9a0b1c2d3e4f5061728394a5b6c7d8e"
WALKER_SUB = "walker"
WALKER_EMAIL = "walker@mamamemory.invalid"


def make_config(session_max_age_s: int = WEEK_S, walker_token: str = "") -> Config:
    return Config(
        gcp_project="pocket-lawyer-431614",
        firestore_database="mamamemory",
        vertex_location="eu",
        tts_endpoint="eu-texttospeech.googleapis.com",
        region="europe-west3",
        oauth_client_id="client-id.apps.googleusercontent.com",
        oauth_client_secret="client-secret",
        session_key=KEY,
        session_max_age_s=session_max_age_s,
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
    """Google's side of the sign-in: the state it issued, the tokens, the claims of `SUB` / `MAMA`."""

    def __init__(self) -> None:
        self.issued: dict[str, str] = {}

    def authorization_url(self) -> tuple[str, str, str]:
        n = len(self.issued) + 1
        state, verifier = f"state-{n}", f"verifier-{n}-" + "v" * 43
        self.issued[state] = verifier
        return f"https://accounts.google.com/o/oauth2/auth?state={state}", state, verifier

    def exchange(self, code: str, code_verifier: str) -> Tokens:
        if code_verifier not in self.issued.values():
            raise RuntimeError("fake: exchange without the issued code_verifier")
        return Tokens(access_token="at-1", refresh_token="rt-1", id_token="idt-1", scopes=frozenset(SCOPES))

    def verify_id_token(self, token: str) -> Claims:
        if token != "idt-1":
            raise RuntimeError("fake: unknown id token")
        return Claims(sub=SUB, email=MAMA, email_verified=True)

    def refresh(self, tokens: Tokens) -> Credentials:
        return Credentials("fresh-at")


class Rig:
    """One app with its own clock: `session_max_age_s` and `WALKER_TOKEN` as the service has them."""

    def __init__(self, session_max_age_s: int = WEEK_S, walker_token: str = "", at: datetime = T0) -> None:
        self.session_max_age_s = session_max_age_s
        self.clock = Clock(at)
        self.store = InMemoryStore()
        self.google = FakeGoogle()
        self.app = create_app(
            make_config(session_max_age_s, walker_token),
            self.store,
            cast(GoogleAuth, self.google),
            self.clock,
        )

    def client(self) -> TestClient:
        return TestClient(self.app, base_url="https://testserver", follow_redirects=False)

    def open_root(self, cookie: str | None) -> Any:
        """`GET /` from a fresh browser that holds `cookie` as `mm_session` (or no cookie at all)."""
        http = self.client()
        if cookie is not None:
            http.cookies.set("mm_session", cookie)
        return http.get("/")

    def sign_in(self, http: TestClient) -> Any:
        """The real sign-in through Google: `/auth/login`, then the callback with the state it issued."""
        login = http.get("/auth/login")
        assert login.status_code == 302, login.status_code
        state = list(self.google.issued)[-1]
        return http.get("/auth/callback", params={"code": "code-1", "state": state})


def session_at(at: datetime, sub: str = SUB, email: str = MAMA, key: str = KEY) -> str:
    """A session cookie issued at `at` (its `iat`), as the sign-in issues it."""
    return access.session_cookie_value(sub, email, at, key=key)


def signed(payload: Any, key: str = KEY) -> str:
    """Any JSON payload signed the way session cookies are (`URLSafeSerializer`, salt `SESSION_SALT`)."""
    return URLSafeSerializer(key, salt=access.SESSION_SALT).dumps(payload)


def forged(value: str) -> str:
    """The payload of `value` with the signature of another payload: a forged cookie."""
    payload, _ = value.rsplit(".", 1)
    _, signature = session_at(T0, email="stranger@example.com").rsplit(".", 1)
    return f"{payload}.{signature}"


def epoch(at: datetime) -> int:
    return int(at.timestamp())


def session_headers(resp: Any) -> list[str]:
    """Every `Set-Cookie: mm_session=…` header of the answer, a removal too."""
    return [h for h in resp.headers.get_list("set-cookie") if h.lower().startswith("mm_session=")]


def cookie_value(header: str) -> str:
    return header.split(";", 1)[0].split("=", 1)[1].strip('"')


def attributes(header: str) -> set[str]:
    """The cookie's attributes, lower-case, without its value and without `expires` (the real clock)."""
    parts = {p.strip().lower() for p in header.split(";")[1:]}
    return {p for p in parts if p and not p.startswith("expires=")}


def claims_of(value: str, now: datetime, max_age_s: int = WEEK_S) -> SessionClaims:
    return access.verify_session_cookie(value, now, key=KEY, max_age_s=max_age_s)


def renewed_header(resp: Any) -> str:
    """The one `Set-Cookie: mm_session=…` of the answer."""
    found = session_headers(resp)
    assert len(found) == 1, found
    return found[0]


def ago(now: datetime, seconds: int) -> datetime:
    return now - timedelta(seconds=seconds)


class NotJson:
    """A serializer whose text is not JSON: with it a payload is signed by the session key and salt, yet
    what is signed cannot be read back as JSON."""

    @staticmethod
    def dumps(obj: Any) -> str:
        return "not json {'sub': '" + SUB + "'"

    @staticmethod
    def loads(text: str | bytes) -> Any:
        raise ValueError("NotJson only signs")


def signed_not_json(key: str = KEY) -> str:
    """A cookie signed with the session key and salt whose payload is not JSON."""
    return URLSafeSerializer(key, salt=access.SESSION_SALT, serializer=NotJson).dumps({})
