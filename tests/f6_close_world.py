"""Test helpers of the integration tests that close the feature f6-tools (its acceptance criteria): the whole
app as deployed, with the real tool loop and every real JSON task of `AI` over one stand-in `google-genai`
client, the real `GoogleWork` over a stand-in Google that keeps what was written, a stand-in Cloud Storage
(`Files`) and a stand-in speaker.

Written by the slice tester (mode block) from the feature artifact `.engine/architecture/feature/f6-tools.md`,
the journeys J-1, J-2, J-3 it cites and the public signatures, without the code.

- `NOW` is Monday 10 November 2036, 10:07 Berlin (09:07Z): ahead of the wall clock, so a deadline the app
  derives from its own clock is not already past. Europe/Berlin is UTC+1 in November. The week is Monday 10 –
  Sunday 16 November.
- Every model task gets a model of its own name (`Config.models[task] = ModelChoice(task)`), so the stand-in
  client knows which task a call is: a call that declares tools answers the next planned function call; any
  other call answers what the test put under its task in `TaskModel.answers` (JSON, or plain text for
  `transcribe`).
- Google keeps its state: a list answers what is there now (events inside `timeMin`–`timeMax`, ordered by
  start; completed tasks as well unless the request says `showCompleted=false`, as the Tasks API does), a
  DELETE removes, a PATCH changes the fields it names.
"""

import json
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import httpx
import requests
from fastapi.testclient import TestClient
from google.auth.transport.requests import AuthorizedSession
from google.genai import types
from google.oauth2.credentials import Credentials

from mamamemory import access, assistant
from mamamemory import cases as case_module
from mamamemory.access import Session
from mamamemory.config import DEFAULT_MODELS, SCOPES, Config, ModelChoice
from mamamemory.errors import LoginExpired
from mamamemory.http.app import create_app
from mamamemory.integrations.ai import AI
from mamamemory.integrations.files import Files
from mamamemory.integrations.google_auth import GoogleAuth, Tokens
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.integrations.store import InMemoryStore
from mamamemory.integrations.tts import Speaker
from tests.f6_tools_world import BERLIN, BROKEN_500, EVENTS_PATH, FLAG, NOW, SUB_B, TASKS_PATH, YES_NO
from tests.note_to_case_world import listed_number
from tests.read_aloud_world import FakeSpeaker
from tests.show_document_world import ReadingFiles, material_data
from tests.test_one_task_google_work import Answer, Transport, body_of, path, query
from tests.test_one_task_http import MAMA, SUB, FakeGoogle
from tests.test_one_task_http import Clock as AppClock
from tests.test_one_task_planning import make_config

JPEG = b"\xff\xd8\xff\xe0-a-photo-of-the-blood-test-"
PDF = b"%PDF-1.4\n-a-letter-of-the-bank-\n%%EOF"
NOT_FOUND = {"error": {"code": 404, "message": "Not Found"}}


def task(task_id: str, title: str, due: date | None = None, status: str = "needsAction") -> dict[str, Any]:
    """A Google Task as the Tasks API answers it; `due` is the date at midnight UTC."""
    item: dict[str, Any] = {"kind": "tasks#task", "id": task_id, "title": title, "status": status}
    if due is not None:
        item["due"] = f"{due.isoformat()}T00:00:00.000Z"
    return item


def event(event_id: str, title: str, start_local: str, end_local: str) -> dict[str, Any]:
    """A timed event; times are Berlin local with their offset (`2036-11-11T14:00:00+01:00`)."""
    return {
        "id": event_id,
        "status": "confirmed",
        "summary": title,
        "start": {"dateTime": start_local, "timeZone": BERLIN},
        "end": {"dateTime": end_local, "timeZone": BERLIN},
    }


def _instant(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)


class LiveGoogle:
    """Tasks and Calendar of one account on one transport, as Google keeps them. `down` names the lists
    (`"events"`, `"tasks"`) that answer 500. Every request is recorded in `transport.sent`."""

    def __init__(self, tasks: list[dict[str, Any]], events: list[dict[str, Any]]) -> None:
        self.tasks = [dict(t) for t in tasks]
        self.events = [dict(e) for e in events]
        self.down: set[str] = set()
        self.transport = Transport(self.route)

    def route(self, request: requests.PreparedRequest) -> Answer:
        where, method = path(request), str(request.method)
        if where.endswith("/settings/timezone"):
            return 200, {"kind": "calendar#setting", "id": "timezone", "value": BERLIN}
        if method == "GET" and where == TASKS_PATH:
            return self._task_list(request)
        if method == "GET" and where == EVENTS_PATH:
            return self._event_list(request)
        for prefix, items in ((TASKS_PATH + "/", self.tasks), (EVENTS_PATH + "/", self.events)):
            if where.startswith(prefix):
                found = [item for item in items if item["id"] == where[len(prefix) :]]
                if not found:
                    return 404, NOT_FOUND
                if method == "DELETE":
                    items.remove(found[0])
                    return 204, {}
                if method in ("PATCH", "PUT"):
                    found[0].update(body_of(request))
                return 200, dict(found[0])
        return 404, NOT_FOUND

    def _task_list(self, request: requests.PreparedRequest) -> Answer:
        if "tasks" in self.down:
            return BROKEN_500
        with_completed = query(request).get("showCompleted", ["true"])[0].lower() != "false"
        shown = [t for t in self.tasks if with_completed or t.get("status") != "completed"]
        return 200, {"kind": "tasks#tasks", "items": [dict(t) for t in shown]}

    def _event_list(self, request: requests.PreparedRequest) -> Answer:
        if "events" in self.down:
            return BROKEN_500
        asked = query(request)
        low = _instant(asked.get("timeMin", [None])[0])
        high = _instant(asked.get("timeMax", [None])[0])

        def start(item: dict[str, Any]) -> datetime:
            return datetime.fromisoformat(item["start"]["dateTime"])

        def end(item: dict[str, Any]) -> datetime:
            return datetime.fromisoformat(item["end"]["dateTime"])

        inside = [
            dict(e)
            for e in self.events
            if (high is None or start(e) < high) and (low is None or end(e) > low)
        ]
        inside.sort(key=start)
        return 200, {"kind": "calendar#events", "timeZone": BERLIN, "items": inside}

    def writes(self) -> list[tuple[str, str, Any]]:
        """Every request that is not a read: method, path and JSON body."""
        return [
            (str(r.method), path(r), body_of(r) if r.body else None)
            for r in self.transport.sent
            if r.method != "GET"
        ]

    def task_titles(self) -> list[str]:
        """The titles of the tasks that are still open in Google."""
        return [str(t["title"]) for t in self.tasks if t.get("status") != "completed"]

    def work(self) -> GoogleWork:
        session = AuthorizedSession(Credentials("at-test"))
        session.mount("https://tasks.googleapis.com/", self.transport)
        session.mount("https://www.googleapis.com/", self.transport)
        return GoogleWork(session, call_timeout_s=10, deadline=NOW + timedelta(days=1), now=AppClock(NOW))


# --- the stand-in google-genai client ----------------------------------------------------------------------


def _config_of(args: tuple[Any, ...], kwargs: dict[str, Any]) -> types.GenerateContentConfig | None:
    config = kwargs.get("config", args[2] if len(args) > 2 else None)
    if isinstance(config, dict):
        config = types.GenerateContentConfig.model_validate(config)
    return cast(types.GenerateContentConfig | None, config)


def _response(part: types.Part) -> types.GenerateContentResponse:
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=[part]))]
    )


def text_of(contents: Any) -> str:
    """The text parts of what was sent to the model, joined by new lines."""
    if contents is None:
        return ""
    if isinstance(contents, str):
        return contents
    if isinstance(contents, list | tuple):
        return "\n".join(text_of(c) for c in contents)
    if isinstance(contents, types.Content):
        return text_of(list(contents.parts or []))
    if isinstance(contents, types.Part):
        return contents.text or ""
    if isinstance(contents, dict):
        return text_of(contents.get("parts") or contents.get("text"))
    return ""


Answering = dict[str, Any] | str | Callable[[str], dict[str, Any] | str]


class TaskModel:
    """`client.models.generate_content` of every task. A call that declares tools answers the next planned
    function call (with nothing planned — an empty text); its config is kept in `tool_configs`. Any other call
    answers `answers[<its model, the task's name>]`: a dict as JSON, a string as plain text, a callable of the
    prompt; a task with nothing put there answers `{}`. Every prompt is kept in `asked[task]`."""

    def __init__(self) -> None:
        self.models = self
        self.planned: list[types.Part] = []
        self.tool_configs: list[types.GenerateContentConfig] = []
        self.answers: dict[str, Answering] = {"route": {"intent": "other"}}
        self.asked: dict[str, list[str]] = {}
        self.calls = 0

    def plan(self, name: str, args: dict[str, Any]) -> None:
        self.calls += 1
        self.planned.append(
            types.Part(function_call=types.FunctionCall(id=f"c-{self.calls}", name=name, args=args))
        )

    def pick(self, name: str | None) -> None:
        """`classify_case` names the case `name` of the numbered list in its prompt (`None` — no case)."""

        def answer(prompt: str) -> dict[str, Any]:
            return {"number": None if name is None else listed_number(prompt, name)}

        self.answers["classify_case"] = answer

    def generate_content(self, *args: Any, **kwargs: Any) -> types.GenerateContentResponse:
        config = _config_of(args, kwargs)
        if config is not None and config.tools:
            self.tool_configs.append(config)
            return _response(self.planned.pop(0) if self.planned else types.Part(text=""))
        task_name = str(kwargs.get("model", args[0] if args else ""))
        prompt = text_of(kwargs.get("contents", args[1] if len(args) > 1 else None))
        self.asked.setdefault(task_name, []).append(prompt)
        answer = self.answers.get(task_name, {})
        if callable(answer):
            answer = answer(prompt)
        if isinstance(answer, str):
            return _response(types.Part(text=answer))
        return _response(types.Part(text=json.dumps(answer, ensure_ascii=False)))

    def declared(self, index: int = 0) -> list[str]:
        """The names of the functions declared to the model in its `index`-th tool call."""
        names: list[str] = []
        for tool in self.tool_configs[index].tools or []:
            declarations = getattr(tool, "function_declarations", None) or []
            names.extend(str(d.name) for d in declarations)
        return names


def task_config() -> Config:
    """The test config as deployed (`use_tasks` on, as `load_config` sets it), every task its own model."""
    return replace(make_config(), use_tasks=True, models={name: ModelChoice(name) for name in DEFAULT_MODELS})


# --- the app ----------------------------------------------------------------------------------------------


class CloseApp:
    """The app at `NOW` with the real `AI` over `TaskModel`, one `LiveGoogle` per account (`SUB` mama,
    `SUB_B`), a stand-in `Files` and speaker. `flags` holds the accounts whose `settings/use_tools` is on;
    an account in `expired` has lost its Google sign-in (building its calendar raises `LoginExpired`)."""

    def __init__(
        self,
        google: LiveGoogle | None = None,
        *,
        flags: tuple[str, ...] = (SUB,),
        google_b: LiveGoogle | None = None,
    ) -> None:
        self.config = task_config()
        self.store = InMemoryStore()
        self.model = TaskModel()
        self.ai = AI(lambda: self.model, self.config)
        self.google = google or LiveGoogle([], [])
        self.google_b = google_b or LiveGoogle([], [])
        self.works = {SUB: self.google.work(), SUB_B: self.google_b.work()}
        self.expired: set[str] = set()
        self.files = ReadingFiles()
        self.speaker = FakeSpeaker()
        for sub in (SUB, SUB_B):
            self.store.set(
                sub,
                access.TOKENS_PATH,
                access.tokens_document(
                    Tokens(
                        access_token="at-1", refresh_token="rt-1", id_token="idt-1", scopes=frozenset(SCOPES)
                    ),
                    NOW,
                ),
            )
            self.store.set(sub, assistant.GUIDE_PATH, {"shown": "2036-11-01T09:00:00+00:00"})
        for sub in flags:
            self.store.set(sub, FLAG, {"on": True})
        self.app = create_app(
            self.config,
            self.store,
            cast(GoogleAuth, FakeGoogle()),
            AppClock(NOW),
            ai=self.ai,
            calendar=self.calendar_of,
            files=cast(Files, self.files),
            speaker=cast(Speaker, self.speaker),
        )
        self.client = self.signed_in(SUB, MAMA)
        self.client_b = self.signed_in(SUB_B, "second@example.com")

    def calendar_of(self, session: Session, started: datetime) -> GoogleWork:
        if session.account_id in self.expired:
            raise LoginExpired("the Google sign-in of this account has run out")
        return self.works[session.account_id]

    def signed_in(self, sub: str, email: str) -> TestClient:
        client = TestClient(
            self.app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        client.cookies.set(
            "mm_session", access.session_cookie_value(sub, email, NOW, key=self.config.session_key)
        )
        return client

    def session(self, sub: str = SUB) -> Session:
        return Session(account_id=sub, google_credentials=lambda: Credentials("at-test"))

    # --- the routes

    def post(
        self,
        text: str,
        message_id: str,
        reply_to: dict[str, Any] | None = None,
        client: TestClient | None = None,
    ) -> httpx.Response:
        sent = None
        if reply_to is not None:
            sent = {
                "kind": reply_to["kind"],
                "id": reply_to["id"],
                "fingerprint": reply_to.get("fingerprint"),
            }
        resp: httpx.Response = (client or self.client).post(
            "/api/message", json={"text": text, "reply_to": sent, "message_id": message_id}
        )
        return resp

    def message(
        self,
        text: str,
        message_id: str,
        reply_to: dict[str, Any] | None = None,
        client: TestClient | None = None,
    ) -> dict[str, Any]:
        resp = self.post(text, message_id, reply_to, client)
        assert resp.status_code == 200, resp.text
        body: dict[str, Any] = resp.json()
        return body

    def say(self, question: dict[str, Any], text: str, message_id: str) -> dict[str, Any]:
        """Words under a question on the screen: the message carries it as `reply_to`."""
        return self.message(text, message_id, reply_to=question)

    def button(self, question: dict[str, Any], answer: str) -> dict[str, Any]:
        resp = self.client.post("/api/action/answer", json={"action_id": question["id"], "answer": answer})
        assert resp.status_code == 200, resp.text
        body: dict[str, Any] = resp.json()
        return body

    def press_document(self, question: dict[str, Any], material_id: str) -> dict[str, Any]:
        resp = self.client.post(
            "/api/document/answer", json={"question_id": question["id"], "material_id": material_id}
        )
        assert resp.status_code == 200, resp.text
        body: dict[str, Any] = resp.json()
        return body

    def open(self) -> dict[str, Any]:
        resp = self.client.get("/api/open")
        assert resp.status_code == 200, resp.text
        body: dict[str, Any] = resp.json()
        return body

    # --- cases and their materials, as F3 keeps them

    def put_case(self, case_id: str, name: str, account: str = SUB) -> None:
        data = {"name": name, "description": "", "created": "2036-11-01T08:00:00+00:00", "stale": False}
        self.store.set(account, f"{case_module.CASES}/{case_id}", data)

    def put_document(
        self,
        material_id: str,
        case_id: str | None,
        created: datetime,
        *,
        data: bytes = JPEG,
        mime: str = "image/jpeg",
        kind: str = "photo",
        summary: str | None = None,
        account: str = SUB,
    ) -> None:
        """A photo or file as `cases.add_file` keeps it, its original in the stand-in `Files`."""
        uri = self.files.put(account, material_id, data, mime)
        record = material_data(kind, f"текст {material_id}", case_id, mime=mime, gs_uri=uri, created=created)
        if summary is not None:
            record["summary"] = summary
        self.store.set(account, f"{case_module.MATERIALS}/{material_id}", record)

    def put_note(self, material_id: str, case_id: str, text: str, created: datetime) -> None:
        record = material_data("note", text, case_id, mime=None, gs_uri=None, created=created)
        self.store.set(SUB, f"{case_module.MATERIALS}/{material_id}", record)


def action(reply: dict[str, Any]) -> dict[str, Any]:
    """The action question of a reply as the page gets it: kind `action`, buttons «так» «ні»."""
    question = reply.get("question")
    assert question is not None, reply
    assert question["kind"] == "action", reply
    assert reply.get("choices") == YES_NO, reply
    found: dict[str, Any] = question
    return found


def card_rows(reply: dict[str, Any]) -> list[tuple[str | None, list[tuple[str | None, str, str | None]]]]:
    """The card of a reply as the page draws it: each section's heading and its rows (time, text, note)."""
    card = reply.get("card")
    assert card is not None, reply
    return [
        (
            section.get("heading"),
            [(item.get("time"), str(item["text"]), item.get("note")) for item in section["items"]],
        )
        for section in card["sections"]
    ]


# --- the page's own scripts, run in Node --------------------------------------------------------------------

IMPORT = re.compile(r"""(?:from|import)\s*["'](?:\./|/)([\w.-]+\.js)["']""")
PAGE_RUNNER = Path(__file__).with_name("f6_close_page.mjs")


def served_modules(client: TestClient, folder: Path, entry: str) -> None:
    """`entry` as the app serves it, and every module it imports from the app, written into `folder`."""
    waiting, seen = [entry], set()
    while waiting:
        name = waiting.pop()
        if name in seen:
            continue
        seen.add(name)
        resp = client.get(f"/{name}")
        assert resp.status_code == 200, (name, resp.status_code)
        text = re.sub(r"""(["'])/([\w.-]+\.js)\1""", r"\1./\2\1", resp.text)
        (folder / name).write_text(text, encoding="utf-8")
        waiting.extend(IMPORT.findall(resp.text))


def full_screen(client: TestClient, folder: Path, document: dict[str, Any]) -> dict[str, Any]:
    """The served `documents.js` in a fake page: the block of `document`, a press on «Відкрити на весь екран»
    (opening it with `openDocument`), then on «Закрити». The page's `fetch` answers as the app answers a HEAD
    of the document's address. What the page showed at each step, as `f6_close_page.mjs` reports it."""
    node = shutil.which("node")
    assert node is not None, "node is needed to run the page's documents.js"
    served_modules(client, folder, "documents.js")
    shell = client.get("/")
    (folder / "index.html").write_text(shell.text if shell.status_code == 200 else "", encoding="utf-8")
    head = client.head(f"/api/files/{document['material_id']}")
    done = subprocess.run(
        [node, str(PAGE_RUNNER), str(folder), json.dumps(document), str(head.status_code)],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert done.returncode == 0, done.stderr
    result: dict[str, Any] = json.loads(done.stdout)
    return result
