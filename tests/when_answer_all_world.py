"""Test helpers of the slice when-answer-all: the owner's three tasks of 20 November 2026, an answer of
`parse_when` in the form of `WHEN_ALL_SCHEMA`, and the add-simply world with `now` on every call.

Written by the slice tester from the sealed contract `.engine/slices/when-answer-all.md`, without the code.
`NOW` is Friday 20 November 2026, 11:35:41Z = 12:35:41 Berlin (CET, UTC+1): the moment of the owner's answer.
Every time is written by hand in UTC. The model fake is the add-simply one: it answers `parse_when` with
`ai.when` as it stands and records the task type, the prompt and the schema of every such call; every model
call of any kind is counted in `ai.calls`.
"""

import copy
from datetime import UTC, datetime
from typing import Any

from mamamemory.replies import Question, Reply
from tests.add_simply_world import AddSimply, WhenAI, ask_hour, ask_when, when_question
from tests.google_tasks_world import TasksCalendar
from tests.several_tasks_world import items, task
from tests.test_one_task_planning import instant
from tests.time_limits_world import RecordingStore

NOW = datetime(2026, 11, 20, 11, 35, 41, tzinfo=UTC)
TODAY = "2026-11-20"
SATURDAY = "2026-11-21"
SUNDAY = "2026-11-22"

LUZ = "Пропрацювати зустріч з Люцом"
REPORT = "Підготувати звіт"
MAIL = "Розібрати пошту"
CALL = "зателефонувати сестрі"
BREAD = "купити хліб"

OWNERS_ANSWER = (
    "від зараз до 15 по 1:00 пропрацюю зустріч з Люцом, від 1:00 до 3:00 підготую звіт, "
    "з 3:00 до 6:00 розберу пошту"
)
NAMED_OUTSIDE = "Цей час уже минув або він далі ніж за тиждень."
NOT_ACTUAL = "Це питання вже не актуальне."


def row(
    task_id: str,
    *,
    day: str | None = None,
    start_local: str | None = None,
    end_local: str | None = None,
    from_now: bool = False,
) -> dict[str, Any]:
    """One row of `others` as the model gives it."""
    return {
        "task_id": task_id,
        "day": day,
        "start_local": start_local,
        "end_local": end_local,
        "from_now": from_now,
    }


def answer(
    *,
    is_answer: bool = True,
    day: str | None = None,
    start_local: str | None = None,
    end_local: str | None = None,
    from_now: bool = False,
    others: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """One answer of `parse_when` in the form of `WHEN_ALL_SCHEMA`: the asked task at the top, the rest in
    `others`."""
    return {
        "is_answer": is_answer,
        "day": day,
        "start_local": start_local,
        "end_local": end_local,
        "from_now": from_now,
        "others": [dict(r) for r in others] if others is not None else [],
    }


class AnswerAll(AddSimply):
    """The add-simply world; every call takes its `now`."""

    def answer_at(
        self, plan_id: str, reply: dict[str, Any], text: str = "відповідь", now: datetime = NOW
    ) -> Reply | None:
        """The model reads the answer as `reply`; then `try_answer_when` at `now`."""
        self.ai.when = copy.deepcopy(reply)
        return self.try_when(plan_id, text, now=now)

    def snapshot(self) -> dict[str, dict[str, Any]]:
        """Every task of the draft by its `task_id`, as it stands (a deep copy)."""
        return {str(t["task_id"]): copy.deepcopy(t) for t in self.tasks()}

    def model_calls(self) -> int:
        return len(self.ai.calls)


def answer_all() -> AnswerAll:
    return AnswerAll(WhenAI(), TasksCalendar(honour_409=True), RecordingStore(), True, True, False)


def asking(reply: Reply | None, w: AnswerAll, title: str) -> Question:
    """The when question, about `title` (with or without its day), and no plan shown."""
    question = when_question(reply, w)
    assert reply is not None and (ask_when(title) in reply.text or ask_hour(title) in reply.text), (
        title,
        reply,
    )
    return question


def plan_of(reply: Reply | None) -> dict[str, tuple[datetime, datetime]]:
    """The plan shown: title -> (start, end) instants of every item on time."""
    assert reply is not None and reply.plan is not None, f"expected a plan, got {reply!r}"
    assert reply.question is not None and reply.question.kind == "plan", reply
    return {title: (instant(start), instant(end)) for title, (start, end) in items(reply).items()}


def unplaced(reply: Reply | None) -> list[str]:
    """Titles of the plan's «Не вмістилось»."""
    assert reply is not None and reply.plan is not None, f"expected a plan, got {reply!r}"
    return sorted(str(u["title"]) for u in reply.plan.unplaced)


def written(w: AnswerAll) -> dict[str, tuple[datetime, datetime]]:
    """Every event created in the calendar: title -> (start, end)."""
    found = {e.title: (e.start, e.end) for e in w.calendar.created}
    assert len(found) == len(w.calendar.created), f"an event created twice: {w.calendar.created!r}"
    return found


def three_today(w: AnswerAll, now: datetime = NOW) -> Question:
    """The owner's three tasks for today, no hour and no duration said; the question is about the first."""
    reply = w.add(
        task(LUZ, day=TODAY, duration_min=None),
        task(REPORT, day=TODAY, duration_min=None),
        task(MAIL, day=TODAY, duration_min=None),
        text="додай на сьогодні три задачі",
        now=now,
    )
    question = asking(reply, w, LUZ)
    assert ask_hour(LUZ) in reply.text, reply
    return question


def owners_answer(w: AnswerAll, *, first_end: str = "2026-11-20T13:15") -> dict[str, Any]:
    """The model's reading of the owner's answer, as in the probe: the first from now (12:35) to `first_end`,
    the second 13:00–15:00, the third 15:00–18:00."""
    return answer(
        day=TODAY,
        start_local="2026-11-20T12:35",
        end_local=first_end,
        from_now=True,
        others=[
            row(w.task_id(REPORT), day=TODAY, start_local="2026-11-20T13:00", end_local="2026-11-20T15:00"),
            row(w.task_id(MAIL), day=TODAY, start_local="2026-11-20T15:00", end_local="2026-11-20T18:00"),
        ],
    )
