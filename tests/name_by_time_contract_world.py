"""Test helpers of the contract tests of name-by-time (f11 S2), written by the slice tester from the sealed
contract `.engine/slices/name-by-time.md` and the public signatures, without the code.

The calendar is Europe/Berlin (UTC+1 in November–January). Monday 30 November 2026 starts the current week
of `NOW_WED` (Wednesday 2 December 2026, 9:30 Berlin). Cards are built by the real
`schedule.agenda_card(source, now=<when shown>, …)` and stored through the real `recent.remember`, so every
exchange has the form the app writes. The stand-in Google is `tests.rename_contract_world.Google`; `CGoogle`
adds events Google answers with `status: "cancelled"` (Seam 17).
"""

import dataclasses
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any, cast
from zoneinfo import ZoneInfo

from mamamemory import recent
from mamamemory.access import Session
from mamamemory.integrations.google_work import AgendaItem, Event, GoogleWork, TaskItem
from mamamemory.integrations.store import InMemoryStore
from mamamemory.planning import schedule
from mamamemory.replies import Reply
from mamamemory.tools import ToolContext
from tests.rename_contract_world import FAR, App, Ev, Google, Loop, View, session
from tests.test_one_task_planning import make_config

BERLIN = ZoneInfo("Europe/Berlin")


def local(month: int, day: int, hour: int = 0, minute: int = 0, year: int = 2026) -> datetime:
    """A Berlin wall-clock time."""
    return datetime(year, month, day, hour, minute, tzinfo=BERLIN)


def utc(month: int, day: int, hour: int = 0, minute: int = 0, year: int = 2026) -> datetime:
    """A Berlin wall-clock time, as UTC."""
    return local(month, day, hour, minute, year).astimezone(UTC)


NOW_MON = utc(11, 30, 10)
"""Monday 30 November 2026, 10:00 Berlin."""
NOW_TUE = utc(12, 1, 10)
"""Tuesday 1 December 2026, 10:00 Berlin."""
NOW_WED = utc(12, 2, 9, 30)
"""Wednesday 2 December 2026, 9:30 Berlin."""
SHOWN_MON = local(11, 30, 9)
SHOWN_TUE = local(12, 1, 9)
SHOWN_WED = local(12, 2, 9)

YES_NO = ["так", "ні"]


def ev(
    event_id: str, title: str, month: int, day: int, hour: int, *, recurring: bool = False, year: int = 2026
) -> Ev:
    """An hour-long event of the stand-in Google."""
    start = utc(month, day, hour, year=year)
    return Ev(event_id, title, start, start + timedelta(hours=1), recurring)


def _midnight(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=BERLIN)


def window(kind: str, shown: datetime) -> tuple[datetime, datetime]:
    """The window of a card shown at `shown` (Berlin), by the rule of `schedule._window`."""
    today = shown.date()
    if kind == "today":
        return shown, _midnight(today + timedelta(days=1))
    if kind == "tomorrow":
        return _midnight(today + timedelta(days=1)), _midnight(today + timedelta(days=2))
    monday = today + timedelta(days=7 - today.weekday())
    if kind == "week":
        return shown, _midnight(monday)
    assert kind == "next_week", kind
    return _midnight(monday), _midnight(monday + timedelta(days=7))


def card_reply(google: Google, kind: str, shown: datetime, tasks: list[TaskItem] | None = None) -> Reply:
    """The answer «що в мене …?» at `shown`: the real card of the period over the events of `google`."""
    start, end = window(kind, shown)
    source = schedule.agenda_source(schedule.HEADERS[kind], start, end)
    items = [
        AgendaItem(e.title, e.start, e.start.astimezone(BERLIN).date(), False, id=e.id, end=e.end)
        for e in sorted(google.events, key=lambda e: e.start)
        if e.end > start and e.start < end
    ]
    config = dataclasses.replace(make_config(), use_tasks=tasks is not None)
    card, text = schedule.agenda_card(
        source, now=shown, tz=BERLIN, config=config, events=items, tasks=list(tasks or [])
    )
    return Reply(text, card=card)


_counter = [0]


def remember(
    store: InMemoryStore, conversation: str, reply: Reply, at: datetime, said: str = "що в мене?"
) -> None:
    _counter[0] += 1
    recent.remember(session(), store, conversation, said, reply, at, f"m-shown-{_counter[0]}")


def shown(
    google: Google, kind: str, at: datetime, tasks: list[TaskItem] | None = None
) -> list[dict[str, Any]]:
    """The exchanges after one card shown at `at` (as `recent.exchanges` answers them)."""
    store = InMemoryStore()
    remember(store, "conv", card_reply(google, kind, at, tasks), at)
    return recent.exchanges(session(), store, "conv")


def plain() -> dict[str, Any]:
    """An exchange without a card."""
    return {"said": "дякую", "answered": "Будь ласка.", "at": "2026-12-02T09:00:00+01:00"}


HandRow = tuple[str | None, str, str | None]


def hand_card(
    title: str, start: str, end: str, sections: list[tuple[str | None, list[HandRow]]]
) -> dict[str, Any]:
    """An exchange whose card is written by hand in the form of the f11 contract «S1 → S2» (rows without a
    `row_id` cannot be made through the real card builder)."""
    return {
        "said": "що в мене?",
        "answered": "картка",
        "at": start,
        "card": {
            "source": {"kind": "agenda", "start": start, "end": end, "title": title},
            "sections": [
                {"heading": heading, "rows": [{"time": t, "title": n, "row_id": r} for t, n, r in rows]}
                for heading, rows in sections
            ],
        },
    }


# ------------------------------------------------------------------ cancelled events (Seam 17)


@dataclass
class CGoogle(Google):
    cancelled: set[str] = field(default_factory=set)
    """Ids Google answers 200 with `status: "cancelled"`."""


class CView(View):
    def get_event(self, event_id: str) -> Event | None:
        found = super().get_event(event_id)
        if found is not None and isinstance(self.google, CGoogle) and event_id in self.google.cancelled:
            return dataclasses.replace(found, cancelled=True)
        return found


class CApp(App):
    def _view(self, session: Session, started: datetime) -> GoogleWork:
        made = CView(self.google)
        self.views.append(made)
        return cast(GoogleWork, made)


def context(google: Google, exchanges: list[dict[str, Any]], now: datetime) -> ToolContext:
    return ToolContext(
        session=session(),
        text="",
        now=now,
        deadline=FAR,
        store=InMemoryStore(),
        calendar=cast(GoogleWork, CView(google)),
        ai=cast(Any, Loop()),
        config=make_config(),
        message_id="m-direct",
        pending_action=None,
        exchanges=list(exchanges),
    )
