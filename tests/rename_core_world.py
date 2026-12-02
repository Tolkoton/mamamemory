"""A world for the contract tests of rename-core (f11 S1): a stand-in Google that renames events and
tasks, a loop model that calls the real tools by a script, and the whole app over them.

`RenameGoogle` holds the state; every request gets its own `RenameWork` view with its own `changes`,
`event_changes`, `task_inserts` (as `GoogleWork` does). `lag` makes `list_agenda` answer the titles as they
were before this test's writes (Google's read-after-write is not promised).
"""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal, cast

from fastapi.testclient import TestClient
from google.oauth2.credentials import Credentials

from mamamemory import access, matching, tools
from mamamemory.access import Session
from mamamemory.config import SCOPES
from mamamemory.http.app import create_app
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_auth import GoogleAuth, Tokens
from mamamemory.integrations.google_work import UNTITLED, AgendaItem, Event, GoogleWork, TaskItem
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Reply
from mamamemory.tools import Tool, ToolContext
from tests.test_one_task_http import MAMA, SUB, Clock, FakeGoogle
from tests.test_one_task_planning import make_config

BERLIN = "Europe/Berlin"
NOW = datetime(2026, 12, 2, 8, 30, tzinfo=UTC)  # Wednesday 2 December, 9:30 in Berlin
LATER = NOW + timedelta(seconds=60)
FLAG = "settings/use_tools"
OWNER_PHRASE = "Відредагуй таску на 16:00, допиши е-е розказати Сему про персональних асистентів."
APPENDED = "розказати Сему про персональних асистентів"
SAM = "Sam read doc, esg marking page"


def at(hour: int, minute: int = 0, day: int = 2) -> datetime:
    """A Berlin wall-clock hour of December 2026 (UTC+1), in UTC."""
    return datetime(2026, 12, day, hour - 1, minute, tzinfo=UTC)


@dataclass
class Ev:
    id: str
    title: str
    start: datetime
    end: datetime
    recurring: bool = False
    cancelled: bool = False
    """Deleted in Google: `get_event` still answers it with `status: cancelled` (name-by-time Seam 17)."""


@dataclass
class RenameGoogle:
    events: list[Ev] = field(default_factory=list)
    tasks: list[TaskItem] = field(default_factory=list)
    zone: str = BERLIN
    lag: dict[str, str] = field(default_factory=dict)
    """id → the title `list_agenda` still answers (Google lags behind a write)."""
    fail: set[str] = field(default_factory=set)
    """Ids whose next patch raises (then works)."""
    gone: set[str] = field(default_factory=set)
    completed: set[str] = field(default_factory=set)
    writes: list[tuple[str, str, str]] = field(default_factory=list)
    reads: list[str] = field(default_factory=list)

    def event(self, event_id: str) -> Ev:
        return next(e for e in self.events if e.id == event_id)

    def task(self, task_id: str) -> TaskItem:
        return next(t for t in self.tasks if t.id == task_id)


class RenameWork:
    def __init__(self, google: RenameGoogle) -> None:
        self.google = google
        self.changes: list[tuple[str, str, dict[str, str]]] = []
        self.event_changes: list[tuple[str, str, dict[str, str]]] = []
        self.task_inserts: list[tuple[str, str, dict[str, str]]] = []

    def timezone(self) -> str:
        return self.google.zone

    def _item(self, e: Ev, title: str | None = None) -> AgendaItem:
        local = e.start.astimezone(__import__("zoneinfo").ZoneInfo(self.google.zone))
        return AgendaItem(title or e.title, e.start, local.date(), False, e.id, e.end)

    def list_agenda(self, time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        self.google.reads.append("list_agenda")
        live = [e for e in self.google.events if e.id not in self.google.gone]
        return [
            self._item(e, self.google.lag.get(e.id)) for e in live if e.end > time_min and e.start < time_max
        ]

    def list_events(self, time_min: datetime, time_max: datetime) -> list[Event]:
        """Busy time for a plan draft (cannot-do B6): the live events in the window."""
        live = [e for e in self.google.events if e.id not in self.google.gone]
        return [Event(e.id, e.start, e.end, e.title) for e in live if e.end > time_min and e.start < time_max]

    def find_events(self, text: str, time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        return [i for i in self.list_agenda(time_min, time_max) if matching.matches(text, i.title)]

    def find_events_any(self, texts: list[str], time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        return [
            i
            for i in self.list_agenda(time_min, time_max)
            if any(matching.matches(t, i.title) for t in texts)
        ]

    def list_open_tasks(self) -> list[TaskItem]:
        return [
            t for t in self.google.tasks if t.id not in self.google.gone and t.id not in self.google.completed
        ]

    def find_tasks(self, text: str) -> list[TaskItem]:
        return [t for t in self.list_open_tasks() if matching.matches(text, t.title)]

    def get_event(self, event_id: str) -> Event | None:
        self.google.reads.append(f"get_event:{event_id}")
        if event_id in self.google.gone:
            return None
        e = self.google.event(event_id)
        return Event(e.id, e.start, e.end, e.title or UNTITLED, e.recurring, cancelled=e.cancelled)

    def get_task(self, task_id: str) -> TaskItem | Literal["completed", "gone"]:
        self.google.reads.append(f"get_task:{task_id}")
        if task_id in self.google.gone:
            return "gone"
        if task_id in self.google.completed:
            return "completed"
        return self.google.task(task_id)

    def _write(self, method: str, item_id: str, title: str) -> bool:
        self.google.writes.append((method, item_id, title))
        if item_id in self.google.fail:
            self.google.fail.discard(item_id)
            raise RuntimeError("Google did not answer")
        return item_id not in self.google.gone

    def patch_event(self, event_id: str, title: str) -> bool:
        done = self._write("patch_event", event_id, title)
        if done:
            self.google.event(event_id).title = title
            self.changes.append(("patch_event", event_id, {}))
            self.event_changes.append(("patch_event", event_id, {"title": title}))
        return done

    def delete_task(self, task_id: str, *, due: str = "") -> bool:
        self.google.writes.append(("delete_task", task_id, ""))
        self.google.gone.add(task_id)
        self.changes.append(("delete_task", task_id, {"due": due}))
        return True

    def delete_event(self, event_id: str) -> bool:
        done = self._write("delete_event", event_id, "")
        if done:
            self.google.gone.add(event_id)
            self.changes.append(("delete_event", event_id, {}))
        return done

    def patch_task(self, task_id: str, *, title: str | None = None, due: date | None = None) -> bool:
        done = self._write("patch_task", task_id, title or "")
        if done and title is not None:
            old = self.google.task(task_id)
            self.google.tasks = [
                TaskItem(t.id, title, t.due) if t.id == task_id else t for t in self.google.tasks
            ]
            assert old is not None
            self.changes.append(("patch_task", task_id, {"title": title}))
        return done


def work(google: RenameGoogle) -> GoogleWork:
    return cast(GoogleWork, RenameWork(google))


def tool(name: str) -> Tool:
    found: Tool = next(t for t in tools.TOOLS if t.name == name)
    return found


class ScriptAI:
    """The loop: each `run_tools` takes the next `(tool name, args)` and runs that real tool; `None` — no
    call. `generate_json` takes the next answer queued for its `task_type` in `answers` and counts the call in
    `asked`; an empty queue answers `{"intent": "other"}` (cannot-do: the route and `parse_edit` scripted)."""

    def __init__(self) -> None:
        self.script: list[tuple[str, dict[str, Any]] | None] = []
        self.contexts: list[ToolContext] = []
        self.results: list[Any] = []
        """What each scripted tool returned (its `ToolResult`), in order."""
        self.answers: dict[str, list[dict[str, Any]]] = {}
        self.asked: dict[str, int] = {}

    def generate_json(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        self.asked[task_type] = self.asked.get(task_type, 0) + 1
        queue = self.answers.get(task_type) or []
        return queue.pop(0) if queue else {"intent": "other"}

    def run_tools(
        self,
        task_type: str,
        system: str,
        user_text: str,
        declared: list[Any],
        context: Any,
        *,
        max_steps: int | None = None,
    ) -> Reply | None:
        self.contexts.append(context)
        step = self.script.pop(0) if self.script else None
        if step is None:
            return None
        name, args = step
        result = tool(name).run(context, args)
        self.results.append(result)
        return result.reply


class RenameApp:
    """The whole app over `RenameGoogle`: Mama's account, signed in, the tools on, a scripted loop."""

    def __init__(self, google: RenameGoogle, now: datetime = NOW) -> None:
        self.google = google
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
        self.store.set(SUB, FLAG, {"on": True})
        self.ai = ScriptAI()
        self.views: list[RenameWork] = []
        app = create_app(
            self.config,
            self.store,
            cast(GoogleAuth, FakeGoogle()),
            Clock(now),
            ai=cast(AI, self.ai),
            calendar=self.view,
        )
        self.client = TestClient(
            app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        self.client.cookies.set(
            "mm_session", access.session_cookie_value(SUB, MAMA, now, key=self.config.session_key)
        )
        self.conversation = "conv-rename-1"
        self.n = 0

    def view(self, session: Session, started: datetime) -> GoogleWork:
        made = RenameWork(self.google)
        self.views.append(made)
        return cast(GoogleWork, made)

    def say(
        self,
        text: str,
        step: tuple[str, dict[str, Any]] | None = None,
        reply_to: Any = None,
        shown: list[dict[str, Any]] | None = None,
    ) -> tuple[int, dict[str, Any]]:
        self.ai.script.append(step)
        self.n += 1
        body = {
            "text": text,
            "reply_to": reply_to,
            "conversation": self.conversation,
            "message_id": f"m-{self.n}",
            "shown": shown or [],
        }
        resp = self.client.post("/api/message", json=body)
        return resp.status_code, resp.json() if resp.status_code == 200 else {}

    def answer(
        self, question: dict[str, Any], said: str, shown: list[dict[str, Any]] | None = None
    ) -> tuple[int, dict[str, Any]]:
        body = {
            "action_id": question["id"],
            "answer": said,
            "conversation": self.conversation,
            "shown": shown or [],
        }
        resp = self.client.post("/api/action/answer", json=body)
        return resp.status_code, resp.json() if resp.status_code == 200 else {}


def session() -> Session:
    return Session(account_id=SUB, google_credentials=lambda: Credentials("at-test"))


def context(
    google: RenameGoogle,
    store: InMemoryStore,
    exchanges: list[dict[str, Any]] | None = None,
    now: datetime = NOW,
    text: str = "",
) -> ToolContext:
    return ToolContext(
        session(),
        text,
        now,
        LATER,
        store,
        work(google),
        cast(AI, ScriptAI()),
        make_config(),
        "m-1",
        exchanges=list(exchanges or []),
    )


def today_card_exchange(
    *rows: tuple[str, str, str], day: int = 2, title: str = "На сьогодні"
) -> dict[str, Any]:
    """An exchange whose answer is an agenda card, rows `(time, title, row_id)`, shown at 9:30 of `day`."""
    start = datetime(2026, 12, day, 9, 30, tzinfo=__import__("zoneinfo").ZoneInfo(BERLIN))
    end = datetime(2026, 12, day + 1, 0, 0, tzinfo=__import__("zoneinfo").ZoneInfo(BERLIN))
    source = {"kind": "agenda", "start": start.isoformat(), "end": end.isoformat(), "title": title}
    return {
        "said": "що в мене сьогодні?",
        "answered": "\n".join([f"{title}:", *(f"• {t} {n}" for t, n, _ in rows)]),
        "at": start.isoformat(),
        "card": {
            "source": source,
            "sections": [
                {"heading": None, "rows": [{"time": t, "title": n, "row_id": r} for t, n, r in rows]}
            ],
        },
    }
