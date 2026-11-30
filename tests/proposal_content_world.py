"""Test helpers of the slice proposal-content: a Calendar fake that records every `list_events` window, gives
each event its title, can fail one read or one creation; a store that can lose the last write of a plan; and
a world over `planning.start(week=…)`, `confirm`, `answer_plan` and `handle_message`.

Written by the slice tester from the sealed contract `.engine/slices/proposal-content.md`, without the code.
`NOW` is Friday 27 November 2026, 09:00 Berlin (CET, UTC+1) = 08:00Z — «сьогодні 27 листопада» of J-5#AC-16.
`HORIZON_END` is seven days later, Friday 4 December 09:00 Berlin = 08:00Z. Berlin is UTC+1 until 28 March
2027 and UTC+2 after it. Every time below is written by hand.

The fake builds `Event(id, start, end, title)` when `Event` has the slice's `title` field, and
`Event(id, start, end)` before it, so the tests fail on their assertions, not inside the fake.
"""

import dataclasses
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import requests

from mamamemory import planning
from mamamemory.integrations.google_work import Event, TaskItem
from mamamemory.integrations.store import Decide
from mamamemory.replies import Question, Reply
from tests.add_or_plan_world import AddOrPlan
from tests.google_tasks_world import TasksCalendar
from tests.several_tasks_world import task
from tests.test_one_task_planning import StoredEvent, instant
from tests.time_limits_world import RecordingStore
from tests.voice_edits_world import EditAI

NOW = datetime(2026, 11, 27, 8, 0, tzinfo=UTC)
HORIZON_END = NOW + timedelta(days=7)
LATER = NOW + timedelta(seconds=45)

STOMA = "Стоматолог"
STOMA_START = "2026-12-15T10:00:00"
STOMA_ROW = "вівторок, 15 грудня, 10:00–11:00 — Стоматолог"
NOTARY = "Нотаріус"
HAIR = "Перукар"
MEETING = "Зустріч з Ганною"
MEETING_START = "2026-11-29T11:00:00"
MEETING_ROW = "неділя, 29 листопада, 11:00–12:00 — Зустріч з Ганною"
WOLF = "Пацієнт Вольф"
MEDICINE = "Купити ліки"
BREAD = "Купити хліб"
SISTER = "Подзвонити сестрі"

BUSY_PREFIX = "У цей час уже є "
REPORTED = "Записала в календар: "
TO_TASKS_PREFIX = "Задачі без часу — у списку задач: "
TASKS_LATER = "Ці задачі запишу в список задач пізніше."
NAMED_OUTSIDE = "Цей час уже минув або він далі ніж за тиждень."

_TITLED = "title" in {f.name for f in dataclasses.fields(Event)}


def utc(year: int, month: int, day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def proposal(row: str) -> str:
    """The proposal of one task without a busy line."""
    return f"Пропоную: {row}. Записати?"


def busy_line(*titles: str) -> str:
    return BUSY_PREFIX + ", ".join(f"«{t}»" for t in titles) + "."


def busy_proposal(row: str, *titles: str) -> str:
    """The proposal of one task whose hour is taken."""
    return f"Пропоную: {row}.\n{busy_line(*titles)}\nЗаписати?"


def to_tasks(*titles: str) -> str:
    return TO_TASKS_PREFIX + ", ".join(titles) + "."


def timed(title: str, start_local: str, minutes: int = 60) -> dict[str, Any]:
    return task(title, start_local=start_local, duration_min=minutes)


def untimed(title: str) -> dict[str, Any]:
    return task(title, needs_time=False, duration_min=None)


def free(title: str, minutes: int = 30) -> dict[str, Any]:
    """A task that needs time, with no hour named (week planning places it)."""
    return task(title, duration_min=minutes)


def _event(e: StoredEvent) -> Event:
    if _TITLED:
        made: Event = cast(Any, Event)(e.id, e.start, e.end, e.title)
        return made
    return Event(e.id, e.start, e.end)


class ContentCalendar(TasksCalendar):
    """`TasksCalendar` whose events carry their titles. `reads` holds every `list_events` window in the order
    asked; `fail_read(time_min, time_max)` true makes that read fail; `fail_title` makes the creation of the
    event of that title fail before anything is created (once)."""

    def __init__(self, *open_tasks: TaskItem) -> None:
        super().__init__(*open_tasks, honour_409=True)
        self.reads: list[tuple[datetime, datetime]] = []
        self.fail_read: Callable[[datetime, datetime], bool] | None = None
        self.fail_title: str | None = None
        self._n = 0

    def event(self, title: str, start: datetime, end: datetime) -> str:
        """A foreign busy event with a time."""
        self._n += 1
        event_id = f"otherbusy{self._n}"
        self.events.append(StoredEvent(event_id, title, start, end))
        return event_id

    def list_events(self, time_min: datetime, time_max: datetime) -> list[Event]:
        self.reads.append((time_min, time_max))
        if self.fail_read is not None and self.fail_read(time_min, time_max):
            raise requests.exceptions.ConnectionError("fake: Calendar did not answer")
        found = [e for e in self.events if not e.cancelled and e.end > time_min and e.start < time_max]
        return [_event(e) for e in sorted(found, key=lambda e: e.start)]

    def get_event(self, event_id: str) -> Event | None:
        for e in self.events:
            if e.id == event_id:
                return _event(e)
        return None

    def insert_event(self, event_id: str, title: str, start: datetime, end: datetime) -> str:
        if self.fail_title is not None and title == self.fail_title:
            self.fail_title = None
            raise requests.exceptions.HTTPError("fake: Calendar answered 503")
        return super().insert_event(event_id, title, start, end)

    def far_reads(self) -> list[tuple[datetime, datetime]]:
        """The reads that go past the horizon."""
        return [r for r in self.reads if r[1] > HORIZON_END]


class LosingStore(RecordingStore):
    """`RecordingStore`; `lose_written = True` makes the write that would mark the plan written fail (once),
    so the plan stays half-done with everything already in Google."""

    def __init__(self) -> None:
        super().__init__()
        self.lose_written = False

    def transact(self, account_id: str, path: str, decide: Decide) -> dict[str, Any] | None:
        def guarded(snapshot: dict[str, Any] | None) -> dict[str, Any] | None:
            result = decide(snapshot)
            if (
                self.lose_written
                and path == planning.DRAFT_PATH
                and result is not None
                and result.get("state") == "written"
            ):
                self.lose_written = False
                raise RuntimeError("fake: the store did not answer")
            return result

        return super().transact(account_id, path, guarded)


@dataclass
class Content(AddOrPlan):
    ai: EditAI = field(default_factory=EditAI)
    calendar: ContentCalendar = field(default_factory=ContentCalendar)
    store: LosingStore = field(default_factory=LosingStore)
    ask_limits: bool = False
    ask_priorities: bool = False
    use_tasks: bool = True

    @property
    def cal(self) -> ContentCalendar:
        return self.calendar

    def say_add(self, *spoken: dict[str, Any], now: datetime = NOW) -> Reply:
        """«додай …»: `start(week=False)`."""
        return self.add(*spoken, text="додай", now=now)

    def say_week(self, *spoken: dict[str, Any], now: datetime = NOW) -> Reply:
        """«сплануй тиждень …»: `start(week=True)`."""
        return self.plan_week(*spoken, text="сплануй тиждень", now=now)

    def yes(self, reply: Reply, now: datetime = NOW) -> Reply:
        """«так» under the proposal `reply`."""
        plan_id, fingerprint = shown(reply)
        return self.confirm(plan_id, fingerprint, now=now)

    def created(self) -> list[tuple[str, datetime, datetime]]:
        return [(e.title, e.start, e.end) for e in self.calendar.created]

    def stored(self) -> dict[str, Any]:
        current = self.draft()
        assert current is not None, "expected a draft"
        return current

    def task_of(self, title: str) -> dict[str, Any]:
        return self.find(title)


def content(*open_tasks: TaskItem, use_tasks: bool = True) -> Content:
    return Content(EditAI(), ContentCalendar(*open_tasks), LosingStore(), False, False, use_tasks)


def shown(reply: Reply) -> tuple[str, str]:
    assert reply.plan is not None and reply.question is not None, f"expected a proposal, got {reply!r}"
    assert reply.question.kind == "plan", reply
    return reply.plan.plan_id, reply.plan.fingerprint


def question(reply: Reply) -> Question:
    assert reply.question is not None, f"expected a question, got {reply!r}"
    return reply.question


def busy_under(reply: Reply, row: str) -> str | None:
    """The busy line right under the line of `row`, or None when the next line is not one."""
    lines = reply.text.split("\n")
    at = [n for n, line in enumerate(lines) if row in line]
    assert len(at) == 1, f"the row {row!r} is not one line of {reply.text!r}"
    after = lines[at[0] + 1] if at[0] + 1 < len(lines) else ""
    return after if after.startswith(BUSY_PREFIX) else None


def busy_lines(reply: Reply) -> list[str]:
    return [line for line in reply.text.split("\n") if line.startswith(BUSY_PREFIX)]


def item(reply: Reply, title: str) -> tuple[datetime, datetime]:
    """The shown time of `title` among the timed items, as instants."""
    assert reply.plan is not None, f"expected a proposal, got {reply!r}"
    found = [i for i in reply.plan.items if i["title"] == title]
    assert len(found) == 1, f"{title!r} is not one timed item of {reply.plan.items!r}"
    return instant(str(found[0]["start"])), instant(str(found[0]["end"]))


def unplaced(reply: Reply) -> list[str]:
    assert reply.plan is not None, f"expected a proposal, got {reply!r}"
    return [str(u["title"]) for u in reply.plan.unplaced]


def title_of(event: Event) -> Any:
    """`Event.title`, the field the slice adds (None before it exists)."""
    return getattr(event, "title", None)
