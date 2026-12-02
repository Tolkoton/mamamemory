"""Test helpers of the contract tests of rename-core (f11 S1), written by the slice tester from the sealed
contract `.engine/slices/rename-core.md` and the public signatures, without the code.

`NOW` is Wednesday 2 December 2026, 9:30 in Berlin (08:30Z); Europe/Berlin is UTC+1 in December.

`Google` is the state of a stand-in Google account (events, tasks); every request gets its own `View` with its
own `changes`, `event_changes`, `task_inserts`, as `GoogleWork` has them. `lag` makes `list_agenda` (and the
searches) answer a title as it was before a write (Google's read-after-write is not promised); `get_event`
and `get_task` always answer the true title. `writes` logs every write call with its title, whatever came of
it. `Loop` stands in for the model: each `run_tools` runs the next scripted call of a real tool of
`tools.TOOLS`, and every model call (`run_tools`, `generate_json`) is logged.
"""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, Literal, cast
from zoneinfo import ZoneInfo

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
from mamamemory.replies import CANNOT_TEXT, Reply
from mamamemory.tools import Tool, ToolContext, ToolResult
from tests.test_one_task_http import MAMA, SUB, Clock, FakeGoogle
from tests.test_one_task_planning import make_config

BERLIN = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 12, 2, 8, 30, tzinfo=UTC)
"""Wednesday 2 December 2026, 9:30 Berlin."""
FAR = datetime(2030, 1, 1, tzinfo=UTC)
"""The deadline of a direct call: the model loop checks it against the real clock."""
FLAG = "settings/use_tools"
ACTION_PATH = "actions/current"
CANNOT = CANNOT_TEXT
NOT_ACTUAL = "Питання вже не діє."
FAILED = "Не вдалося змінити, спробуйте ще раз."
NOTHING_CHANGED = "Добре, нічого не змінюю."
YES_NO = ["так", "ні"]

SAM = "Sam read doc, esg marking page"
OWNER_PHRASE = "Відредагуй таску на 16:00, допиши е-е розказати Сему про персональних асистентів"
TOLD = "розказати Сему про персональних асистентів"


def berlin(hour: int, minute: int = 0, day: int = 2) -> datetime:
    """A Berlin wall-clock time of December 2026 (UTC+1), as UTC."""
    return datetime(2026, 12, day, hour, minute, tzinfo=BERLIN).astimezone(UTC)


def ask(old: str, new: str) -> str:
    return f"Змінити назву «{old}» на «{new}»?"


def ask_once(old: str, new: str) -> str:
    return f"Змінити назву лише цього разу: «{old}» на «{new}»?"


def renamed(new: str) -> str:
    return f"Змінила назву: «{new}»."


def renamed_once(new: str) -> str:
    return f"Змінила назву (лише цього разу): «{new}»."


def renamed_press(old: str, new: str) -> str:
    return f"Перейменувала «{old}» на «{new}»."


def not_found(title: str) -> str:
    return (
        f"Не знайшла задачі чи події «{title}». Скажіть назву інакше чи спитайте «які в мене задачі?», щоб "
        "побачити список."
    )


# ------------------------------------------------------------------ the stand-in Google


@dataclass
class Ev:
    id: str
    title: str
    start: datetime
    end: datetime
    recurring: bool = False


@dataclass
class Task:
    id: str
    title: str
    due: date | None = None


@dataclass
class Google:
    events: list[Ev] = field(default_factory=list)
    tasks: list[Task] = field(default_factory=list)
    zone: str = "Europe/Berlin"
    lag: dict[str, str] = field(default_factory=dict)
    """id → the title `list_agenda` and the searches still answer."""
    gone: set[str] = field(default_factory=set)
    completed: set[str] = field(default_factory=set)
    fail: set[str] = field(default_factory=set)
    """Ids whose next write raises (then works)."""
    vanish: set[str] = field(default_factory=set)
    """Ids that a read still finds but a write answers 404 for (deleted between the read and the write)."""
    raises: BaseException | None = None
    """Raised by every read and write."""
    writes: list[tuple[str, str, str | None]] = field(default_factory=list)

    def event(self, event_id: str) -> Ev:
        return next(e for e in self.events if e.id == event_id)

    def task(self, task_id: str) -> Task:
        return next(t for t in self.tasks if t.id == task_id)

    def title_of(self, item_id: str) -> str:
        for e in self.events:
            if e.id == item_id:
                return e.title
        return self.task(item_id).title


class View:
    """One request's `GoogleWork`."""

    def __init__(self, google: Google) -> None:
        self.google = google
        self.changes: list[tuple[str, str, dict[str, str]]] = []
        self.event_changes: list[tuple[str, str, dict[str, str]]] = []
        self.task_inserts: list[tuple[str, str, dict[str, str]]] = []

    def _check(self) -> None:
        if self.google.raises is not None:
            raise self.google.raises

    def timezone(self) -> str:
        self._check()
        return self.google.zone

    def list_agenda(self, time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        self._check()
        zone = ZoneInfo(self.google.zone)
        found = [
            AgendaItem(
                self.google.lag.get(e.id, e.title),
                e.start,
                e.start.astimezone(zone).date(),
                False,
                id=e.id,
                end=e.end,
            )
            for e in self.google.events
            if e.id not in self.google.gone and e.end > time_min and e.start < time_max
        ]
        return sorted(found, key=lambda item: cast(datetime, item.start))

    def find_events_any(self, texts: list[str], time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        return [
            item
            for item in self.list_agenda(time_min, time_max)
            if any(matching.words(t) and matching.matches(t, item.title) for t in texts)
        ]

    def find_events(self, text: str, time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        return self.find_events_any([text], time_min, time_max)

    def list_open_tasks(self) -> list[TaskItem]:
        self._check()
        return [
            TaskItem(t.id, self.google.lag.get(t.id, t.title), t.due)
            for t in self.google.tasks
            if t.id not in self.google.gone and t.id not in self.google.completed
        ]

    def find_tasks(self, text: str) -> list[TaskItem]:
        if not matching.words(text):
            return []
        return [t for t in self.list_open_tasks() if matching.matches(text, t.title)]

    def get_event(self, event_id: str) -> Event | None:
        self._check()
        if event_id in self.google.gone:
            return None
        e = self.google.event(event_id)
        return Event(e.id, e.start, e.end, e.title or UNTITLED, e.recurring)

    def get_task(self, task_id: str) -> TaskItem | Literal["completed", "gone"]:
        self._check()
        if task_id in self.google.gone:
            return "gone"
        if task_id in self.google.completed:
            return "completed"
        t = self.google.task(task_id)
        return TaskItem(t.id, t.title, t.due)

    def _write(self, operation: str, item_id: str, title: str | None) -> bool:
        self._check()
        self.google.writes.append((operation, item_id, title))
        if item_id in self.google.fail:
            self.google.fail.discard(item_id)
            raise RuntimeError("Google did not answer")
        return item_id not in self.google.gone and item_id not in self.google.vanish

    def patch_event(self, event_id: str, title: str) -> bool:
        done = self._write("patch_event", event_id, title)
        if done:
            self.google.event(event_id).title = title
            self.changes.append(("patch_event", event_id, {}))
            self.event_changes.append(("patch_event", event_id, {"title": title}))
        return done

    def patch_task(self, task_id: str, *, title: str | None = None, due: date | None = None) -> bool:
        done = self._write("patch_task", task_id, title)
        if done:
            task = self.google.task(task_id)
            fields: dict[str, str] = {}
            if title is not None:
                task.title = title
                fields["title"] = title
            if due is not None:
                task.due = due
                fields["due"] = due.isoformat()
            self.changes.append(("patch_task", task_id, fields))
        return done

    def delete_task(self, task_id: str, *, due: str = "") -> bool:
        done = self._write("delete_task", task_id, None)
        if done:
            self.google.gone.add(task_id)
            self.changes.append(("delete_task", task_id, {"due": due}))
        return done

    def delete_event(self, event_id: str) -> bool:
        done = self._write("delete_event", event_id, None)
        if done:
            self.google.gone.add(event_id)
            self.changes.append(("delete_event", event_id, {}))
            self.event_changes.append(("delete_event", event_id, {}))
        return done


def work(google: Google) -> GoogleWork:
    return cast(GoogleWork, View(google))


# ------------------------------------------------------------------ the model


def tool(name: str) -> Tool:
    found = [t for t in tools.TOOLS if t.name == name]
    assert len(found) == 1, name
    return found[0]


Step = tuple[str, dict[str, Any]] | None


class Loop:
    """The loop model: each `run_tools` runs the next scripted `(tool, args)` of the real register (`None` —
    no call); the route (`generate_json`) answers `{"intent": "other"}`. Every model call is logged."""

    def __init__(self) -> None:
        self.script: list[Step] = []
        self.calls: list[str] = []
        self.contexts: list[Any] = []
        self.results: list[ToolResult] = []

    def generate_json(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(f"generate_json:{task_type}")
        return {"intent": "other"}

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
        self.calls.append(f"run_tools:{user_text}")
        self.contexts.append(context)
        step = self.script.pop(0) if self.script else None
        if step is None:
            return None
        name, args = step
        result = tool(name).run(context, args)
        self.results.append(result)
        return result.reply


# ------------------------------------------------------------------ the app


Body = dict[str, Any]


class App:
    """The whole app over `Google`: Mama signed in, the tools on, the scripted loop."""

    def __init__(self, google: Google, now: datetime = NOW) -> None:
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
        self.loop = Loop()
        self.views: list[View] = []
        app = create_app(
            self.config,
            self.store,
            cast(GoogleAuth, FakeGoogle()),
            Clock(now),
            ai=cast(AI, self.loop),
            calendar=self._view,
        )
        self.client = TestClient(
            app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        self.client.cookies.set(
            "mm_session", access.session_cookie_value(SUB, MAMA, now, key=self.config.session_key)
        )
        self.conversation = "conv-rename-contract"
        self.sent = 0

    def _view(self, session: Session, started: datetime) -> GoogleWork:
        made = View(self.google)
        self.views.append(made)
        return cast(GoogleWork, made)

    def say(
        self,
        text: str,
        step: Step = None,
        *,
        reply_to: Body | None = None,
        shown: list[Body] | None = None,
    ) -> Body:
        """`POST /api/message`; the loop, if it runs, makes the call `step`. The answer must be 200."""
        self.loop.script.append(step)
        self.sent += 1
        body = {
            "text": text,
            "reply_to": reply_to,
            "conversation": self.conversation,
            "message_id": f"m-{self.sent}",
            "shown": shown or [],
        }
        resp = self.client.post("/api/message", json=body)
        assert resp.status_code == 200, resp.text
        found: Body = resp.json()
        self.loop.script.clear()
        return found

    def answer(self, question: Body, said: str, shown: list[Body] | None = None) -> Body:
        """`POST /api/action/answer` (a button); the answer must be 200."""
        body = {
            "action_id": question["id"],
            "answer": said,
            "conversation": self.conversation,
            "shown": shown or [],
        }
        resp = self.client.post("/api/action/answer", json=body)
        assert resp.status_code == 200, resp.text
        found: Body = resp.json()
        return found

    def proposal(self) -> dict[str, Any] | None:
        return self.store.get(SUB, ACTION_PATH)


def question_of(body: Body) -> Body:
    """The action question of an answer body."""
    question = body.get("question")
    assert isinstance(question, dict), body
    assert question.get("kind") == "action", body
    return question


def shown_card(body: Body, card_id: str = "c1") -> list[Body]:
    """`shown` of the page after it drew the card of `body`."""
    card = body.get("card")
    assert isinstance(card, dict), body
    return [{"card_id": card_id, "source": card["source"]}]


def rows_of(card: Body) -> list[tuple[str | None, str, str | None]]:
    """(time, text, row_id) of every row of a card's JSON."""
    return [
        (item.get("time"), str(item["text"]), item.get("row_id"))
        for section in card["sections"]
        for item in section["items"]
    ]


# ------------------------------------------------------------------ the tool called directly


def session() -> Session:
    return Session(account_id=SUB, google_credentials=lambda: Credentials("at-test"))


def context(
    google: Google,
    exchanges: list[dict[str, Any]] | None = None,
    *,
    store: InMemoryStore | None = None,
    now: datetime = NOW,
    text: str = "",
    ai: Any = None,
) -> ToolContext:
    return ToolContext(
        session=session(),
        text=text,
        now=now,
        deadline=FAR,
        store=store or InMemoryStore(),
        calendar=work(google),
        ai=cast(AI, ai if ai is not None else Loop()),
        config=make_config(),
        message_id="m-direct",
        pending_action=None,
        exchanges=list(exchanges or []),
    )


def source(title: str, start: str, end: str) -> dict[str, str]:
    return {"kind": "agenda", "start": start, "end": end, "title": title}


TODAY_SOURCE = source("На сьогодні", "2026-12-02T09:00:00+01:00", "2026-12-03T00:00:00+01:00")
YESTERDAY_TODAY_SOURCE = source("На сьогодні", "2026-12-01T09:00:00+01:00", "2026-12-02T00:00:00+01:00")
TOMORROW_SOURCE = source("На завтра", "2026-12-03T00:00:00+01:00", "2026-12-04T00:00:00+01:00")
WEEK_SOURCE = source("На цей тиждень", "2026-12-02T09:00:00+01:00", "2026-12-07T00:00:00+01:00")

Row = tuple[str | None, str, str | None]


def exchange(card_source: dict[str, str] | None, *rows: Row, heading: str | None = None) -> dict[str, Any]:
    """One exchange of `recent` whose answer was an agenda card with these rows (time, title, row_id), in the
    form of the f11 contract «S1 → S2»; `card_source` `None` — an exchange without a card."""
    found: dict[str, Any] = {
        "said": "що в мене?",
        "answered": "картка",
        "at": "2026-12-02T09:00:00+01:00",
    }
    if card_source is not None:
        found["card"] = {
            "source": dict(card_source),
            "sections": [
                {"heading": heading, "rows": [{"time": t, "title": n, "row_id": r} for t, n, r in rows]}
            ],
        }
    return found


def plain() -> dict[str, Any]:
    """An exchange without a card."""
    return exchange(None)


def run_rename(ctx: ToolContext, **args: Any) -> ToolResult:
    return tool("rename").run(ctx, dict(args))


def is_no_subject(result: ToolResult) -> bool:
    return (
        result.reply is not None
        and result.reply.text == CANNOT_TEXT
        and result.reply.question is None
        and result.summary == "no subject"
    )
