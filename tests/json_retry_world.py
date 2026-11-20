"""Test helpers of the slice json-retry: a scripted `google-genai` client behind the real `AI`, the
two JSON calls (`generate_json`, `generate_json_with_file`), the journal's `"event": "model"` lines,
and the owner's case through `/api/message` (Seam 2).

Written by the slice tester from the sealed contract `.engine/slices/json-retry.md`, without the code.
The fake client is the one of `tests.tools_loop_world`: it records every `generate_content` call
(model, a copy of the contents, config). A step of a script is a dict (answered as its JSON text), a
str (answered as that text as it stands: not JSON) or an exception (raised on that call). After the
script every call is answered `AFTER`, so a third call shows up as a count, never as a hang.

The owner's case runs the app `create_app` builds, with the real `AI` over the fake client. The app
derives the request's deadline from its own clock (`create_app(now=…)`), so `FUTURE_NOW` — Monday
10 November 2036, 10:07 Berlin (09:07Z), ahead of the wall clock — gives a deadline not yet passed,
and `PAST_NOW` — Monday 9 November 2026, 10:07 Berlin, behind the wall clock — one already passed.
Europe/Berlin is UTC+1 in November.
"""

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from google.genai import errors, types
from google.oauth2.credentials import Credentials

from mamamemory import access, planning
from mamamemory.access import Session
from mamamemory.config import SCOPES
from mamamemory.http.app import create_app
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_auth import GoogleAuth, Tokens
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Question
from tests.google_tasks_world import TasksCalendar
from tests.several_tasks_world import TasksAI, task
from tests.test_one_task_http import MAMA, SUB, FakeGoogle
from tests.test_one_task_planning import make_config
from tests.tools_loop_world import FakeClient, real_ai
from tests.when_answer_all_world import answer as when_answer

Step = dict[str, Any] | str | Exception

SCHEMA: dict[str, Any] = {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]}
FIRST: dict[str, Any] = {"n": 1}
SECOND: dict[str, Any] = {"n": 2}
AFTER: dict[str, Any] = {"n": 99}
NOT_JSON = "це не JSON"
PROMPT = "СЕКРЕТНА підказка: зателефонувати Шмідту, код Schmidt-7781"
SECRETS = ("СЕКРЕТНА", "підказка", "Шмідту", "Schmidt-7781")
GS_URI = "gs://mamamemory-files/acc-1/m-1"
MIME = "image/png"
FAILED = "Не вдалося, спробуйте ще раз."


def server_error(code: int = 504) -> errors.ServerError:
    """A Vertex 5xx; 504 is the probe's `DEADLINE_EXCEEDED`."""
    status = {500: "INTERNAL", 503: "UNAVAILABLE", 504: "DEADLINE_EXCEEDED"}.get(code, "INTERNAL")
    return errors.ServerError(code, {"error": {"code": code, "message": "server side", "status": status}})


def client_error(code: int = 400) -> errors.ClientError:
    status = {400: "INVALID_ARGUMENT", 429: "RESOURCE_EXHAUSTED"}.get(code, "INVALID_ARGUMENT")
    return errors.ClientError(code, {"error": {"code": code, "message": "client side", "status": status}})


def reply_of(value: dict[str, Any] | str) -> types.GenerateContentResponse:
    """A model answer whose one text part is `value` (a dict as its JSON text, a str as it stands)."""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=[types.Part(text=text)]))]
    )


def steps(*script: Step) -> Callable[[int], types.GenerateContentResponse]:
    """The n-th call gets the n-th step (raised when it is an exception); every later call gets `AFTER`."""

    def run(n: int) -> types.GenerateContentResponse:
        step: Step = script[n] if n < len(script) else AFTER
        if isinstance(step, Exception):
            raise step
        return reply_of(step)

    return run


@dataclass(frozen=True)
class Method:
    """One of the two JSON calls of `AI`, with the task type it is called with."""

    name: str
    task_type: str
    call: Callable[[AI], dict[str, Any]]


def _json(ai: AI) -> dict[str, Any]:
    return ai.generate_json("parse_when", PROMPT, SCHEMA)


def _with_file(ai: AI) -> dict[str, Any]:
    return ai.generate_json_with_file("read_file", PROMPT, SCHEMA, GS_URI, MIME)


METHODS = (
    Method("generate_json", "parse_when", _json),
    Method("generate_json_with_file", "read_file", _with_file),
)


def scripted_ai(*script: Step) -> tuple[AI, FakeClient]:
    """The real `AI` (the test config) over the fake client answering `script`."""
    return real_ai(steps(*script))


def _objects(lines: Iterable[str]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for line in lines:
        start = line.find("{")
        if start < 0:
            continue
        try:
            parsed = json.loads(line[start:])
        except ValueError:
            continue
        if isinstance(parsed, dict):
            found.append(parsed)
    return found


def model_lines(capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture) -> list[dict[str, Any]]:
    """The JSON lines with `"event": "model"` written since the last read: the printed ones when there are
    any, else the logging records. Reading empties the printed channel and the records."""
    out, err = capsys.readouterr()
    printed = [line for line in _objects((out + err).splitlines()) if line.get("event") == "model"]
    recorded = [
        line
        for line in _objects(record.getMessage() for record in caplog.records)
        if line.get("event") == "model"
    ]
    caplog.clear()
    return printed or recorded


def retried(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [line for line in lines if line.get("kind") == "retried"]


# --- the owner's case through /api/message (Seam 2) -----------------------------------------------

TITLE = "подзвонити нотаріусу"
FUTURE_NOW = datetime(2036, 11, 10, 9, 7, tzinfo=UTC)
PAST_NOW = datetime(2026, 11, 9, 9, 7, tzinfo=UTC)


class OwnerCase:
    """One account (`SUB`) signed in; a draft whose one task has no time, so the question is «коли?»; the app
    with the real `AI` over the fake client, its clock standing at `now`."""

    def __init__(self, now: datetime, *script: Step) -> None:
        self.now = now
        self.config = make_config()
        self.store = InMemoryStore()
        self.store.set(
            SUB,
            access.TOKENS_PATH,
            access.tokens_document(
                Tokens(access_token="at-1", refresh_token="rt-1", id_token="idt-1", scopes=frozenset(SCOPES)),
                now,
            ),
        )
        self.calendar = TasksCalendar(honour_409=True)
        self.ai, self.client = scripted_ai(*script)
        app = create_app(
            self.config,
            self.store,
            cast(GoogleAuth, FakeGoogle()),
            lambda: self.now,
            ai=self.ai,
            calendar=lambda session, started: cast(GoogleWork, self.calendar),
        )
        self.http = TestClient(
            app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        self.http.cookies.set(
            "mm_session", access.session_cookie_value(SUB, MAMA, now, key=self.config.session_key)
        )

    def ask_when(self) -> Question:
        """The task parse (a stand-in, not the fake client) gives one task with no time and no duration."""
        reply = planning.start(
            Session(account_id=SUB, google_credentials=lambda: Credentials("at-test")),
            f"додай задачу {TITLE}",
            ai=cast(AI, TasksAI(task(TITLE, duration_min=None))),
            calendar=cast(GoogleWork, self.calendar),
            store=self.store,
            now=self.now,
            config=self.config,
            week=False,
        )
        assert reply.question is not None and reply.question.kind == "when", reply
        return reply.question

    def answer(self, text: str, question: Question) -> dict[str, Any]:
        resp = self.http.post(
            "/api/message",
            json={
                "text": text,
                "reply_to": {"kind": question.kind, "id": question.id, "fingerprint": None},
                "message_id": "m-json-retry",
            },
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert isinstance(body, dict), body
        return body


def parsed_when(day: str, start_local: str) -> dict[str, Any]:
    """The `parse_when` answer: the asked task at `start_local` on `day`, nothing else."""
    return when_answer(day=day, start_local=start_local)
