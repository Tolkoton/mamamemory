"""Test helpers of the slice row-press: a stand-in Google with one view per request (its own `changes`), an
app over it, and the names the slice adds, looked up by name.

Written by the slice tester from the sealed contract `.engine/slices/row-press.md`, without the code.
`NOW` is Friday 20 November 2026, 10:00 Berlin (09:00Z). The names the slice adds (`actions.press`,
`schedule.tasks_card`, `GoogleWork.get_task`, `Reply.redraw`, `CardItem.task_id`, …) are reached through
`new(...)` and keyword arguments, so these files are read by the type-checker before the names exist.

The stand-in Google keeps the open tasks in list order. A write reaches it whatever it answers and is kept
in `writes`; a delete or a completion of a task that is not open answers `False` (Google's 404), and a
successful one takes the task out of the list unless `keep_listed` (Google does not show the change yet) —
then `after[id]` (the next occurrence of a repeating task) joins the list. Each request gets its own view
(`Work`), as the app makes one `GoogleWork` a request; a successful write of a view adds
`(operation, id, fields)` to its `changes`, as the contract names them.
"""

import dataclasses
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, cast

from fastapi.testclient import TestClient
from google.oauth2.credentials import Credentials

from mamamemory import access
from mamamemory.access import Session
from mamamemory.config import SCOPES, Config
from mamamemory.http.app import create_app
from mamamemory.integrations.google_auth import GoogleAuth, Tokens
from mamamemory.integrations.google_work import AgendaItem, GoogleWork, TaskItem
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Card, CardItem, CardSection, Reply
from tests.confirm_core_world import no_model
from tests.test_one_task_http import MAMA, SUB, Clock, FakeGoogle
from tests.test_one_task_planning import make_config

NOW = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
ACTION_PATH = "actions/current"
PRESS_FAILED = "Не вдалося, натисніть ще раз."
NO_OPEN = "Відкритих задач немає."
TASKS_TITLE = "Задачі в списку"
YES_NO = ["так", "ні"]
SHOWN: list[dict[str, Any]] = [{"card_id": "c1", "source": {"kind": "tasks"}}]

Change = tuple[str, str, dict[str, str]]


def new(owner: object, name: str) -> Any:
    """A name the slice adds to `owner` (a module, a class or an object)."""
    return getattr(owner, name)


def reply(text: str, **added: Any) -> Reply:
    """`Reply(text)` with fields the slice adds (`stale_row`, `redraw`)."""
    fields: dict[str, Any] = dict(added)
    return Reply(text, **fields)


def card_item(text: str, note: str | None = None, **added: Any) -> CardItem:
    """A row of a card with fields the slice adds (`task_id`)."""
    fields: dict[str, Any] = dict(added)
    return CardItem(None, text, note, **fields)


def card(title: str, items: list[CardItem], **added: Any) -> Card:
    """A one-section card with fields the slice adds (`source`)."""
    fields: dict[str, Any] = dict(added)
    return Card(title, [CardSection(None, items)], **fields)


def config() -> Config:
    return dataclasses.replace(make_config(), use_tasks=True)


def session() -> Session:
    return Session(account_id=SUB, google_credentials=lambda: Credentials("at-test"))


def task(task_id: str, title: str, due: date | None = None) -> TaskItem:
    return TaskItem(id=task_id, title=title, due=due)


@dataclass
class Google:
    """The state of the stand-in Google, shared by the views of every request."""

    open: list[TaskItem] = field(default_factory=list)
    elsewhere: dict[str, Any] = field(default_factory=dict)
    """What `get_task` answers for an id that is not open: `"completed"`, `"gone"` or a `TaskItem`."""
    results: dict[tuple[str, str], bool] = field(default_factory=dict)
    keep_listed: bool = False
    after: dict[str, TaskItem] = field(default_factory=dict)
    list_error: BaseException | None = None
    reread: list[TaskItem] | None = None
    """When set, what every `list_open_tasks` answers (a list Google has not brought up to date)."""
    writes: list[Change] = field(default_factory=list)
    reads: list[str] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)
    zone: str = "Europe/Berlin"

    def ids(self) -> list[str]:
        return [t.id for t in self.open]


class Work:
    """One request's view of the stand-in Google."""

    def __init__(self, google: Google) -> None:
        self.google = google
        self.changes: list[Change] = []

    def timezone(self) -> str:
        return self.google.zone

    def list_open_tasks(self) -> list[TaskItem]:
        self.google.reads.append("list_open_tasks")
        if self.google.list_error is not None:
            raise self.google.list_error
        if self.google.reread is not None:
            return list(self.google.reread)
        return list(self.google.open)

    def get_task(self, task_id: str) -> Any:
        self.google.reads.append(f"get_task:{task_id}")
        for t in self.google.open:
            if t.id == task_id:
                return t
        return self.google.elsewhere.get(task_id, "gone")

    def find_tasks(self, text: str) -> list[TaskItem]:
        self.google.queries.append(text)
        return [t for t in self.google.open if t.title.casefold() == text.casefold()]

    def find_events(self, text: str, time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        self.google.queries.append(text)
        return []

    def find_events_any(self, texts: list[str], time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        self.google.queries.extend(texts)
        return []

    def list_agenda(self, time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        return []

    def _write(self, operation: str, item_id: str, fields: dict[str, str], default: bool) -> bool:
        self.google.writes.append((operation, item_id, fields))
        done = self.google.results.get((operation, item_id), default)
        if done:
            self.changes.append((operation, item_id, fields))
        return done

    def _close(self, operation: str, task_id: str, due: str) -> bool:
        done = self._write(operation, task_id, {"due": due}, task_id in self.google.ids())
        if done and not self.google.keep_listed:
            self.google.open = [t for t in self.google.open if t.id != task_id]
            if task_id in self.google.after:
                self.google.open.append(self.google.after[task_id])
        return done

    def delete_task(self, task_id: str, *, due: str = "") -> bool:
        return self._close("delete_task", task_id, due)

    def complete_task(self, task_id: str, *, due: str = "") -> bool:
        return self._close("complete_task", task_id, due)

    def patch_task(self, task_id: str, *, title: str | None = None, due: date | None = None) -> bool:
        fields = ({"title": title} if title is not None else {}) | ({"due": due.isoformat()} if due else {})
        return self._write("patch_task", task_id, fields, task_id in self.google.ids())

    def insert_task(self, title: str) -> str:
        self._write("insert_task", "new-task", {}, True)
        return "new-task"

    def insert_event(self, event_id: str, title: str, start: datetime, end: datetime) -> str:
        self._write("insert_event", event_id, {}, True)
        return event_id

    def move_event(self, event_id: str, start: datetime, end: datetime) -> bool:
        return self._write("move_event", event_id, {}, True)

    def delete_event(self, event_id: str) -> bool:
        return self._write("delete_event", event_id, {}, True)


def work(view: Work) -> GoogleWork:
    return cast(GoogleWork, view)


class PressApp:
    """The whole app over the stand-in Google: Mama's account `SUB`, signed in, a model that must not be
    called (it raises), one `Work` per request (`views`)."""

    def __init__(self, google: Google) -> None:
        self.google = google
        self.config = config()
        self.store = InMemoryStore()
        self.store.set(
            SUB,
            access.TOKENS_PATH,
            access.tokens_document(
                Tokens(access_token="at-1", refresh_token="rt-1", id_token="idt-1", scopes=frozenset(SCOPES)),
                NOW,
            ),
        )
        self.views: list[Work] = []
        app = create_app(
            self.config,
            self.store,
            cast(GoogleAuth, FakeGoogle()),
            Clock(NOW),
            ai=no_model(self.config),
            calendar=self.view,
        )
        self.client = TestClient(
            app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        self.client.cookies.set(
            "mm_session", access.session_cookie_value(SUB, MAMA, NOW, key=self.config.session_key)
        )

    def view(self, session: Session, started: datetime) -> GoogleWork:
        made = Work(self.google)
        self.views.append(made)
        return work(made)

    def post(self, url: str, body: Any) -> dict[str, Any]:
        resp = self.client.post(url, json=body)
        assert resp.status_code == 200, (resp.status_code, resp.text)
        answered: dict[str, Any] = resp.json()
        return answered

    def press(
        self,
        task_id: Any,
        title: Any,
        press: Any = "delete",
        *,
        shown: list[dict[str, Any]] | None = None,
        conversation: str | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"task_id": task_id, "title": title, "press": press}
        if shown is not None:
            body["shown"] = shown
        if conversation is not None:
            body["conversation"] = conversation
        return self.post("/api/task/press", body)

    def answer(
        self,
        action_id: str,
        said: str = "так",
        *,
        shown: list[dict[str, Any]] | None = None,
        conversation: str | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"action_id": action_id, "answer": said}
        if shown is not None:
            body["shown"] = shown
        if conversation is not None:
            body["conversation"] = conversation
        return self.post("/api/action/answer", body)

    def current(self) -> dict[str, Any] | None:
        return self.store.get(SUB, ACTION_PATH)


def question_id(body: dict[str, Any]) -> str:
    """The id of the action question of a reply's JSON: kind `action`, buttons «так» «ні»."""
    question = body.get("question")
    assert isinstance(question, dict) and question.get("kind") == "action", body
    assert body.get("choices") == YES_NO, body
    return str(question["id"])


def json_rows(card_json: dict[str, Any]) -> list[tuple[str, str | None, str | None]]:
    """(text, note, task_id) of every row of a card's JSON."""
    return [
        (str(i["text"]), i.get("note"), i.get("task_id")) for s in card_json["sections"] for i in s["items"]
    ]


def rows(found: Any) -> list[tuple[str, str | None, str | None]]:
    """(text, note, task_id) of every row of a card, given as a `Card` or as its JSON."""
    data = (
        dataclasses.asdict(found)
        if dataclasses.is_dataclass(found) and not isinstance(found, type)
        else found
    )
    assert isinstance(data, dict), found
    return json_rows(data)
