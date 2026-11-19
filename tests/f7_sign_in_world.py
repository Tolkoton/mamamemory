"""Test helpers of the integration tests of the feature f7-sign-in: the whole app as deployed, with fakes only
at its edges, and the page's own `help.js` run in Node.

Written by the slice tester (mode block) from the feature artifact
`.engine/architecture/feature/f7-sign-in.md`, the journey J-4 and the public signatures, without the code.
The settings are the deployed ones of the feature's «Build parameters»: `LOGIN_MAX_AGE_S` = 1800 (30 minutes
for the sign-in, J-4 decision 3) and `SESSION_MAX_AGE_S` = 34560000 (400 days, J-4 decision 5). Google's side
of the sign-in is the real `GoogleAuth` building the address (so `prompt` is the one Google gets) and a fake
exchange whose code names the account; Tasks and Calendar are the real `GoogleWork` over a stand-in Google,
one per account; the model is the tools-all fake (`tests/tools_all_world.py`: its route answers what
`plain_intent` names, its tool loop is the real loop of `AI` calling `loop_call` once). `T0` is Wednesday
19 November 2036, 09:00Z: ahead of the wall clock, so a deadline the app derives from its own clock is not
already past; whole seconds, since `iat` and the sign-out's `at` are integer epoch seconds.
"""

import json
import re
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast
from urllib.parse import parse_qs, urlparse

import httpx
from fastapi.testclient import TestClient
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.credentials import Credentials

from mamamemory import access
from mamamemory import cases as case_module
from mamamemory.config import SCOPES, Config
from mamamemory.http.app import create_app
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_auth import Claims, GoogleAuth, Tokens
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.integrations.store import InMemoryStore
from tests.f6_tools_world import StandInGoogle, google_task
from tests.show_document_world import material_data
from tests.sign_in_pages_world import Page, read_page
from tests.sign_out_world import Node, _Tree
from tests.tools_all_world import AllAI

T0 = datetime(2036, 11, 19, 9, 0, 0, tzinfo=UTC)
KEY = "session-key-for-f7-sign-in-integration"
CLIENT_ID = "client-id.apps.googleusercontent.com"
LOGIN_MAX_AGE_S = 1800
"""Deployed: 30 minutes for the sign-in (f7 «Build parameters», J-4 decision 3)."""
SESSION_MAX_AGE_S = 34560000
"""Deployed: the session cookie lives 400 days (f7 «Build parameters», [тех])."""
DAY = timedelta(days=1)
MINUTE = timedelta(minutes=1)
SUB_A, MAMA = "1000000000000000001", "mama.test@gmail.com"
SUB_B, OLENA = "2000000000000000002", "olena.test@gmail.com"
ACCOUNTS = {"a": (SUB_A, MAMA), "b": (SUB_B, OLENA)}
"""The prefix of the authorization code -> the account Google signs in with it."""
FLAG = "settings/use_tools"
TO_LOGIN = "/auth/login"
AGAIN = "/auth/login?again=1"
CALLBACK = "/auth/callback"
LOGOUT = "/auth/logout"
SIGNED_OUT = "/auth/signed-out"
SESSION = "mm_session"
LOGIN = "mm_login"
FORM = {"content-type": "application/x-www-form-urlencoded"}

# The texts of J-4's table of states and of its deviation 4b, copied by hand (f7 [тех]: «дослівно»).
S3_TEXT = (
    "Без обох галочок я не бачу вашого календаря й задач. "
    "Натисніть «Увійти ще раз» і поставте обидві галочки."
)
S4_TEXT = "Вхід скасовано. Натисніть «Увійти»; на попередженні Google — маленьке «Advanced», як в інструкції."
S7_TEXT = "Вхід тривав задовго. Натисніть «Увійти ще раз»."
S8_TEXT = "Вхід не вдався. Натисніть «Увійти ще раз»."
S6_LEAVING = "Виходжу…"
S6_TEXT = "Ви вийшли."
WAY_OUT = "Натисніть «Що я вмію», а внизу — «Вийти»."
AGAIN_BUTTON = "Увійти ще раз"
SIGN_IN_BUTTON = "Увійти"
GUIDE_START = "Я допомагаю планувати й пам'ятати справи. Що можна сказати:"
"""The start of the guide J-4#AC-1 quotes, up to its «…»."""


def s5_text(email: str) -> str:
    """J-4 S5 with the account's address where the table has «…@gmail.com»."""
    return (
        f"Вийти з акаунта {email}? Ваші справи й файли залишаться; щоб повернутися, треба буде знову увійти "
        "через Google."
    )


def make_config(
    *, login_max_age_s: int = LOGIN_MAX_AGE_S, session_max_age_s: int = SESSION_MAX_AGE_S
) -> Config:
    return Config(
        gcp_project="pocket-lawyer-431614",
        firestore_database="mamamemory",
        vertex_location="eu",
        tts_endpoint="eu-texttospeech.googleapis.com",
        region="europe-west3",
        oauth_client_id=CLIENT_ID,
        oauth_client_secret="client-secret",
        session_key=KEY,
        session_max_age_s=session_max_age_s,
        login_max_age_s=login_max_age_s,
        base_url="https://testserver",
        request_timeout_s=30,
        call_timeout_s=10,
        use_tasks=True,
    )


class Clock:
    def __init__(self, at: datetime) -> None:
        self.at = at

    def __call__(self) -> datetime:
        return self.at


class F7Google:
    """Google's side of the sign-in. `authorization_url` is the real `GoogleAuth`'s (its keyword arguments are
    recorded; an empty dict is a call without arguments); the code `a-…` signs in `SUB_A` / `MAMA`, `b-…`
    `SUB_B` / `OLENA`; `exchange` refuses a verifier it did not issue and raises `exchange_error` when set."""

    def __init__(self, config: Config) -> None:
        self.real = GoogleAuth(config)
        self.issued: dict[str, str] = {}
        self.calls: list[dict[str, Any]] = []
        self.exchange_error: Exception | None = None

    def authorization_url(self, **kwargs: Any) -> tuple[str, str, str]:
        self.calls.append(dict(kwargs))
        url, state, verifier = self.real.authorization_url(**kwargs)
        self.issued[state] = verifier
        return url, state, verifier

    def exchange(self, code: str, code_verifier: str) -> Tokens:
        if code_verifier not in self.issued.values():
            raise RuntimeError("fake: exchange without the issued code_verifier")
        if self.exchange_error is not None:
            raise self.exchange_error
        who = code.split("-", 1)[0]
        return Tokens(
            access_token=f"at-{who}",
            refresh_token=f"rt-{who}",
            id_token=f"idt:{code}",
            scopes=frozenset(SCOPES),
        )

    def verify_id_token(self, token: str) -> Claims:
        who = token.removeprefix("idt:").split("-", 1)[0]
        if who not in ACCOUNTS:
            raise RuntimeError("fake: unknown id token")
        sub, email = ACCOUNTS[who]
        return Claims(sub=sub, email=email, email_verified=True)

    def refresh(self, tokens: Tokens) -> Credentials:
        return Credentials("fresh-at")


def work_of(google: StandInGoogle, clock: Clock, started: datetime) -> GoogleWork:
    session = AuthorizedSession(Credentials("at-test"))
    session.mount("https://tasks.googleapis.com/", google.transport)
    session.mount("https://www.googleapis.com/", google.transport)
    return GoogleWork(session, call_timeout_s=10, deadline=started + timedelta(seconds=30), now=clock)


class F7App:
    """The app on a movable clock with two accounts, A (`SUB_A`) and B (`SUB_B`), each with its own Google
    Tasks; browsers keep cookies over https and never raise server errors."""

    def __init__(
        self,
        *,
        tasks_a: tuple[str, ...] = ("Купити ліки", "Подзвонити нотаріусу"),
        tasks_b: tuple[str, ...] = ("Замовити таксі",),
        config: Config | None = None,
    ) -> None:
        self.config = config if config is not None else make_config()
        self.store = InMemoryStore()
        self.clock = Clock(T0)
        self.google = F7Google(self.config)
        self.ai = AllAI(self.config)
        self.googles = {
            SUB_A: StandInGoogle([google_task(f"ta-{n}", t) for n, t in enumerate(tasks_a)], []),
            SUB_B: StandInGoogle([google_task(f"tb-{n}", t) for n, t in enumerate(tasks_b)], []),
        }
        self.app = create_app(
            self.config,
            self.store,
            cast(GoogleAuth, self.google),
            self.clock,
            ai=cast(AI, self.ai),
            calendar=lambda session, started: work_of(self.googles[session.account_id], self.clock, started),
        )
        self.codes = 0

    def browser(self, cookie: str | None = None) -> TestClient:
        http = TestClient(
            self.app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        if cookie is not None:
            http.cookies.set(SESSION, cookie)
        return http

    def tick(self, by: timedelta = MINUTE) -> None:
        self.clock.at = self.clock.at + by

    def start(self, http: TestClient, path: str = TO_LOGIN) -> httpx.Response:
        """`GET path` (a start of the sign-in): 302 to Google."""
        resp: httpx.Response = http.get(path)
        assert resp.status_code == 302, (path, resp.status_code, resp.text)
        assert urlparse(resp.headers["location"]).netloc == "accounts.google.com", resp.headers["location"]
        return resp

    def sign_in(self, http: TestClient, who: str = "a", path: str = TO_LOGIN) -> str:
        """The whole sign-in of account `who` started at `path`, both checkboxes ticked: it ends with 302 to
        `/` and a session in the browser, whose value is returned."""
        state = state_of(self.start(http, path))
        self.codes += 1
        done = http.get(CALLBACK, params={"code": f"{who}-{self.codes}", "state": state})
        assert done.status_code == 302, (done.status_code, done.text)
        assert urlparse(done.headers["location"]).path == "/", done.headers["location"]
        value = http.cookies.get(SESSION)
        assert value, "the sign-in left no mm_session"
        return str(value)

    def logout(self, http: TestClient) -> httpx.Response:
        """«так» in the window: the form `POST /auth/logout`, no fields."""
        resp: httpx.Response = http.post(LOGOUT, content=b"", headers=FORM)
        return resp

    def open(self, http: TestClient) -> list[dict[str, Any]]:
        resp = http.get("/api/open")
        assert resp.status_code == 200, (resp.status_code, resp.text)
        replies: list[dict[str, Any]] = resp.json()["replies"]
        return replies

    def send(self, http: TestClient, text: str, message_id: str, reply_to: Any = None) -> httpx.Response:
        body = {"text": text, "reply_to": reply_to, "message_id": message_id}
        resp: httpx.Response = http.post("/api/message", json=body)
        return resp

    def message(self, http: TestClient, text: str, message_id: str, reply_to: Any = None) -> dict[str, Any]:
        resp = self.send(http, text, message_id, reply_to)
        assert resp.status_code == 200, (resp.status_code, resp.text)
        body: dict[str, Any] = resp.json()
        return body

    def flag_on(self, sub: str) -> None:
        self.store.set(sub, FLAG, {"on": True})

    def put_case(self, sub: str, case_id: str, name: str, description: str) -> None:
        data = {
            "name": name,
            "description": description,
            "created": "2036-11-01T08:00:00+00:00",
            "stale": False,
        }
        self.store.set(sub, f"{case_module.CASES}/{case_id}", data)

    def put_file(
        self, sub: str, material_id: str, case_id: str | None, summary: str, created: datetime
    ) -> None:
        """A photo as `cases.add_file` keeps it, with its object in the bucket and its summary made."""
        data = material_data(
            "photo",
            f"фото {material_id}",
            case_id,
            mime="image/jpeg",
            gs_uri=f"gs://bucket/{sub}/{material_id}",
            created=created,
        )
        data["summary"] = summary
        self.store.set(sub, f"{case_module.MATERIALS}/{material_id}", data)

    def sign_out_doc(self, sub: str) -> dict[str, Any] | None:
        return self.store.get(sub, access.SIGN_OUT_PATH)


def state_of(resp: httpx.Response) -> str:
    return str(parse_qs(urlparse(resp.headers["location"]).query)["state"][0])


def prompt_of(resp: httpx.Response) -> set[str]:
    """The values of `prompt` in the Google address the answer redirects to."""
    found = parse_qs(urlparse(resp.headers["location"]).query).get("prompt", [""])
    return set(found[0].split())


def location_path(resp: httpx.Response) -> str:
    return str(urlparse(resp.headers.get("location", "")).path)


def set_cookies(resp: httpx.Response, name: str) -> list[str]:
    return [str(h) for h in resp.headers.get_list("set-cookie") if str(h).startswith(f"{name}=")]


def session_given(resp: httpx.Response) -> bool:
    """The answer sets a value of `mm_session` (not its removal)."""
    return any("max-age=0" not in h.lower() for h in set_cookies(resp, SESSION))


def directives(header: str | None) -> set[str]:
    return {d.strip().lower() for d in (header or "").split(",") if d.strip()}


def norm(text: str) -> str:
    return " ".join(text.replace("ʼ", "'").replace("’", "'").split())


def page_of(resp: httpx.Response) -> Page:
    """A sign-in page as a browser reads it: 200, HTML, no session given."""
    assert resp.status_code == 200, (resp.status_code, resp.headers.get("location"), resp.text[:200])
    assert resp.headers.get("content-type", "").startswith("text/html"), resp.headers.get("content-type")
    assert not session_given(resp), resp.headers.get_list("set-cookie")
    return read_page(resp.text)


def one_button(page: Page) -> tuple[str, str]:
    """(label, href) of the one link-button of a sign-in page; the link stays on the app's host."""
    assert len(page.links) == 1, page.links
    href, label = page.links[0]
    assert href is not None, page.links
    assert urlparse(href).netloc in ("", "testserver"), href
    return label, href


def shows(resp: httpx.Response, text: str, button: str) -> str:
    """The answer is a sign-in page with `text` and one button `button` to `/auth/login`; its href."""
    page = page_of(resp)
    assert norm(text) in norm(page.text), (text, page.text)
    label, href = one_button(page)
    assert label == button, (label, button)
    assert urlparse(href).path == TO_LOGIN, href
    return href


def served_tree(html: str) -> Node:
    tree = _Tree()
    tree.feed(html)
    tree.close()
    return tree.root


def by_id(root: Node, ident: str) -> Node:
    found = [n for n in root.walk() if n.attrs.get("id") == ident]
    assert len(found) == 1, f"the page has {len(found)} elements with id={ident}"
    return found[0]


IMPORT = re.compile(r"""(?:from|import)\s*\(?\s*["'](?:\./|/)([\w.-]+\.js)["']""")


def served_modules(http: TestClient, names: list[str]) -> dict[str, str]:
    """The modules `/<name>` the app serves and every module they import by a path on the app, by name."""
    todo, found = list(names), {}
    while todo:
        current = todo.pop()
        if current in found:
            continue
        resp = http.get(f"/{current}")
        assert resp.status_code == 200, (current, resp.status_code)
        found[current] = str(resp.text)
        todo.extend(IMPORT.findall(found[current]))
    return found


def page_sources(http: TestClient) -> str:
    """The shell `/` and every script it loads, as the browser gets them, one after another."""
    shell = http.get("/")
    assert shell.status_code == 200, (shell.status_code, shell.headers.get("location"))
    scripts = [
        str(n.attrs["src"]).lstrip("/")
        for n in served_tree(shell.text).walk()
        if n.tag == "script" and n.attrs.get("src")
    ]
    return str(shell.text) + "".join(served_modules(http, scripts).values())


def fetch_modules(http: TestClient, folder: Path, name: str) -> None:
    """The module `/<name>` the app serves and the modules it imports, into `folder`, run as ES modules."""
    for module, text in served_modules(http, [name]).items():
        (folder / module).write_text(text, encoding="utf-8")
    (folder / "package.json").write_text('{"type": "module"}', encoding="utf-8")


RUNNER = """import * as help from "./help.js";
const steps = JSON.parse(process.argv[2]);
const out = steps.map((s) => s[0] === "next" ? help.nextSignOut(s[1], s[2]) : help.signOutQuestion(s[1]));
process.stdout.write(JSON.stringify(out));
"""


def run_help(http: TestClient, folder: Path, steps: list[list[Any]]) -> list[Any]:
    """The `help.js` the app serves, run in Node: `["next", state, event]` -> `nextSignOut(state, event)`,
    `["question", email]` -> `signOutQuestion(email)`."""
    node = shutil.which("node")
    assert node is not None, "node is needed to run the page's help.js"
    fetch_modules(http, folder, "help.js")
    runner = folder / "run_help.js"
    runner.write_text(RUNNER, encoding="utf-8")
    done = subprocess.run(
        [node, str(runner), json.dumps(steps)], capture_output=True, text=True, check=True, timeout=30
    )
    result: list[Any] = json.loads(done.stdout)
    return result
