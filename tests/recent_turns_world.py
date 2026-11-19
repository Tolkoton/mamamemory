"""Test helpers of the slice recent-turns: a store that can fail on `dialog/recent` and records every touch
of it, a model fake whose `run_tools` is recorded and answers by the phrase (a reply, silence, an error, or a
real tool run on the real context), `handle_message` with and without `conversation`, and the app over a fake
Google.

Written by the slice tester from the sealed contract `.engine/slices/recent-turns.md`, without the code.
`NOW` is Monday 9 November 2026, 10:07 Berlin (09:07Z); Europe/Berlin is UTC+1 in November.
The tests read `dialog/recent` only through `recent.exchanges`, as the contract says.
"""

import dataclasses
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from google.oauth2.credentials import Credentials

from mamamemory import access, assistant, recent
from mamamemory.access import Session
from mamamemory.config import SCOPES, Config
from mamamemory.http.app import create_app
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_auth import GoogleAuth, Tokens
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Question, Reply
from tests.confirm_core_world import FakeWork, World, work
from tests.test_one_task_http import MAMA, SUB, Clock, FakeGoogle
from tests.test_one_task_planning import make_config, make_session

NOW = datetime(2026, 11, 9, 9, 7, tzinfo=UTC)
RECENT = "dialog/recent"
FLAG = "settings/use_tools"
ACTION_PATH = "actions/current"
FAILED = "Не вдалося, спробуйте ще раз."
NOT_ACTUAL = "Питання вже не діє."
WHICH = "Не зрозуміла, котру саме. Скажіть її назву."
HEADER = (
    "Останні обміни розмови (найстаріший перший). «Це», «його», «той» — про задачу чи подію з найновішого "
    "обміну, де щось названо (її фраза так само, як твоя відповідь). Якщо в тому обміні названо кілька, а "
    "фраза не каже, котру, чи в обмінах не названо нічого — фраза двозначна: не викликай інструмент."
)
HEADER_START = "Останні обміни розмови"
FINANZAMT = "Finanzamt Umsatzsteuer, Miete"
SOAP = "Купити мило"
ABSENT: Any = object()
"""A key left out of the request body (or a keyword left out of the call)."""


def tasks_config() -> Config:
    """The tasks of the account come from Google Tasks (`list_open_tasks` of the fake)."""
    return dataclasses.replace(make_config(), use_tasks=True)


# --- the store -------------------------------------------------------------------------------------


class RecentStore(InMemoryStore):
    """`fail_get` / `fail_transact` — raised by every `get` / `transact` of `dialog/recent` while set (they
    can be set after the store was filled); `touched` — every `get` / `transact` of `dialog/recent`, in
    order."""

    def __init__(self) -> None:
        super().__init__()
        self.fail_get: Exception | None = None
        self.fail_transact: Exception | None = None
        self.touched: list[str] = []

    def get(self, account_id: str, path: str) -> dict[str, Any] | None:
        if path == RECENT:
            self.touched.append("get")
            if self.fail_get is not None:
                raise self.fail_get
        return super().get(account_id, path)

    def transact(self, account_id: str, path: str, decide: Any) -> dict[str, Any] | None:
        if path == RECENT:
            self.touched.append("transact")
            if self.fail_transact is not None:
                raise self.fail_transact
        return super().transact(account_id, path, decide)


def flagged(store: InMemoryStore | None = None, account_id: str | None = None) -> InMemoryStore:
    """The store with the `use_tools` flag on for the account (`make_session()` by default)."""
    store = store if store is not None else InMemoryStore()
    store.set(account_id or make_session().account_id, FLAG, {"on": True})
    return store


def said_answered(session: Session, store: InMemoryStore, conversation: str | None) -> list[tuple[str, str]]:
    """The saved exchanges of the conversation, read through `recent.exchanges`, as (said, answered)."""
    return [(str(e["said"]), str(e["answered"])) for e in recent.exchanges(session, store, conversation)]


# --- the model -------------------------------------------------------------------------------------

Answer = Any
"""What the fake loop answers a phrase: a `Reply`, `None` (silence), an exception (raised), or
`(tool, args)` — the real tool of the `tools` the loop was given, run on the real context it was given."""


@dataclass
class LoopCall:
    system: str
    user_text: str


@dataclass
class LoopAI:
    """The route answers `{"intent": "schedule"}` (or raises `route_error`); `run_tools` is recorded and
    answers `answers[user_text]`, else `default`."""

    answers: dict[str, Answer] = field(default_factory=dict)
    default: Answer = None
    route_error: Exception | None = None
    calls: list[LoopCall] = field(default_factory=list)
    prompts: dict[str, list[str]] = field(default_factory=dict)

    def generate_json(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        self.prompts.setdefault(task_type, []).append(prompt)
        if self.route_error is not None:
            raise self.route_error
        if task_type == "route":
            return {"intent": "schedule"}
        return {}

    def run_tools(
        self,
        task_type: str,
        system: str,
        user_text: str,
        tools: list[Any],
        context: Any,
        *,
        max_steps: int | None = None,
    ) -> Reply | None:
        self.calls.append(LoopCall(system, user_text))
        answer = self.answers.get(user_text, self.default)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, tuple):
            name, args = answer
            tool = next(t for t in tools if t.name == name)
            reply: Reply | None = tool.run(context, args).reply
            return reply
        return cast(Reply | None, answer)


# --- handle_message --------------------------------------------------------------------------------


def say(
    text: str,
    *,
    ai: LoopAI,
    store: InMemoryStore,
    google: FakeWork | None = None,
    conversation: Any = ABSENT,
    reply_to: Question | None = None,
) -> Reply:
    """`handle_message` for `make_session()` at `NOW`; `conversation` is passed only when given."""
    extra: dict[str, Any] = {} if conversation is ABSENT else {"conversation": conversation}
    return assistant.handle_message(
        make_session(),
        text,
        reply_to,
        ai=cast(AI, ai),
        calendar=work(google if google is not None else FakeWork()),
        store=store,
        config=tasks_config(),
        now=NOW,
        **extra,
    )


def remember(store: InMemoryStore, conversation: str, said: str, answered: str, at: datetime) -> None:
    """One exchange of `make_session()` through `recent.remember`."""
    recent.remember(make_session(), store, conversation, said, Reply(answered), at)


# --- the app ---------------------------------------------------------------------------------------


class RecentApp:
    """The app over a fake Google for the account `SUB`, at `NOW`; the `use_tools` flag is on unless
    `flag=False`."""

    def __init__(
        self,
        google: FakeWork | None = None,
        ai: LoopAI | None = None,
        store: InMemoryStore | None = None,
        *,
        flag: bool = True,
    ) -> None:
        self.google = google if google is not None else FakeWork()
        self.config = tasks_config()
        self.store = store if store is not None else InMemoryStore()
        self.store.set(
            SUB,
            access.TOKENS_PATH,
            access.tokens_document(
                Tokens(access_token="at-1", refresh_token="rt-1", id_token="idt-1", scopes=frozenset(SCOPES)),
                NOW,
            ),
        )
        if flag:
            self.store.set(SUB, FLAG, {"on": True})
        self.ai = ai if ai is not None else LoopAI()
        app = create_app(
            self.config,
            self.store,
            cast(GoogleAuth, FakeGoogle()),
            Clock(NOW),
            ai=cast(AI, self.ai),
            calendar=lambda session, started: work(self.google),
        )
        self.client = TestClient(
            app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        self.client.cookies.set(
            "mm_session", access.session_cookie_value(SUB, MAMA, NOW, key=self.config.session_key)
        )
        self.session = Session(account_id=SUB, google_credentials=lambda: Credentials("at-test"))
        self.sent = 0

    def message(self, text: str, conversation: Any = ABSENT, message_id: str | None = None) -> dict[str, Any]:
        self.sent += 1
        body: dict[str, Any] = {
            "text": text,
            "reply_to": None,
            "message_id": message_id or f"msg-{self.sent}",
        }
        if conversation is not ABSENT:
            body["conversation"] = conversation
        resp = self.client.post("/api/message", json=body)
        assert resp.status_code == 200, resp.text
        got: dict[str, Any] = resp.json()
        return got

    def button(self, action_id: str, answer: str, conversation: Any = ABSENT) -> dict[str, Any]:
        body: dict[str, Any] = {"action_id": action_id, "answer": answer}
        if conversation is not ABSENT:
            body["conversation"] = conversation
        resp = self.client.post("/api/action/answer", json=body)
        assert resp.status_code == 200, resp.text
        got: dict[str, Any] = resp.json()
        return got

    def propose_delete(self, title: str) -> str:
        """An action question «Видалити задачу «title»?» made by the real `tasks_delete`; its action id."""
        world = World(self.google, session=self.session, store=self.store, config=self.config)
        reply = world.propose("tasks_delete", title)
        assert reply.question is not None and reply.question.kind == "action", reply
        return reply.question.id

    def saved(self, conversation: str | None) -> list[tuple[str, str]]:
        return said_answered(self.session, self.store, conversation)


# --- the journal -----------------------------------------------------------------------------------


def recent_failures(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> list[dict[str, Any]]:
    """The journal lines (stdout, stderr, logging) that name `RecentFailed`, parsed as JSON objects."""
    out, err = capsys.readouterr()
    lines = (out + err).splitlines() + [record.getMessage() for record in caplog.records]
    found: list[dict[str, Any]] = []
    for line in lines:
        start = line.find("{")
        if "RecentFailed" not in line or start < 0:
            continue
        try:
            parsed = json.loads(line[start:])
        except ValueError:
            continue
        if isinstance(parsed, dict):
            found.append(parsed)
    return found


def logged_failure(found: list[dict[str, Any]], error: str) -> bool:
    """A line `{"event": "error", "kind": "RecentFailed", "error": <the type>}` is among them."""
    return any(
        line.get("event") == "error"
        and line.get("kind") == "RecentFailed"
        and str(line.get("error", "")).endswith(error)
        for line in found
    )
