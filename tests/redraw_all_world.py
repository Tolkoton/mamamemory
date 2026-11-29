"""Test helpers of the slice redraw-all: a stand-in calendar for `_redraw` with agenda cards, the sources of
the day and week cards as the page sends them back, a call of `_redraw` with the request's `now`, an app
over a stand-in Google whose clock is chosen, and readers of a redrawn card.

Written by the slice tester from the sealed contract `.engine/slices/redraw-all.md`, without the code.
`NOW` is Friday 20 November 2026, 10:00 Berlin (09:00Z); Europe/Berlin is UTC+1 in November. The week is
Monday 16 – Sunday 22; Monday 23 00:00 Berlin is 22 November 23:00Z. Every instant is written by hand.

The stand-in calendar answers `list_agenda` with the events that overlap the window it is given (as Google
Calendar does with `timeMin` / `timeMax`), in the order they were given, and logs every call by name. Its
`changes`, `event_changes` and `task_inserts` are set by hand: what the writes of one request would have
left (an event write is in `changes` with `{}` as row-press holds, and in `event_changes` with its fields).
The names the slice adds (`schedule.agenda_card`, `schedule.overlaid`, `CardItem.row_id`, the `now` of
`_redraw`) are reached by name, so the files are read by the type-checker before the names exist.
"""

import dataclasses
import inspect
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, cast

from fastapi.testclient import TestClient

from mamamemory import access
from mamamemory.config import SCOPES, Config
from mamamemory.http import app as http_app
from mamamemory.http.app import create_app
from mamamemory.integrations.google_auth import GoogleAuth, Tokens
from mamamemory.integrations.google_work import AgendaItem, GoogleWork, TaskItem
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Card, CardItem, CardSection, Reply
from tests.confirm_core_world import no_model
from tests.row_press_world import Google, PressApp, Work, config, new
from tests.test_one_task_http import MAMA, SUB, Clock, FakeGoogle

NOW = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
"""Friday 20 November 2026, 10:00 Berlin."""
BERLIN = "Europe/Berlin"
NOTHING = "В календарі нічого немає."
TASKS_HEADING = "Задачі без часу"

Change = tuple[str, str, dict[str, str]]


def utc(month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(2026, month, day, hour, minute, tzinfo=UTC)


def agenda(start: str, end: str, title: str) -> dict[str, str]:
    return {"kind": "agenda", "start": start, "end": end, "title": title}


TODAY = agenda("2026-11-20T08:00:00+01:00", "2026-11-21T00:00:00+01:00", "На сьогодні")
"""«На сьогодні», shown today at 08:00 Berlin: its day lasts."""
TOMORROW = agenda("2026-11-21T00:00:00+01:00", "2026-11-22T00:00:00+01:00", "На завтра")
"""«На завтра», Saturday: not yet come."""
WEEK = agenda("2026-11-16T09:00:00+01:00", "2026-11-23T00:00:00+01:00", "На цей тиждень")
"""«На цей тиждень», shown on Monday at 09:00 Berlin."""
NEXT_WEEK = agenda("2026-11-23T00:00:00+01:00", "2026-11-30T00:00:00+01:00", "На наступний тиждень")
"""«На наступний тиждень», Monday 23 – Sunday 29: not yet come."""
STALE_TODAY = agenda("2026-11-19T08:00:00+01:00", "2026-11-20T00:00:00+01:00", "На сьогодні")
"""Yesterday's «На сьогодні»: `now ≥ end`."""
STALE_TOMORROW = agenda("2026-11-20T00:00:00+01:00", "2026-11-21T00:00:00+01:00", "На завтра")
"""«На завтра» shown yesterday: its day is today (`now ≥ start`)."""
STALE_NEXT_WEEK = agenda("2026-11-16T00:00:00+01:00", "2026-11-23T00:00:00+01:00", "На наступний тиждень")
"""«На наступний тиждень» shown a week ago: its Monday has come (`now ≥ start`)."""
TASKS = {"kind": "tasks"}

NOW_START = "2026-11-20T10:00:00+01:00"
"""`max(start, now)` of a card shown before now, in the calendar's offset."""


def shown(*sources: dict[str, str]) -> list[dict[str, Any]]:
    """`shown` of a body: card `c1`, `c2`, … in the order given."""
    return [{"card_id": f"c{n}", "source": dict(s)} for n, s in enumerate(sources, start=1)]


@dataclass(frozen=True)
class Ev:
    """One event of the stand-in calendar: its id, title, overlap interval in UTC and local day."""

    id: str
    title: str
    begin: datetime
    end: datetime
    day: date
    all_day: bool = False

    def item(self) -> AgendaItem:
        if self.all_day:
            return AgendaItem(self.title, None, self.day, True, id=self.id)
        return AgendaItem(self.title, self.begin, self.day, False, id=self.id, end=self.end)


def timed(event_id: str, title: str, begin: datetime, end: datetime, day: date) -> Ev:
    return Ev(event_id, title, begin, end, day)


def all_day(event_id: str, title: str, day: date) -> Ev:
    """An all-day event of `day` in Berlin: from its local midnight (23:00Z the day before) to the next."""
    begin = datetime(day.year, day.month, day.day, tzinfo=UTC) - _HOUR
    return Ev(event_id, title, begin, begin + _DAY, day, True)


_HOUR = datetime(2026, 1, 1, 1, tzinfo=UTC) - datetime(2026, 1, 1, 0, tzinfo=UTC)
_DAY = _HOUR * 24


def task(task_id: str, title: str, due: date | None = None) -> TaskItem:
    return TaskItem(id=task_id, title=title, due=due)


class Calendar:
    """Stands in for one request's `GoogleWork` under `_redraw`."""

    def __init__(self, *events: Ev, tasks: tuple[TaskItem, ...] = (), zone: str = BERLIN) -> None:
        self.events = list(events)
        self.tasks = list(tasks)
        self.zone = zone
        self.changes: list[Change] = []
        self.event_changes: list[Change] = []
        self.task_inserts: list[Change] = []
        self.log: list[str] = []
        self.windows: list[tuple[datetime, datetime]] = []
        self.failing_ends: list[datetime] = []
        """`list_agenda` raises for a window that ends at one of these instants."""
        self.tasks_error: BaseException | None = None
        self.zone_error: BaseException | None = None

    def timezone(self) -> str:
        self.log.append("timezone")
        if self.zone_error is not None:
            raise self.zone_error
        return self.zone

    def list_agenda(self, time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        self.log.append("list_agenda")
        self.windows.append((time_min, time_max))
        if any(time_max == end for end in self.failing_ends):
            raise RuntimeError("calendar down for this window")
        return [e.item() for e in self.events if e.end > time_min and e.begin < time_max]

    def list_open_tasks(self) -> list[TaskItem]:
        self.log.append("list_open_tasks")
        if self.tasks_error is not None:
            raise self.tasks_error
        return list(self.tasks)

    def wrote(self, *changes: Change) -> "Calendar":
        """The writes of this request: task writes go to `changes`; an event write goes to `changes` with
        `{}` and to `event_changes` with its fields; `insert_task` goes to `changes` with `{}` and to
        `task_inserts` with its fields."""
        for operation, item_id, fields in changes:
            if operation in ("insert_event", "move_event", "delete_event"):
                self.changes.append((operation, item_id, {}))
                self.event_changes.append((operation, item_id, dict(fields)))
            elif operation == "insert_task":
                self.changes.append((operation, item_id, {}))
                self.task_inserts.append((operation, item_id, dict(fields)))
            else:
                self.changes.append((operation, item_id, dict(fields)))
        return self

    def count(self, name: str) -> int:
        return self.log.count(name)


def call_redraw(
    reply: Reply, shown_: list[Any], calendar: Any, cfg: Config, now: datetime = NOW
) -> list[dict[str, Any]] | None:
    """`_redraw` with the request's `now` («маршрути передають його `_answer(…, now=now)`, далі `_redraw`»):
    by keyword when the function names a parameter `now`, else as the next argument."""
    redraw = new(http_app, "_redraw")
    if "now" in inspect.signature(redraw).parameters:
        found = redraw(reply, shown_, cast(GoogleWork, calendar), cfg, now=now)
    else:
        found = redraw(reply, shown_, cast(GoogleWork, calendar), cfg, now)
    return cast(list[dict[str, Any]] | None, found)


def redraw(
    calendar: Calendar,
    sources: list[dict[str, Any]],
    *,
    now: datetime = NOW,
    use_tasks: bool = True,
    stale_row: bool = False,
) -> list[dict[str, Any]]:
    """`_redraw` of the reply «Видалила …» over `calendar`; the answer must be a list."""
    cfg = dataclasses.replace(config(), use_tasks=use_tasks)
    found = call_redraw(Reply("Видалила «Купити мило».", stale_row=stale_row), sources, calendar, cfg, now)
    assert isinstance(found, list), found
    return found


def entry(found: list[dict[str, Any]], card_id: str) -> dict[str, Any]:
    matching = [e for e in found if e.get("card_id") == card_id]
    assert len(matching) == 1, (card_id, found)
    return matching[0]


Row = tuple[str | None, str, str | None]
"""(time, text, row_id) of a row of a day or week card."""
View = tuple[str, list[tuple[str | None, list[Row]]], Any]
"""(title, [(heading, rows)], source) of a card."""


def _data(found: Any) -> dict[str, Any]:
    data = (
        dataclasses.asdict(found)
        if dataclasses.is_dataclass(found) and not isinstance(found, type)
        else found
    )
    assert isinstance(data, dict), found
    return data


def view(found: Any) -> View:
    """A card, given as a `Card` or as its JSON, as (title, [(heading, [(time, text, row_id)])], source); a
    row's absent `row_id` (trimmed from the JSON) is `None`, a row's note must be absent or `None`."""
    data = _data(found)
    sections = []
    for section in data["sections"]:
        rows: list[Row] = []
        for item in section["items"]:
            assert item.get("note") is None, item
            rows.append((item.get("time"), str(item["text"]), item.get("row_id")))
        sections.append((section.get("heading"), rows))
    return str(data["title"]), sections, data.get("source")


def task_ids(found: Any) -> list[str | None]:
    """The `task_id` of every row of a card (`None` where it is absent)."""
    return [i.get("task_id") for s in _data(found)["sections"] for i in s["items"]]


def drawn(found: list[dict[str, Any]], card_id: str) -> tuple[View, str]:
    """The view and the text of a redrawn card `{card_id, card, text}`."""
    one = entry(found, card_id)
    assert "card" in one and isinstance(one.get("text"), str), one
    return view(one["card"]), str(one["text"])


def with_source(card: Card, source: dict[str, str]) -> Card:
    fields: dict[str, Any] = {"source": source}
    return dataclasses.replace(card, **fields)


def item(time: str | None, text: str, row_id: str | None = None) -> CardItem:
    """A row of a day or week card with the field the slice adds (`row_id`)."""
    fields: dict[str, Any] = {"row_id": row_id}
    return CardItem(time, text, None, **fields)


def section(heading: str | None, *items: CardItem) -> CardSection:
    return CardSection(heading, list(items))


# ------------------------------------------------------------------ the app over a stand-in Google


class AgendaWork(Work):
    """One request's view of the row-press stand-in Google that also has events: `list_agenda` answers the
    events of `AgendaGoogle` that overlap the window, and every view has its own `event_changes` and
    `task_inserts`."""

    def __init__(self, google: Google) -> None:
        super().__init__(google)
        self.event_changes: list[Change] = []
        self.task_inserts: list[Change] = []

    def list_agenda(self, time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        self.google.reads.append("list_agenda")
        events = cast(AgendaGoogle, self.google).events
        return [e.item() for e in events if e.end > time_min and e.begin < time_max]


@dataclass
class AgendaGoogle(Google):
    events: list[Ev] = field(default_factory=list)


class AgendaApp(PressApp):
    """`PressApp` over `AgendaGoogle` with a clock of its own choosing."""

    def __init__(self, google: AgendaGoogle, now: datetime = NOW) -> None:
        self.google = google
        self.config = config()
        self.store = InMemoryStore()
        self.store.set(
            SUB,
            access.TOKENS_PATH,
            access.tokens_document(
                Tokens(access_token="at-1", refresh_token="rt-1", id_token="idt-1", scopes=frozenset(SCOPES)),
                now,
            ),
        )
        self.views: list[Work] = []
        app = create_app(
            self.config,
            self.store,
            cast(GoogleAuth, FakeGoogle()),
            Clock(now),
            ai=no_model(self.config),
            calendar=self.view,
        )
        self.client = TestClient(
            app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        self.client.cookies.set(
            "mm_session", access.session_cookie_value(SUB, MAMA, now, key=self.config.session_key)
        )

    def view(self, session: access.Session, started: datetime) -> GoogleWork:
        made = AgendaWork(self.google)
        self.views.append(made)
        return cast(GoogleWork, made)
