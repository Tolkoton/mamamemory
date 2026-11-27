"""Test helpers of the slice confirm-core: a fake Google (`find_*` answer what the test put there, every write
is recorded), a tool context, the three proposing tools looked up by name, and an app over the fake.

Written by the slice tester from the sealed contract `.engine/slices/confirm-core.md`, without the code.
`NOW` is Monday 9 November 2026, 10:07 Berlin (09:07Z); Europe/Berlin is UTC+1 in November.
"""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, cast

from fastapi.testclient import TestClient
from google.oauth2.credentials import Credentials

from mamamemory import access, actions, tools
from mamamemory.access import Session
from mamamemory.config import SCOPES, Config
from mamamemory.http.app import create_app
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_auth import GoogleAuth, Tokens
from mamamemory.integrations.google_work import AgendaItem, GoogleWork, TaskItem
from mamamemory.integrations.store import InMemoryStore, Store
from mamamemory.replies import Question, Reply
from mamamemory.tools import Tool, ToolContext
from tests.test_one_task_http import MAMA, SUB, Clock, FakeGoogle
from tests.test_one_task_planning import make_config, make_session
from tests.tools_loop_world import FakeClient, ToolsAI, raising

NOW = datetime(2026, 11, 9, 9, 7, tzinfo=UTC)
LATER = datetime(2030, 1, 1, tzinfo=UTC)
FLAG = "settings/use_tools"
ACTION_PATH = "actions/current"
NOT_ACTUAL = "Питання вже не діє."
FAILED = "Не вдалося змінити, спробуйте ще раз."
NOTHING_CHANGED = "Добре, нічого не змінюю."
YES_NO = ["так", "ні"]


def not_found(title: str) -> str:
    return (
        f"Не знайшла задачі чи події «{title}». Скажіть назву інакше чи спитайте «які в мене задачі?», щоб "
        "побачити список."
    )


def task(task_id: str, title: str) -> TaskItem:
    return TaskItem(id=task_id, title=title)


def event(event_id: str, title: str, start: datetime, end: datetime) -> AgendaItem:
    """A timed event; `day` is its day in Berlin (no event of these tests crosses midnight)."""
    return AgendaItem(title=title, start=start, day=start.date(), all_day=False, id=event_id, end=end)


# Tuesday 10 November 2026, 14:00-15:00 Berlin; Friday 13 November, 9:00-10:00 Berlin.
DOCTOR_TUE = event(
    "e-1", "Лікар", datetime(2026, 11, 10, 13, tzinfo=UTC), datetime(2026, 11, 10, 14, tzinfo=UTC)
)
DOCTOR_FRI = event(
    "e-2", "Лікар", datetime(2026, 11, 13, 8, tzinfo=UTC), datetime(2026, 11, 13, 9, tzinfo=UTC)
)
WRITES = (
    "delete_task",
    "complete_task",
    "delete_event",
    "patch_task",
    "move_event",
    "insert_task",
    "insert_event",
)


@dataclass
class FakeWork:
    """`find_tasks` / `find_events` answer `tasks` / `events` whatever the text, and record what was asked.

    `results[(method, id)]` is what a write answers: a bool, or an exception to raise (once, then `True`).
    `writes` holds every write that reached Google, in order, the raising ones included.
    """

    tasks: list[TaskItem] = field(default_factory=list)
    events: list[AgendaItem] = field(default_factory=list)
    zone: str = "Europe/Berlin"
    results: dict[tuple[str, str], Any] = field(default_factory=dict)
    writes: list[tuple[str, str]] = field(default_factory=list)
    task_queries: list[str] = field(default_factory=list)
    event_queries: list[tuple[str, datetime, datetime]] = field(default_factory=list)

    def timezone(self) -> str:
        return self.zone

    def find_tasks(self, text: str) -> list[TaskItem]:
        self.task_queries.append(text)
        return list(self.tasks)

    def find_events(self, text: str, time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        self.event_queries.append((text, time_min, time_max))
        return list(self.events)

    def list_open_tasks(self) -> list[TaskItem]:
        return list(self.tasks)

    def list_agenda(self, time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        return list(self.events)

    def _write(self, method: str, item_id: str) -> Any:
        self.writes.append((method, item_id))
        result = self.results.pop((method, item_id), True)
        if isinstance(result, BaseException):
            raise result
        return result

    def delete_task(self, task_id: str, *, due: str = "") -> bool:
        return bool(self._write("delete_task", task_id))

    def complete_task(self, task_id: str, *, due: str = "") -> bool:
        return bool(self._write("complete_task", task_id))

    def delete_event(self, event_id: str) -> bool:
        return bool(self._write("delete_event", event_id))

    def patch_task(self, task_id: str, *, title: str | None = None, due: date | None = None) -> bool:
        return bool(self._write("patch_task", task_id))

    def move_event(self, event_id: str, start: datetime, end: datetime) -> bool:
        return bool(self._write("move_event", event_id))

    def insert_task(self, title: str) -> str:
        self._write("insert_task", title)
        return "new-task"

    def insert_event(self, event_id: str, title: str, start: datetime, end: datetime) -> str:
        self._write("insert_event", event_id)
        return event_id


def work(google: FakeWork) -> GoogleWork:
    return cast(GoogleWork, google)


def tool(name: str) -> Tool:
    """One of the tools of `mamamemory.tools` by its module name (`tasks_delete`, …)."""
    found: Tool = vars(tools)[name]
    return found


def all_tools() -> list[Tool]:
    registry: list[Tool] = vars(tools)["TOOLS"]
    return registry


def no_model(config: Config) -> AI:
    return AI(lambda: FakeClient(raising(RuntimeError("no model in this test"))), config)


@dataclass
class World:
    """One account, one store, one fake Google: proposals are made by the tools and answered by `actions`."""

    google: FakeWork
    session: Session = field(default_factory=make_session)
    store: Store = field(default_factory=InMemoryStore)
    config: Config = field(default_factory=make_config)
    proposals: int = 0

    def context(self, text: str = "видали") -> ToolContext:
        self.proposals += 1
        return ToolContext(
            session=self.session,
            text=text,
            now=NOW,
            deadline=LATER,
            store=self.store,
            calendar=work(self.google),
            ai=no_model(self.config),
            config=self.config,
            message_id=f"m-{self.proposals}",
            pending_action=None,
        )

    def propose(self, name: str, title: str) -> Reply:
        """Runs the tool `name` with `{"title": title}` and returns the reply it shows."""
        result = tool(name).run(self.context(), {"title": title})
        assert result.reply is not None
        return result.reply

    def answer(self, question: Question, said: str) -> Reply | None:
        return actions.answer(
            self.session, question.id, said, store=self.store, calendar=work(self.google), now=NOW
        )

    def must_answer(self, question: Question, said: str) -> Reply:
        reply = self.answer(question, said)
        assert reply is not None
        return reply

    def current(self) -> dict[str, Any] | None:
        return self.store.get(self.session.account_id, ACTION_PATH)


def asked(reply: Reply) -> Question:
    """The action question of a reply: kind `action`, no fingerprint, buttons «так» «ні»."""
    assert reply.question is not None, reply
    assert str(reply.question.kind) == "action"
    assert reply.question.fingerprint is None
    assert reply.choices == YES_NO
    return reply.question


def element(question: Question) -> tuple[str, int]:
    """`<proposal id>:<index>` split."""
    proposal, _, index = question.id.rpartition(":")
    return proposal, int(index)


def three_tests() -> FakeWork:
    return FakeWork(tasks=[task("t-1", "тест 1"), task("t-2", "тест 2"), task("t-3", "тест 3")])


def flagged_store() -> InMemoryStore:
    store = InMemoryStore()
    store.set(make_session().account_id, FLAG, {"on": True})
    return store


class ActionApp:
    """The app over a fake Google: the account is `SUB`, the `use_tools` flag is on, the model `ToolsAI`."""

    def __init__(self, google: FakeWork, tools_answer: Reply | None = None) -> None:
        self.google = google
        self.config = make_config()
        self.store = InMemoryStore()
        self.store.set(
            SUB,
            access.TOKENS_PATH,
            access.tokens_document(
                Tokens(access_token="at-1", refresh_token="rt-1", id_token="idt-1", scopes=frozenset(SCOPES)),
                NOW,
            ),
        )
        self.store.set(SUB, FLAG, {"on": True})
        self.ai = ToolsAI(tools_answer)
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
        self.world = World(
            google,
            session=Session(account_id=SUB, google_credentials=lambda: Credentials("at-test")),
            store=self.store,
            config=self.config,
        )

    def button(self, action_id: str, answer: str) -> dict[str, Any]:
        resp = self.client.post("/api/action/answer", json={"action_id": action_id, "answer": answer})
        assert resp.status_code == 200, resp.text
        body: dict[str, Any] = resp.json()
        return body

    def message(self, text: str, reply_to: Question | None, message_id: str) -> dict[str, Any]:
        sent = None if reply_to is None else {"kind": reply_to.kind, "id": reply_to.id, "fingerprint": None}
        resp = self.client.post(
            "/api/message", json={"text": text, "reply_to": sent, "message_id": message_id}
        )
        assert resp.status_code == 200, resp.text
        body: dict[str, Any] = resp.json()
        return body
