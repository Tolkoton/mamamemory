"""Test helpers of the slice turn-trace: the whole app with the real `AI` over a stand-in `google-genai`
client and the real `GoogleWork` over a stand-in Google (the f6-tools close world), the journal's JSON lines,
and the ways the tests break or switch off the trace.

Written by the slice tester from the sealed contract `.engine/slices/turn-trace.md`, without the code.

- `NOW` is Monday 10 November 2036, 10:07 Berlin (09:07Z): ahead of the wall clock, so the request's deadline
  the app derives from its own clock is not already past. Europe/Berlin is UTC+1 in November.
- Every model task `t` gets the model `m-t` (`MODEL_PREFIX`), so a call's model differs from its task type and
  the stand-in client still knows the task: a call that declares tools answers the next planned function call
  (nothing planned — an empty text, the loop stays silent); any other call answers `answers[t]`; a task in
  `fail` raises that exception. Every call's model is kept, in order, in `seen`.
- The callers reach the trace through the module (`trace.step(...)`, `trace.call(...)`, as the contract writes
  them), so a test may stand in for one of its functions: `broken_step` passes the real `step` an input that
  cannot be copied (an exception inside the trace), `broken_emit` the real `emit` a kind that cannot be
  written, `no_trace` puts a do-nothing function in place of each (the app as without the trace).
"""

import contextlib
import copy
import json
from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import datetime
from typing import Any, cast

import httpx
import pytest
from fastapi.testclient import TestClient
from google.genai import types
from google.oauth2.credentials import Credentials

from mamamemory import access, assistant, planning, trace
from mamamemory import cases as case_module
from mamamemory.access import Session
from mamamemory.config import DEFAULT_MODELS, SCOPES, Config, ModelChoice
from mamamemory.http.app import create_app
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_auth import GoogleAuth, Tokens
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.integrations.store import Decide, InMemoryStore
from mamamemory.replies import Question
from tests.f6_close_world import LiveGoogle, TaskModel
from tests.f6_tools_world import FLAG, NOW
from tests.google_tasks_world import TasksCalendar
from tests.json_retry_world import Step, steps
from tests.several_tasks_world import TasksAI, task
from tests.test_one_task_http import MAMA, SUB, FakeGoogle
from tests.test_one_task_http import Clock as AppClock
from tests.test_one_task_planning import make_config
from tests.tools_loop_world import real_ai

MODEL_PREFIX = "m-"
FAILED_TEXT = "Не вдалося, спробуйте ще раз."
CANNOT_TEXT = "Не зрозуміла. Скажіть «що ти вмієш?» — розкажу."
WHICH_TEXT = "Не зрозуміла, котру саме. Скажіть її назву."
TURN_FIELDS = {
    "event",
    "at",
    "revision",
    "account",
    "conversation",
    "message_id",
    "text",
    "path",
    "context_cut",
    "intent",
    "tools",
    "reply",
    "calls",
    "seconds",
    "error",
}
TRACE_FAILED = {"event": "error", "kind": "TraceFailed"}


def model_of(task_type: str) -> str:
    return MODEL_PREFIX + task_type


def traced_config() -> Config:
    """The test config with Google Tasks on and every task its own model `m-<task>`."""
    return replace(
        make_config(), use_tasks=True, models={name: ModelChoice(model_of(name)) for name in DEFAULT_MODELS}
    )


# --- the stand-in google-genai client -------------------------------------------------------------------


class TracedModel(TaskModel):
    """`TaskModel` (see `tests.f6_close_world`) behind models named `m-<task>`: keeps every call's model in
    `seen`, raises `fail[<task>]` on that task's call."""

    def __init__(self) -> None:
        super().__init__()
        self.seen: list[str] = []
        self.fail: dict[str, Exception] = {}

    def generate_content(self, *args: Any, **kwargs: Any) -> types.GenerateContentResponse:
        model = str(kwargs.get("model", args[0] if args else ""))
        self.seen.append(model)
        task_name = model.removeprefix(MODEL_PREFIX)
        if task_name in self.fail:
            raise self.fail[task_name]
        if "model" in kwargs:
            kwargs = {**kwargs, "model": task_name}
        else:
            args = (task_name, *args[1:])
        return super().generate_content(*args, **kwargs)

    def seen_calls(self) -> list[tuple[str, str]]:
        """Every call as (task type, model), in order."""
        return [(model.removeprefix(MODEL_PREFIX), model) for model in self.seen]


# --- the store ------------------------------------------------------------------------------------------


class RecordingStore(InMemoryStore):
    """The in-memory store; every write is kept in `writes` (a copy of what was written); a read of a path in
    `fail_reads` raises."""

    def __init__(self) -> None:
        super().__init__()
        self.writes: list[tuple[str, str, Any]] = []
        self.fail_reads: set[str] = set()

    def get(self, account_id: str, path: str) -> dict[str, Any] | None:
        if path in self.fail_reads:
            raise RuntimeError("store down")
        return super().get(account_id, path)

    def set(self, account_id: str, path: str, data: dict[str, Any]) -> None:
        self.writes.append(("set", path, copy.deepcopy(data)))
        super().set(account_id, path, data)

    def transact(self, account_id: str, path: str, decide: Decide) -> dict[str, Any] | None:
        if path in self.fail_reads:
            raise RuntimeError("store down")
        written = super().transact(account_id, path, decide)
        self.writes.append(("transact", path, copy.deepcopy(written)))
        return written

    def delete(self, account_id: str, path: str) -> None:
        self.writes.append(("delete", path, None))
        super().delete(account_id, path)


# --- the app --------------------------------------------------------------------------------------------


class TraceApp:
    """The app at `NOW`: mama's account `SUB` signed in, the guide already shown, the tools mode `tools` (her
    `settings/use_tools`), the real `AI` over `TracedModel`, the real `GoogleWork` over `google`."""

    def __init__(self, google: LiveGoogle | None = None, *, tools: bool = True) -> None:
        self.config = traced_config()
        self.store = RecordingStore()
        self.model = TracedModel()
        self.ai = AI(lambda: self.model, self.config)
        self.google = google or LiveGoogle([], [])
        self.work = self.google.work()
        self.store.set(
            SUB,
            access.TOKENS_PATH,
            access.tokens_document(
                Tokens(access_token="at-1", refresh_token="rt-1", id_token="idt-1", scopes=frozenset(SCOPES)),
                NOW,
            ),
        )
        self.store.set(SUB, assistant.GUIDE_PATH, {"shown": "2036-11-01T09:00:00+00:00"})
        self.store.set(SUB, FLAG, {"on": tools})
        self.store.writes.clear()
        self.app = create_app(
            self.config,
            self.store,
            cast(GoogleAuth, FakeGoogle()),
            AppClock(NOW),
            ai=self.ai,
            calendar=lambda session, started: self.work,
        )
        self.client = TestClient(
            self.app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        self.client.cookies.set(
            "mm_session", access.session_cookie_value(SUB, MAMA, NOW, key=self.config.session_key)
        )

    def session(self) -> Session:
        return Session(account_id=SUB, google_credentials=lambda: Credentials("at-test"))

    def post(
        self,
        text: str,
        message_id: str,
        reply_to: dict[str, Any] | None = None,
        conversation: str | None = None,
    ) -> httpx.Response:
        body: dict[str, Any] = {"text": text, "reply_to": None, "message_id": message_id}
        if reply_to is not None:
            body["reply_to"] = {
                "kind": reply_to["kind"],
                "id": reply_to["id"],
                "fingerprint": reply_to.get("fingerprint"),
            }
        if conversation is not None:
            body["conversation"] = conversation
        resp: httpx.Response = self.client.post("/api/message", json=body)
        return resp

    def message(
        self,
        text: str,
        message_id: str,
        reply_to: dict[str, Any] | None = None,
        conversation: str | None = None,
    ) -> dict[str, Any]:
        resp = self.post(text, message_id, reply_to, conversation)
        assert resp.status_code == 200, resp.text
        body: dict[str, Any] = resp.json()
        return body

    def put_case(self, case_id: str, name: str, description: str = "") -> None:
        data = {
            "name": name,
            "description": description,
            "created": "2036-11-01T08:00:00+00:00",
            "stale": False,
        }
        self.store.set(SUB, f"{case_module.CASES}/{case_id}", data)
        self.store.writes.clear()


# --- the «коли?» question (the owner's case of json-retry) ----------------------------------------


class CountingCalendar(TasksCalendar):
    """The Calendar and Tasks fake of the owner's case; every `timezone()` is counted."""

    def __init__(self) -> None:
        super().__init__(honour_409=True)
        self.timezone_calls = 0

    def timezone(self) -> str:
        self.timezone_calls += 1
        return super().timezone()


TITLE = "подзвонити нотаріусу"


def when_config() -> Config:
    """The test config (no Google Tasks, no tools mode: the router), every task its own model `m-<task>`."""
    return replace(make_config(), models={name: ModelChoice(model_of(name)) for name in DEFAULT_MODELS})


class WhenCase:
    """The owner's case of json-retry: one account (`SUB`) signed in at `NOW`, a draft whose one task has no
    time (the question is «коли?»), the real `AI` over the scripted client of `tests.json_retry_world` (the
    n-th model call gets the n-th step, every later one `{"n": 99}`), a calendar that counts `timezone()`."""

    def __init__(self, *script: Step) -> None:
        self.config = when_config()
        self.store = RecordingStore()
        self.store.set(
            SUB,
            access.TOKENS_PATH,
            access.tokens_document(
                Tokens(access_token="at-1", refresh_token="rt-1", id_token="idt-1", scopes=frozenset(SCOPES)),
                NOW,
            ),
        )
        self.calendar = CountingCalendar()
        self.ai, self.client = real_ai(steps(*script), self.config)
        app = create_app(
            self.config,
            self.store,
            cast(GoogleAuth, FakeGoogle()),
            AppClock(NOW),
            ai=self.ai,
            calendar=lambda session, started: cast(GoogleWork, self.calendar),
        )
        self.http = TestClient(
            app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        self.http.cookies.set(
            "mm_session", access.session_cookie_value(SUB, MAMA, NOW, key=self.config.session_key)
        )

    def ask_when(self) -> Question:
        """The task parse (a stand-in, not the scripted client) gives one task without time or duration."""
        reply = planning.start(
            Session(account_id=SUB, google_credentials=lambda: Credentials("at-test")),
            f"додай задачу {TITLE}",
            ai=cast(AI, TasksAI(task(TITLE, duration_min=None))),
            calendar=cast(GoogleWork, self.calendar),
            store=self.store,
            now=NOW,
            config=self.config,
            week=False,
        )
        assert reply.question is not None and reply.question.kind == "when", reply
        self.calendar.timezone_calls = 0
        return reply.question

    def draft(self) -> dict[str, Any] | None:
        """The draft document as the store holds it now (a copy)."""
        return copy.deepcopy(self.store.get(SUB, planning.DRAFT_PATH))

    def say(self, text: str, question: Question, message_id: str) -> dict[str, Any]:
        resp = self.http.post(
            "/api/message",
            json={
                "text": text,
                "reply_to": {"kind": question.kind, "id": question.id, "fingerprint": question.fingerprint},
                "message_id": message_id,
            },
        )
        assert resp.status_code == 200, resp.text
        body: dict[str, Any] = resp.json()
        return body

    def seen_calls(self) -> list[tuple[str, str]]:
        """Every model call as (task type, model), in order."""
        return [
            (str(sent.model).removeprefix(MODEL_PREFIX), str(sent.model)) for sent in self.client.models.sent
        ]


# --- the journal ----------------------------------------------------------------------------------------


def json_lines(captured: Any) -> list[dict[str, Any]]:
    """Every line of what was printed (stdout, then stderr) that reads as one JSON object."""
    found: list[dict[str, Any]] = []
    for line in (captured.out + captured.err).splitlines():
        try:
            parsed = json.loads(line)
        except ValueError:
            continue
        if isinstance(parsed, dict):
            found.append(parsed)
    return found


def turns(captured: Any) -> list[dict[str, Any]]:
    """The `{"event": "turn", …}` lines."""
    return [line for line in json_lines(captured) if line.get("event") == "turn"]


def failures(captured: Any) -> list[dict[str, Any]]:
    """The lines whose kind is `TraceFailed`."""
    return [line for line in json_lines(captured) if line.get("kind") == "TraceFailed"]


def one_turn(capture: pytest.CaptureFixture[str]) -> dict[str, Any]:
    """The one turn line printed since the last read (the read empties the capture)."""
    printed = turns(capture.readouterr())
    assert len(printed) == 1, printed
    return printed[0]


def steps_of(line: dict[str, Any]) -> list[str]:
    return [str(entry["step"]) for entry in line["path"]]


def step_named(line: dict[str, Any], name: str) -> dict[str, Any]:
    """The one entry of `path` with this step name."""
    found = [entry for entry in line["path"] if entry["step"] == name]
    assert len(found) == 1, (name, line["path"])
    entry: dict[str, Any] = found[0]
    return entry


def is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and value >= 0


def instant(value: Any) -> datetime:
    """An ISO string of an instant in UTC (`Z` or `+00:00`)."""
    assert isinstance(value, str), value
    parsed = datetime.fromisoformat(value)
    offset = parsed.utcoffset()
    assert offset is not None and offset.total_seconds() == 0, value
    return parsed


# --- breaking or removing the trace ---------------------------------------------------------------------


class Unconvertible:
    """A value that cannot be copied, printed or turned into JSON: any of these raises."""

    def _refuse(self, *args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("this value cannot be copied or written")

    __deepcopy__ = _refuse
    __copy__ = _refuse
    __reduce__ = _refuse
    __reduce_ex__ = _refuse
    __getstate__ = _refuse
    __str__ = _refuse
    __repr__ = _refuse
    __format__ = _refuse
    __iter__ = _refuse
    __len__ = _refuse


def broken_step(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    """The step `name` reaches the real `trace.step` with an input that cannot be copied (an exception inside
    the trace); every other step is passed on as it is."""
    real = trace.step

    def step(step_name: str, input: dict[str, Any] | None = None, result: str | None = None) -> None:
        if step_name == name:
            real(step_name, {**(input or {}), "broken": Unconvertible()}, result)
        else:
            real(step_name, input, result)

    monkeypatch.setattr(trace, "step", step)


def broken_emit(monkeypatch: pytest.MonkeyPatch) -> None:
    """The real `trace.emit` gets a reply kind that cannot be written (an exception inside `emit`)."""
    real = trace.emit

    def emit(reply_text: str, reply_kind: str, seconds: float, error: str | None) -> None:
        real(reply_text, cast(str, Unconvertible()), seconds, error)

    monkeypatch.setattr(trace, "emit", emit)


def no_trace(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every function of `trace` does nothing: the app as it answers without the trace."""

    @contextlib.contextmanager
    def turn(**kwargs: Any) -> Iterator[None]:
        yield

    def nothing(*args: Any, **kwargs: Any) -> None:
        return None

    monkeypatch.setattr(trace, "turn", turn)
    for name in ("step", "call", "tool", "intent", "emit"):
        monkeypatch.setattr(trace, name, nothing)


Scene = Callable[[], list[dict[str, Any]]]
"""A run of the app from a fresh world: the bodies of every answer, in order."""
