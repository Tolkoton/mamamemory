"""Test helpers of the integration tests of the feature f6-tools: the whole app as deployed, with the real
tool loop (`AI.run_tools` over a stand-in `google-genai` client), the real `GoogleWork` over a stand-in
Google (both hosts, one transport) and the page's own `/stale.js` run in Node.

Written by the slice tester (mode block) from the feature artifact `.engine/architecture/feature/f6-tools.md`
and the public signatures, without the code. `NOW` is Monday 10 November 2036, 10:07 Berlin (09:07Z): a
date ahead of the wall clock, so a deadline the app derives from its own clock is not already past.
Europe/Berlin is UTC+1 in November.
"""

import json
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import requests
from fastapi.testclient import TestClient
from google.auth.transport.requests import AuthorizedSession
from google.genai import types
from google.oauth2.credentials import Credentials

from mamamemory import access
from mamamemory.config import SCOPES, Config
from mamamemory.http.app import create_app
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_auth import GoogleAuth, Tokens
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.integrations.store import InMemoryStore
from tests.test_one_task_google_work import Answer, Transport, body_of, path, query
from tests.test_one_task_http import MAMA, SUB, FakeGoogle
from tests.test_one_task_http import Clock as AppClock
from tests.test_one_task_planning import make_config

NOW = datetime(2036, 11, 10, 9, 7, tzinfo=UTC)
SUB_B = "2000000000000000002"
FLAG = "settings/use_tools"
BERLIN = "Europe/Berlin"
TASKS_PATH = "/tasks/v1/lists/@default/tasks"
EVENTS_PATH = "/calendar/v3/calendars/primary/events"
YES_NO = ["так", "ні"]
FAILED = "Не вдалося змінити, спробуйте ще раз."
BROKEN_500: Answer = (500, {"error": {"code": 500, "message": "Backend Error"}})


def google_task(task_id: str, title: str) -> dict[str, Any]:
    return {"kind": "tasks#task", "id": task_id, "title": title, "status": "needsAction"}


def google_event(event_id: str, title: str, start_local: str, end_local: str) -> dict[str, Any]:
    """A timed event; times are Berlin local with their offset (`2036-11-11T14:00:00+01:00`)."""
    return {
        "id": event_id,
        "status": "confirmed",
        "summary": title,
        "start": {"dateTime": start_local, "timeZone": BERLIN},
        "end": {"dateTime": end_local, "timeZone": BERLIN},
    }


# Tuesday 11 November 2036, 14:00-15:00 Berlin.
DOCTOR_TUE = google_event("e-1", "Лікар", "2036-11-11T14:00:00+01:00", "2036-11-11T15:00:00+01:00")


class StandInGoogle:
    """Tasks and Calendar on one transport. Lists answer what the test put there; a write answers 204 / 200,
    or once what `fail[(method, id)]` holds. Every request is recorded in `transport.sent`."""

    def __init__(self, tasks: list[dict[str, Any]], events: list[dict[str, Any]]) -> None:
        self.tasks = tasks
        self.events = events
        self.fail: dict[tuple[str, str], Answer] = {}
        self.transport = Transport(self.route)

    def route(self, request: requests.PreparedRequest) -> Answer:
        where, method = path(request), str(request.method)
        if where.endswith("/settings/timezone"):
            return 200, {"kind": "calendar#setting", "id": "timezone", "value": BERLIN}
        if method == "GET" and where == TASKS_PATH:
            return 200, {"kind": "tasks#tasks", "items": list(self.tasks)}
        if method == "GET" and where == EVENTS_PATH:
            return 200, {"kind": "calendar#events", "timeZone": BERLIN, "items": list(self.events)}
        for prefix, items in ((TASKS_PATH + "/", self.tasks), (EVENTS_PATH + "/", self.events)):
            if where.startswith(prefix):
                item_id = where[len(prefix) :]
                failure = self.fail.pop((method, item_id), None)
                if failure is not None:
                    return failure
                if method == "DELETE":
                    return 204, {}
                found = [item for item in items if item["id"] == item_id]
                return (200, found[0]) if found else (404, {"error": {"code": 404}})
        return 404, {"error": {"code": 404, "message": "Not Found"}}

    def writes(self) -> list[tuple[str, str, Any]]:
        """Every request that is not a read: method, path and JSON body."""
        return [
            (str(r.method), path(r), body_of(r) if r.body else None)
            for r in self.transport.sent
            if r.method != "GET"
        ]

    def queries(self, method: str, where_prefix: str) -> list[dict[str, list[str]]]:
        return [
            query(r) for r in self.transport.sent if r.method == method and path(r).startswith(where_prefix)
        ]

    def work(self) -> GoogleWork:
        session = AuthorizedSession(Credentials("at-test"))
        session.mount("https://tasks.googleapis.com/", self.transport)
        session.mount("https://www.googleapis.com/", self.transport)
        return GoogleWork(session, call_timeout_s=10, deadline=NOW + timedelta(days=1), now=AppClock(NOW))


# --- a stand-in google-genai client for the real AI ------------------------------------------------------


def _config_of(args: tuple[Any, ...], kwargs: dict[str, Any]) -> types.GenerateContentConfig | None:
    config = kwargs.get("config", args[2] if len(args) > 2 else None)
    if isinstance(config, dict):
        config = types.GenerateContentConfig.model_validate(config)
    return cast(types.GenerateContentConfig | None, config)


def _response(part: types.Part) -> types.GenerateContentResponse:
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=[part]))]
    )


class Model:
    """A call that declares tools answers the next planned function call (then plain text); any other call
    (a JSON task) answers `{"intent": "schedule"}`. The configs of the tool calls are kept."""

    def __init__(self) -> None:
        self.planned: list[types.Part] = []
        self.tool_configs: list[types.GenerateContentConfig] = []
        self.models = self

    def plan(self, name: str, args: dict[str, Any]) -> None:
        number = len(self.planned) + len(self.tool_configs)
        self.planned.append(
            types.Part(function_call=types.FunctionCall(id=f"c-{number}", name=name, args=args))
        )

    def generate_content(self, *args: Any, **kwargs: Any) -> types.GenerateContentResponse:
        config = _config_of(args, kwargs)
        if config is not None and config.tools:
            self.tool_configs.append(config)
            return _response(self.planned.pop(0) if self.planned else types.Part(text="Готово."))
        return _response(types.Part(text=json.dumps({"intent": "schedule"})))

    def declared(self, index: int = 0) -> list[str]:
        """The names of the functions declared to the model in its `index`-th tool call."""
        names: list[str] = []
        for tool in self.tool_configs[index].tools or []:
            declarations = getattr(tool, "function_declarations", None) or []
            names.extend(str(d.name) for d in declarations)
        return names


# --- the app ----------------------------------------------------------------------------------------------


class F6App:
    """The app with `ai` (the real `AI` over `Model` unless given), one stand-in Google per account; the
    accounts are `SUB` (mama) and `SUB_B`; `flags` holds the accounts whose `settings/use_tools` is on."""

    def __init__(
        self,
        google: StandInGoogle,
        *,
        ai: Any = None,
        flags: tuple[str, ...] = (SUB,),
        google_b: StandInGoogle | None = None,
    ) -> None:
        self.config: Config = make_config()
        self.store = InMemoryStore()
        self.model = Model()
        self.ai = ai if ai is not None else AI(lambda: self.model, self.config)
        self.google = google
        self.work = google.work()
        self.work_b = (google_b or StandInGoogle([], [])).work()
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
        for sub in flags:
            self.store.set(sub, FLAG, {"on": True})
        self.app = create_app(
            self.config,
            self.store,
            cast(GoogleAuth, FakeGoogle()),
            AppClock(NOW),
            ai=cast(AI, self.ai),
            calendar=lambda session, started: self.work if session.account_id == SUB else self.work_b,
        )
        self.client = self.signed_in(SUB, MAMA)
        self.client_b = self.signed_in(SUB_B, "second@example.com")

    def signed_in(self, sub: str, email: str) -> TestClient:
        client = TestClient(
            self.app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        client.cookies.set(
            "mm_session", access.session_cookie_value(sub, email, NOW, key=self.config.session_key)
        )
        return client

    def message(
        self,
        text: str,
        message_id: str,
        reply_to: dict[str, Any] | None = None,
        client: TestClient | None = None,
    ) -> dict[str, Any]:
        sent = None
        if reply_to is not None:
            sent = {
                "kind": reply_to["kind"],
                "id": reply_to["id"],
                "fingerprint": reply_to.get("fingerprint"),
            }
        resp = (client or self.client).post(
            "/api/message", json={"text": text, "reply_to": sent, "message_id": message_id}
        )
        assert resp.status_code == 200, resp.text
        body: dict[str, Any] = resp.json()
        return body

    def button(self, question: dict[str, Any], answer: str) -> dict[str, Any]:
        resp = self.client.post("/api/action/answer", json={"action_id": question["id"], "answer": answer})
        assert resp.status_code == 200, resp.text
        body: dict[str, Any] = resp.json()
        return body


def action(reply: dict[str, Any]) -> dict[str, Any]:
    """The action question of a reply as the page gets it: kind `action`, buttons «так» «ні»."""
    question = reply.get("question")
    assert question is not None, reply
    assert question["kind"] == "action", reply
    assert reply.get("choices") == YES_NO, reply
    found: dict[str, Any] = question
    return found


def pending_texts(client: TestClient, folder: Path, texts: list[str]) -> list[str]:
    """`pendingText` of the `/stale.js` the app serves, run in Node on each text."""
    node = shutil.which("node")
    assert node is not None, "node is needed to run the page's stale.js"
    resp = client.get("/stale.js")
    assert resp.status_code == 200, resp.status_code
    (folder / "stale.mjs").write_text(resp.text, encoding="utf-8")
    runner = folder / "run.mjs"
    runner.write_text(
        'import { pendingText } from "./stale.mjs";\n'
        "const texts = JSON.parse(process.argv[2]);\n"
        "process.stdout.write(JSON.stringify(texts.map((t) => pendingText(t))));\n",
        encoding="utf-8",
    )
    done = subprocess.run(
        [node, str(runner), json.dumps(texts)], capture_output=True, text=True, check=True, timeout=30
    )
    result: list[str] = json.loads(done.stdout)
    return result
