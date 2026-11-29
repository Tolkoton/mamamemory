"""Test helpers of the slice when-exits: a Tasks fake that records the `due` of every created task, and a
world over `planning.start`, `assistant.handle_message` and `planning.open_question` with `use_tasks=True`.

Written by the slice tester from the sealed contract `.engine/slices/when-exits.md`, without the code.
`NOW` is Friday 20 November 2026, 14:00:00Z = 15:00 Berlin (CET, UTC+1): «зараз 15:00» of J-5#AC-17.
Today 14:30 Berlin = 13:30Z (already past in Berlin, still ahead of 14:00 read as UTC); Saturday 21 November
10:00 Berlin = 09:00Z. Every time below is written by hand.

The model fake answers `parse_when` with `ai.when` as it stands (`when(...)` of add-simply) and records every
such call in `ai.when_types`; a phrase the contract answers without the model must leave that list as it is.
"""

import copy
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, cast

from mamamemory import planning
from mamamemory.replies import Question, QuestionKind, Reply
from tests.add_simply_world import AddSimply, WhenAI, ask_hour, ask_when, when
from tests.google_tasks_world import TasksCalendar
from tests.several_tasks_world import task
from tests.time_limits_world import RecordingStore, plain

NOW = datetime(2026, 11, 20, 14, 0, 0, tzinfo=UTC)
TODAY = "2026-11-20"
SATURDAY = "2026-11-21"

NOTARY = "Подзвонити нотаріусу"
PHARMACY = "Аптека"
DOCTOR = "Лікар"
BREAD = "Купити хліб"

DECLINED = "Добре, нічого не записую."
NOT_ACTUAL = "Це питання вже не актуальне."
ASK_WHICH_TASK = "Яку задачу додати?"
EXAMPLE = "Скажіть день і годину, наприклад «у п'ятницю о десятій»."
OFFER_UNTIMED = "Записати без часу, у список задач?"
OFFER_DAY_PREFIX = "Записати в список задач до "
OFFER_DAY_SUFFIX = ", без години?"
CANCEL = ["Скасувати"]
YES_NO = ["так", "ні"]
REFUSALS = ("не треба", "ні", "нічого", "скасуй", "відміни", "скасувати", "стоп")
REPEATS = ("що", "повтори", "яку саме", "зачекай", "ще раз")
NO_TIME = when()
"""`parse_when`: an answer, no day and no time («не знаю», «колись»)."""


def past_today(hhmm: str, title: str) -> str:
    """The contract's reply to a time today that is already past."""
    return f"{hhmm} сьогодні вже минула. На коли «{title}»?"


def which_task_kind() -> QuestionKind:
    """The kind the slice adds to `QuestionKind`."""
    return cast(QuestionKind, "which_task")


class DueCalendar(TasksCalendar):
    """`TasksCalendar` whose `insert_task` takes the contract's optional `due` and records it."""

    def __init__(self) -> None:
        super().__init__(honour_409=True)
        self.tasks_due: list[tuple[str, date | None]] = []

    def insert_task(self, title: str, due: date | None = None) -> str:
        self.tasks_due.append((title, due))
        return super().insert_task(title)


@dataclass
class Exits(AddSimply):
    ai: WhenAI = field(default_factory=WhenAI)
    calendar: DueCalendar = field(default_factory=DueCalendar)
    store: RecordingStore = field(default_factory=RecordingStore)
    ask_limits: bool = False
    ask_priorities: bool = False
    use_tasks: bool = True

    def first(self, *spoken: dict[str, Any], text: str = "додай задачу", now: datetime = NOW) -> Reply:
        """«додай задачу»: the model parses `spoken`; `planning.start(week=False)`."""
        return self.add(*spoken, text=text, now=now)

    def reply(
        self, text: str, question: Question | None, *, reads: dict[str, Any] = NO_TIME, now: datetime = NOW
    ) -> Reply:
        """One phrase through `handle_message` with `reply_to` = `question`; `parse_when` reads it as
        `reads`."""
        self.ai.when = dict(reads)
        self.ai.intent = "other"
        return self.message(text, question, now=now)

    def reopen(self, now: datetime = NOW) -> Reply:
        """The screen is opened again: `planning.open_question`."""
        found = self.opened(now=now)
        assert found is not None, "expected an open question on reopening"
        return found.reply

    def when_calls(self) -> int:
        return len(self.ai.when_types)

    def nothing_written(self) -> bool:
        return self.calendar.created == [] and self.calendar.tasks_due == []

    def copy_into(self, other: "Exits") -> None:
        """The draft as the store holds it, put into `other`'s store (another process, the same Firestore)."""
        current = self.draft()
        assert current is not None, "expected a draft"
        other.store.set(other.session.account_id, planning.DRAFT_PATH, copy.deepcopy(current))


def exits() -> Exits:
    return Exits(WhenAI(), DueCalendar(), RecordingStore(), False, False, True)


def asked(reply: Reply | None, w: Exits) -> Question:
    """`Question("when", <plan_id>, None)`, no plan shown."""
    assert reply is not None, "expected the when question, got None"
    assert reply.question == Question("when", w.plan_id(), None), reply
    assert reply.plan is None, reply
    return reply.question


def is_when(reply: Reply, title: str) -> bool:
    """The plain «Коли «…»?» / «О котрій годині «…»?» of `title`."""
    return ask_when(title) in reply.text or ask_hour(title) in reply.text


def is_example(reply: Reply) -> bool:
    return EXAMPLE in plain(reply.text)


def is_offer(reply: Reply) -> bool:
    """«Записати без часу, у список задач?» or «Записати в список задач до <день>, без години?»."""
    text = reply.text
    return OFFER_UNTIMED in text or (OFFER_DAY_PREFIX in text and OFFER_DAY_SUFFIX in text)


def declined(reply: Reply) -> None:
    assert reply.text == DECLINED, reply
    assert reply.question is None, reply
    assert reply.plan is None, reply


def notary() -> dict[str, Any]:
    return task(NOTARY, duration_min=None)


def doctor_tomorrow() -> dict[str, Any]:
    return task(DOCTOR, start_local="2026-11-21T10:00", duration_min=60)
