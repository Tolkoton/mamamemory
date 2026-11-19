"""Shared rig of the sign-in-pages contract tests (`.engine/slices/sign-in-pages.md`).

Written by the slice tester from the sealed contract and the public signatures only, without the code.
The texts of the pages are copied by hand from the contract («Seam (contract)», `http.SIGN_IN_PAGES`), which
copies them word for word from J-4 (S3, S4, S7, S8).
"""

import json
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from html.parser import HTMLParser
from typing import Any, cast
from urllib.parse import parse_qs, urlparse

import pytest
import requests
import requests.adapters
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from fastapi.testclient import TestClient
from google.auth import crypt, jwt
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.credentials import Credentials
from requests.structures import CaseInsensitiveDict

from mamamemory import access
from mamamemory.config import SCOPES, Config
from mamamemory.http.app import create_app
from mamamemory.integrations.google_auth import Claims, GoogleAuth, Tokens
from mamamemory.integrations.store import InMemoryStore, Store

KEY = "session-key-for-sign-in-pages-tests"
SUB = "1000000000000000001"
MAMA = "mama@example.com"
CLIENT_ID = "client-id.apps.googleusercontent.com"
T0 = datetime(2026, 11, 19, 9, 0, 0, tzinfo=UTC)
WEEK_S = 7 * 24 * 3600
LOGIN_30_MIN_S = 1800
"""`LOGIN_MAX_AGE_S` of this slice's roll-out: 30 minutes for the sign-in (J-4 decision 3)."""
CALL_TIMEOUT_S = 10
LOGIN_COOKIE_S = 34560000
"""`Max-Age` of `mm_login`, written by hand from the contract (400 days, the browser's limit)."""
TO_LOGIN = "/auth/login"
CALLBACK = "/auth/callback"
HEADING = "Мамина пам'ять"

PAGES: dict[str, tuple[str, str]] = {
    "scopes": (
        "Без обох галочок я не бачу вашого календаря й задач. "
        "Натисніть «Увійти ще раз» і поставте обидві галочки.",
        "Увійти ще раз",
    ),
    "cancelled": (
        "Вхід скасовано. Натисніть «Увійти»; на попередженні Google — маленьке «Advanced», як в інструкції.",
        "Увійти",
    ),
    "slow": ("Вхід тривав задовго. Натисніть «Увійти ще раз».", "Увійти ще раз"),
    "failed": ("Вхід не вдався. Натисніть «Увійти ще раз».", "Увійти ще раз"),
}


def make_config(login_max_age_s: int = LOGIN_30_MIN_S) -> Config:
    return Config(
        gcp_project="pocket-lawyer-431614",
        firestore_database="mamamemory",
        vertex_location="eu",
        tts_endpoint="eu-texttospeech.googleapis.com",
        region="europe-west3",
        oauth_client_id=CLIENT_ID,
        oauth_client_secret="client-secret",
        session_key=KEY,
        session_max_age_s=WEEK_S,
        login_max_age_s=login_max_age_s,
        base_url="https://testserver",
        request_timeout_s=30,
        call_timeout_s=CALL_TIMEOUT_S,
    )


class Clock:
    def __init__(self, at: datetime) -> None:
        self.at = at

    def __call__(self) -> datetime:
        return self.at


class CodeAlreadyUsed(Exception):
    """What Google does with a code exchanged a second time (`invalid_grant`), as a fake."""


class FakeGoogle:
    """Issues `state-N` / `verifier-N-…`; refuses an exchange without an issued verifier and a code used
    twice; raises the error it is given from `exchange` or `verify_id_token`."""

    def __init__(
        self, exchange_error: Exception | None = None, verify_error: Exception | None = None
    ) -> None:
        self.exchange_error = exchange_error
        self.verify_error = verify_error
        self.issued: dict[str, str] = {}
        self.exchanges: list[tuple[str, str]] = []

    def authorization_url(self) -> tuple[str, str, str]:
        n = len(self.issued) + 1
        state, verifier = f"state-{n}", f"verifier-{n}-" + "v" * 43
        self.issued[state] = verifier
        return f"https://accounts.google.com/o/oauth2/auth?state={state}&n={n}", state, verifier

    def exchange(self, code: str, code_verifier: str) -> Tokens:
        used = [c for c, _ in self.exchanges]
        self.exchanges.append((code, code_verifier))
        if code_verifier not in self.issued.values():
            raise RuntimeError("fake: exchange without the issued code_verifier")
        if code in used:
            raise CodeAlreadyUsed("fake: invalid_grant")
        if self.exchange_error is not None:
            raise self.exchange_error
        return Tokens(access_token="at-1", refresh_token="rt-1", id_token="idt-1", scopes=frozenset(SCOPES))

    def verify_id_token(self, token: str) -> Claims:
        if self.verify_error is not None:
            raise self.verify_error
        if token != "idt-1":
            raise RuntimeError("fake: unknown id token")
        return Claims(sub=SUB, email=MAMA, email_verified=True)

    def refresh(self, tokens: Tokens) -> Credentials:
        return Credentials("fresh-at")


class TokensNotWritten(Exception):
    """Raised by `FailingStore.set` of the tokens."""


class FailingStore(InMemoryStore):
    """The in-memory store whose `set` of the Google tokens (`access.TOKENS_PATH`) fails."""

    def set(self, account_id: str, path: str, data: dict[str, Any]) -> None:
        if path == access.TOKENS_PATH:
            raise TokensNotWritten("store: write refused")
        super().set(account_id, path, data)


class Rig:
    """One app on a movable clock; a browser (`client`) that keeps cookies; never raises server errors."""

    def __init__(
        self,
        *,
        login_max_age_s: int = LOGIN_30_MIN_S,
        google: Any = None,
        store: Store | None = None,
    ) -> None:
        self.clock = Clock(T0)
        self.store: Store = store if store is not None else InMemoryStore()
        self.google = google if google is not None else FakeGoogle()
        self.config = make_config(login_max_age_s)
        app = create_app(self.config, self.store, cast(GoogleAuth, self.google), self.clock)
        self.client = TestClient(
            app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )

    def login(self) -> Any:
        return self.client.get(TO_LOGIN)

    def login_state(self) -> str:
        """`GET /auth/login`, and the `state` of the Google address it redirects to."""
        resp = self.login()
        assert resp.status_code == 302, resp.status_code
        return str(parse_qs(urlparse(resp.headers["location"]).query)["state"][0])

    def callback(self, **params: str) -> Any:
        return self.client.get(CALLBACK, params=params)

    def signed_in(self, at: datetime = T0) -> None:
        """A valid `mm_session` in the browser (signed with the app's key at `at`)."""
        self.client.cookies.set(SESSION, access.session_cookie_value(SUB, MAMA, at, key=KEY))

    def tokens_stored(self) -> bool:
        return self.store.get(SUB, access.TOKENS_PATH) is not None


SESSION = "mm_session"
LOGIN = "mm_login"


def _removal(header: str) -> bool:
    low = header.lower()
    return "max-age=0" in low or "expires=thu, 01 jan 1970" in low


def set_cookies(resp: Any, name: str) -> list[str]:
    return [str(h) for h in resp.headers.get_list("set-cookie") if str(h).startswith(f"{name}=")]


def session_given(resp: Any) -> bool:
    """The response sets a value of `mm_session` (not its removal)."""
    return any(not _removal(h) for h in set_cookies(resp, SESSION))


def login_cookie_removed(resp: Any) -> bool:
    return any(_removal(h) for h in set_cookies(resp, LOGIN))


def location_path(resp: Any) -> str:
    return str(urlparse(resp.headers["location"]).path)


def norm(text: str) -> str:
    return " ".join(text.split())


# ------------------------------------------------------------------ reading the page as a browser does

CAPTURED = ("a", "p", "title", "h1", "h2", "h3", "h4", "h5", "h6")


@dataclass
class Page:
    tags: list[str] = field(default_factory=list)
    links: list[tuple[str | None, str]] = field(default_factory=list)
    """(href, text) of every `<a>`, both decoded."""
    by_tag: dict[str, list[str]] = field(default_factory=dict)
    """The decoded text of every captured element, by its tag."""
    text: str = ""
    """All the page's text outside `<script>` and `<style>`, decoded, spaces collapsed."""
    handlers: list[str] = field(default_factory=list)
    """Attributes that run a script: `on…=`, and `javascript:` addresses."""


class _Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.page = Page()
        self.open: list[tuple[str, str | None, list[str]]] = []
        self.hidden = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.page.tags.append(tag)
        for name, value in attrs:
            if name.lower().startswith("on") or (value or "").strip().lower().startswith("javascript:"):
                self.page.handlers.append(f"{tag} {name}={value!r}")
        if tag in ("script", "style"):
            self.hidden += 1
        if tag in CAPTURED:
            self.open.append((tag, dict(attrs).get("href"), []))

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self.hidden = max(0, self.hidden - 1)
        for i in range(len(self.open) - 1, -1, -1):
            if self.open[i][0] == tag:
                name, href, buf = self.open.pop(i)
                text = norm("".join(buf))
                self.page.by_tag.setdefault(name, []).append(text)
                if name == "a":
                    self.page.links.append((href, text))
                break

    def handle_data(self, data: str) -> None:
        if self.hidden:
            return
        self.parts.append(data)
        for _, _, buf in self.open:
            buf.append(data)


def read_page(html: str) -> Page:
    reader = _Reader()
    reader.feed(html)
    reader.close()
    reader.page.text = norm(" ".join(reader.parts))
    return reader.page


def sign_in_page_answered(resp: Any, reason: str) -> None:
    """An HTTP answer is the sign-in page of `reason`: 200, HTML, its text, one link-button with its label to
    `/auth/login`, no other page's text, no `mm_session`."""
    assert resp.status_code == 200, (reason, resp.status_code, resp.headers.get("location"))
    assert resp.headers.get("content-type", "").startswith("text/html"), resp.headers.get("content-type")
    page = read_page(resp.text)
    text, button = PAGES[reason]
    assert norm(text) in page.text, (reason, page.text)
    for other, (other_text, _) in PAGES.items():
        if other != reason:
            assert norm(other_text) not in page.text, (reason, other, page.text)
    assert len(page.links) == 1, page.links
    href, label = page.links[0]
    assert label == norm(button), (reason, label)
    assert href is not None and urlparse(href).path == TO_LOGIN, href
    assert urlparse(href).netloc in ("", "testserver"), href
    assert "button" not in page.tags, page.tags
    assert not session_given(resp), resp.headers.get_list("set-cookie")


# ------------------------------------------------------------------ the journal


def journal_lines(
    capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> list[dict[str, Any]]:
    """The JSON lines written since the last read: printed ones when there are any, else logging records."""
    out, err = capfd.readouterr()
    printed = _objects((out + err).splitlines())
    recorded = _objects(record.getMessage() for record in caplog.records)
    caplog.clear()
    return printed or recorded


def _objects(lines: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for line in lines:
        start = str(line).find("{")
        if start < 0:
            continue
        try:
            parsed = json.loads(str(line)[start:])
        except ValueError:
            continue
        if isinstance(parsed, dict):
            found.append(parsed)
    return found


def callback_errors(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [line for line in lines if line.get("event") == "error" and line.get("path") == CALLBACK]


def logged(lines: list[dict[str, Any]], kind: str) -> bool:
    """A line `{"event": "error", "kind": <kind>, "path": "/auth/callback", "status": 200}` is among them."""
    return any(line.get("kind") == kind and line.get("status") == 200 for line in callback_errors(lines))


# ------------------------------------------------------------------ the real GoogleAuth, a stand-in transport


def _rsa_material() -> tuple[bytes, str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),
    )
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "sign-in-pages")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    return pem, cert.public_bytes(serialization.Encoding.PEM).decode()


PEM, CERT = _rsa_material()


def id_token_for(aud: str = CLIENT_ID) -> str:
    t = int(time.time())  # Google's checks of iat/exp use the real clock
    payload = {
        "iss": "https://accounts.google.com",
        "aud": aud,
        "azp": aud,
        "sub": SUB,
        "email": MAMA,
        "email_verified": True,
        "iat": t,
        "exp": t + 600,
    }
    token = cast(bytes, jwt.encode(crypt.RSASigner.from_string(PEM, "k1"), payload, key_id="k1"))
    return token.decode("ascii")


def token_body() -> dict[str, Any]:
    return {
        "access_token": "at-real",
        "token_type": "Bearer",
        "expires_in": 3599,
        "refresh_token": "rt-real",
        "id_token": id_token_for(),
        "scope": " ".join(SCOPES),
    }


NOT_GIVEN = "timeout not given"


class GoogleServers(requests.adapters.BaseAdapter):
    """Stands in for Google's token endpoint (any POST) and certificate endpoint (GET …certs). Records every
    request with the `timeout` it was sent with; raises the error it is given instead of answering."""

    def __init__(
        self,
        token_status: int = 200,
        token: Any = None,
        token_error: Exception | None = None,
        certs_error: Exception | None = None,
    ) -> None:
        super().__init__()
        self.token_status = token_status
        self.token = token if token is not None else token_body()
        self.token_error, self.certs_error = token_error, certs_error
        self.sent: list[tuple[requests.PreparedRequest, Any]] = []

    def send(self, request: requests.PreparedRequest, *args: Any, **kwargs: Any) -> requests.Response:
        self.sent.append((request, kwargs.get("timeout", NOT_GIVEN)))
        if request.method == "GET" and "certs" in str(request.url):
            if self.certs_error is not None:
                raise self.certs_error
            status, body = 200, {"k1": CERT}
        elif request.method == "POST":
            if self.token_error is not None:
                raise self.token_error
            status, body = self.token_status, self.token
        else:
            raise AssertionError(f"unexpected request {request.method} {request.url}")
        resp = requests.Response()
        resp.status_code = status
        resp._content = json.dumps(body).encode()
        resp.headers = CaseInsensitiveDict({"Content-Type": "application/json"})
        resp.url = str(request.url)
        resp.request = request
        return resp

    def close(self) -> None:
        pass

    def timeouts(self, method: str) -> list[Any]:
        return [timeout for request, timeout in self.sent if request.method == method]


def real_google(servers: GoogleServers) -> GoogleAuth:
    session = requests.Session()
    session.mount("https://", servers)
    return GoogleAuth(make_config(), token_adapter=servers, certs_request=GoogleRequest(session))
