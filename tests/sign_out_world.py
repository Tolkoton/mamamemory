"""Shared rig of the sign-out contract tests (`.engine/slices/sign-out.md`).

Written by the slice tester from the sealed contract and the public signatures only, without the code.
The clock is the one handed to `create_app` (`app.state.now`); the browser speaks https, so the `Secure`
cookies the app sets come back from the client's cookie jar. A sign-in is the real one: `/auth/login`, then
the callback with the state the (fake) Google issued, as `Rig` in `tests/test_auth_callback.py`.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, cast
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient
from google.oauth2.credentials import Credentials

from mamamemory import access
from mamamemory.config import SCOPES, Config
from mamamemory.http.app import create_app
from mamamemory.integrations.google_auth import Claims, GoogleAuth, Tokens
from mamamemory.integrations.store import Decide, InMemoryStore, Store

KEY = "session-key-for-sign-out-tests"
OTHER_KEY = "another-key-for-sign-out-tests"
SUB_A = "1000000000000000001"
MAMA = "mama@example.com"
SUB_B = "2000000000000000002"
OLENA = "olena.koval@example.com"
ACCOUNTS = {"a": (SUB_A, MAMA), "b": (SUB_B, OLENA)}
"""The prefix of the authorization code → the account Google signs in with it."""
T0 = datetime(2026, 11, 19, 9, 0, 0, tzinfo=UTC)
"""Whole seconds: `iat` and `at` are integer epoch seconds."""
DAY_S = 24 * 3600
WEEK_S = 7 * DAY_S
LOGIN_MAX_AGE_S = 1800
WALKER_TOKEN = "3f9a0c1b2d4e5f60718293a4b5c6d7e8f9a0b1c2d3e4f5061728394a5b6c7d8e"
WALKER_SUB = "walker"
WALKER_EMAIL = "walker@mamamemory.invalid"
FORM = {"content-type": "application/x-www-form-urlencoded"}
TO_LOGIN = "/auth/login"
AGAIN = "/auth/login?again=1"
SIGNED_OUT = "/auth/signed-out"
LOGOUT = "/auth/logout"
SESSION = "mm_session"
LOGIN = "mm_login"
WEB = Path(__file__).resolve().parents[1] / "src" / "mamamemory" / "web"


def make_config(walker_token: str = "", key: str = KEY) -> Config:
    return Config(
        gcp_project="pocket-lawyer-431614",
        firestore_database="mamamemory",
        vertex_location="eu",
        tts_endpoint="eu-texttospeech.googleapis.com",
        region="europe-west3",
        oauth_client_id="client-id.apps.googleusercontent.com",
        oauth_client_secret="client-secret",
        session_key=key,
        session_max_age_s=WEEK_S,
        login_max_age_s=LOGIN_MAX_AGE_S,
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
    """Google's side of the sign-in. Records the keyword arguments of every `authorization_url` call (an
    empty dict is a call without arguments); the code `a-…` signs in `SUB_A` / `MAMA`, `b-…` `SUB_B` /
    `OLENA`; raises `exchange_error` from `exchange` when it is given."""

    def __init__(self, exchange_error: Exception | None = None) -> None:
        self.exchange_error = exchange_error
        self.issued: dict[str, str] = {}
        self.calls: list[dict[str, Any]] = []

    def authorization_url(self, **kwargs: Any) -> tuple[str, str, str]:
        self.calls.append(dict(kwargs))
        n = len(self.issued) + 1
        state, verifier = f"state-{n}", f"verifier-{n}-" + "v" * 43
        self.issued[state] = verifier
        return f"https://accounts.google.com/o/oauth2/auth?state={state}&n={n}", state, verifier

    def exchange(self, code: str, code_verifier: str) -> Tokens:
        if code_verifier not in self.issued.values():
            raise RuntimeError("fake: exchange without the issued code_verifier")
        if self.exchange_error is not None:
            raise self.exchange_error
        return Tokens(
            access_token="at-1", refresh_token="rt-1", id_token=f"idt:{code}", scopes=frozenset(SCOPES)
        )

    def verify_id_token(self, token: str) -> Claims:
        who = token.removeprefix("idt:").split("-", 1)[0]
        if who not in ACCOUNTS:
            raise RuntimeError("fake: unknown id token")
        sub, email = ACCOUNTS[who]
        return Claims(sub=sub, email=email, email_verified=True)

    def refresh(self, tokens: Tokens) -> Credentials:
        return Credentials("fresh-at")


class StoreDown(Exception):
    """What `SignOutReadFails` raises on a read of the sign-out document."""


class SignOutReadFails(InMemoryStore):
    """The in-memory store whose read of `private/sign_out` (by `get` or inside `transact`) fails."""

    def get(self, account_id: str, path: str) -> dict[str, Any] | None:
        if path == access.SIGN_OUT_PATH:
            raise StoreDown("store: read refused")
        return super().get(account_id, path)

    def transact(self, account_id: str, path: str, decide: Decide) -> dict[str, Any] | None:
        if path == access.SIGN_OUT_PATH:
            raise StoreDown("store: read refused")
        return super().transact(account_id, path, decide)


class Rig:
    """One app on a movable clock (`walker_token` as the walker's service has it); browsers keep cookies and
    never raise server errors."""

    def __init__(
        self,
        *,
        walker_token: str = "",
        google: Any = None,
        store: Store | None = None,
        at: datetime = T0,
    ) -> None:
        self.clock = Clock(at)
        self.store: Store = store if store is not None else InMemoryStore()
        self.google = google if google is not None else FakeGoogle()
        self.app = create_app(
            make_config(walker_token), self.store, cast(GoogleAuth, self.google), self.clock
        )
        self.codes = 0

    def browser(self, cookie: str | None = None) -> TestClient:
        http = TestClient(
            self.app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        if cookie is not None:
            http.cookies.set(SESSION, cookie)
        return http

    def login(self, http: TestClient, path: str = TO_LOGIN) -> str:
        """`GET path` (a start of the sign-in) and the `state` of the Google address it redirects to."""
        resp = http.get(path)
        assert resp.status_code == 302, (path, resp.status_code)
        return str(parse_qs(urlparse(resp.headers["location"]).query)["state"][0])

    def sign_in(self, http: TestClient, who: str = "a", path: str = TO_LOGIN) -> Any:
        """The whole sign-in of account `who` started at `path`: it ends with 302 to `/` and a session."""
        state = self.login(http, path)
        self.codes += 1
        done = http.get("/auth/callback", params={"code": f"{who}-{self.codes}", "state": state})
        assert done.status_code == 302, (done.status_code, done.text)
        assert urlparse(done.headers["location"]).path == "/", done.headers["location"]
        assert http.cookies.get(SESSION), "the sign-in left no mm_session"
        return done

    def logout(self, http: TestClient) -> Any:
        """«так» in the window: the form `POST /auth/logout`, no fields."""
        return http.post(LOGOUT, content=b"", headers=FORM)

    def walker_login(self, http: TestClient) -> str:
        resp = http.post("/walker/login", content=f"token={WALKER_TOKEN}", headers=FORM)
        assert resp.status_code == 302, resp.status_code
        value = http.cookies.get(SESSION)
        assert value, "the walker's sign-in left no mm_session"
        return str(value)

    def sign_out_doc(self, account_id: str) -> dict[str, Any] | None:
        return self.store.get(account_id, access.SIGN_OUT_PATH)

    def opens(self, cookie: str) -> bool:
        """A fresh browser holding `cookie` gets the conversation on `/` and the guide on `/api/guide`."""
        root = self.browser(cookie).get("/")
        guide = self.browser(cookie).get("/api/guide")
        return bool(root.status_code == 200 and guide.status_code == 200)

    def refused(self, cookie: str) -> bool:
        """A fresh browser holding `cookie`: `/` goes to the sign-in; `/api/guide`, `/api/open` are 401."""
        root = self.browser(cookie).get("/")
        to_login = root.status_code == 302 and urlparse(root.headers.get("location", "")).path == TO_LOGIN
        guide = self.browser(cookie).get("/api/guide").status_code
        opened = self.browser(cookie).get("/api/open").status_code
        return bool(to_login and guide == 401 and opened == 401)


def epoch(at: datetime) -> int:
    return int(at.timestamp())


def session_at(at: datetime, sub: str = SUB_A, email: str = MAMA, key: str = KEY) -> str:
    """A session cookie issued at `at` (its `iat`), as the sign-in issues it."""
    return access.session_cookie_value(sub, email, at, key=key)


def forged(value: str, other: str) -> str:
    """The payload of `value` with the signature of `other`: a forged cookie."""
    payload, _ = value.rsplit(".", 1)
    _, signature = other.rsplit(".", 1)
    return f"{payload}.{signature}"


def set_cookies(resp: Any, name: str) -> list[str]:
    return [str(h) for h in resp.headers.get_list("set-cookie") if str(h).startswith(f"{name}=")]


def attributes(header: str) -> set[str]:
    """The cookie's attributes, lower-case, without its value."""
    return {p.strip().lower() for p in header.split(";")[1:] if p.strip()}


def flags(header: str) -> set[str]:
    """The attributes without `max-age` and `expires`: what a removal must repeat to hit the same cookie."""
    return {a for a in attributes(header) if not a.startswith(("max-age=", "expires="))}


def is_removal(header: str) -> bool:
    return "max-age=0" in attributes(header)


def session_removal(resp: Any) -> str:
    """The one `Set-Cookie: mm_session=…` of the answer, and it is a removal (`Max-Age=0`)."""
    found = set_cookies(resp, SESSION)
    assert len(found) == 1, resp.headers.get_list("set-cookie")
    assert is_removal(found[0]), found[0]
    return found[0]


def location_path(resp: Any) -> str:
    return str(urlparse(resp.headers.get("location", "")).path)


def directives(header: str | None) -> set[str]:
    return {d.strip().lower() for d in (header or "").split(",") if d.strip()}


def login_cookie_of(resp: Any) -> str:
    """The value of the one `mm_login` the answer sets."""
    found = [h for h in set_cookies(resp, LOGIN) if not is_removal(h)]
    assert len(found) == 1, resp.headers.get_list("set-cookie")
    return found[0].split(";", 1)[0].split("=", 1)[1].strip('"')


def href_parts(href: str | None) -> tuple[str, dict[str, list[str]]]:
    """(path, query) of a link of the app: it stays on the app's own host."""
    assert href is not None
    parsed = urlparse(href)
    assert parsed.netloc in ("", "testserver"), href
    return parsed.path, parse_qs(parsed.query, keep_blank_values=True)


# ------------------------------------------------------------------ index.html as a tree

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


@dataclass
class Node:
    tag: str
    attrs: dict[str, str | None]
    parent: "Node | None" = None
    children: list["Node | str"] = field(default_factory=list)

    def text(self) -> str:
        parts: list[str] = []
        for child in self.children:
            if isinstance(child, str):
                parts.append(child)
            elif child.tag not in ("script", "style"):
                parts.append(child.text())
        return " ".join(" ".join(parts).split())

    def walk(self) -> list["Node"]:
        found: list[Node] = []
        for child in self.children:
            if isinstance(child, Node):
                found.append(child)
                found.extend(child.walk())
        return found

    def inside(self, other: "Node") -> bool:
        up = self.parent
        while up is not None:
            if up is other:
                return True
            up = up.parent
        return False


class _Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#document", {})
        self.open = self.root

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = Node(tag, dict(attrs), self.open)
        self.open.children.append(node)
        if tag not in VOID:
            self.open = node

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.open.children.append(Node(tag, dict(attrs), self.open))

    def handle_endtag(self, tag: str) -> None:
        up: Node | None = self.open
        while up is not None and up.tag != tag:
            up = up.parent
        if up is not None and up.parent is not None:
            self.open = up.parent

    def handle_data(self, data: str) -> None:
        self.open.children.append(data)


def index_tree() -> Node:
    tree = _Tree()
    tree.feed((WEB / "index.html").read_text(encoding="utf-8"))
    tree.close()
    return tree.root


def by_id(root: Node, ident: str) -> Node:
    found = [n for n in root.walk() if n.attrs.get("id") == ident]
    assert len(found) == 1, f"index.html has {len(found)} elements with id={ident}"
    return found[0]


def web_source(name: str) -> str:
    return (WEB / name).read_text(encoding="utf-8")
