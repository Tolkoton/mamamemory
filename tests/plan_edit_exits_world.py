"""Test helpers of the slice plan-edit-exits: a model fake that answers `parse_edit` with the slice's
`ANSWER_SCHEMA` kinds, `route` with an intent and records `run_tools`; a world over `planning.answer_plan`
and `assistant.handle_message` with one proposal shown.

Written by the slice tester from the sealed contract `.engine/slices/plan-edit-exits.md`, without the code.
`NOW` is Monday 9 November 2026, 10:07 Berlin (CET, UTC+1). The proposal is one meeting on Thursday
12 November, 11:00–12:00 Berlin = 10:00Z–11:00Z. The names the slice adds (`planning.answer_plan`,
`planning.ANSWER_SCHEMA`) are reached through `new(...)`, so these files are read by the type-checker before
the names exist.

The fake answers each phrase with what the test sets for it (`say(..., parse=..., intent=...)`); the setting
is taken back after the phrase, so a phrase the test sets nothing for is `unclear` to `parse_edit` and has
no intent for `route`.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, cast

from mamamemory import planning
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.replies import Question, Reply
from tests.google_tasks_world import TasksCalendar
from tests.several_tasks_world import task
from tests.test_one_task_planning import NOW
from tests.time_limits_world import RecordingStore
from tests.voice_edits_world import EditAI, Editing

MEETING = "Зустріч з Ганною"
BREAD = "Купити хліб"
MILK = "Купити молоко"
MEETING_SAID = "в четвер об 11-й зустріч з Ганною"
MEETING_ROW = "четвер, 12 листопада, 11:00–12:00 — Зустріч з Ганною"
"""The row of the proposal (and of the report after the write), without «Пропоную»."""

NOT_ACTUAL = "Це питання вже не актуальне."
NOT_UNDERSTOOD_EDIT = "Не зрозуміла правку. Скажіть, що змінити: час, назву чи прибрати."
DECLINED = "Добре, нічого не записую."
GIVE_UP = "Добре, нічого не записую. Скажіть усе заново."
WRITING_NOW = "Записую, хвилинку."
CANNOT = "Не зрозуміла. Скажіть «що ти вмієш?» — розкажу."
TOOLS_FLAG = "settings/use_tools"


def cannot_change(rows: str) -> str:
    """The second miss in a row: «Не виходить змінити …» with the rows of the proposal."""
    return (
        f"Не виходить змінити. «так» — записати, як є: {rows}; «ні» — нічого не записувати, "
        "і скажіть усе заново."
    )


def new(owner: object, name: str) -> Any:
    """A name the slice adds to `owner`."""
    return getattr(owner, name)


def utc(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 11, day, hour, minute, tzinfo=UTC)


def parsed(
    kind: str,
    *,
    number: int | None = None,
    op: str | None = None,
    day: str | None = None,
    start_local: str | None = None,
    end_local: str | None = None,
    duration_min: int | None = None,
    not_before_local: str | None = None,
) -> dict[str, Any]:
    """One answer of `parse_edit` in the contract's `ANSWER_SCHEMA`."""
    return {
        "kind": kind,
        "number": number,
        "op": op,
        "day": day,
        "start_local": start_local,
        "end_local": end_local,
        "duration_min": duration_min,
        "not_before_local": not_before_local,
    }


UNCLEAR = parsed("unclear")
ADD = parsed("add")
NEW_COMMAND = parsed("new_command")


def end_at(end_local: str, number: int = 1) -> dict[str, Any]:
    return parsed("edit", number=number, op="end", end_local=end_local)


def lasting(minutes: int, number: int = 1) -> dict[str, Any]:
    return parsed("edit", number=number, op="duration", duration_min=minutes)


class ExitsAI(EditAI):
    """`EditAI` whose `parse_edit` answers `self.answer`, whose `route` answers `self.intent`, and whose
    `run_tools` is recorded and answers `self.tools_reply`. `fail_parse` makes the next `parse_edit` raise."""

    def __init__(self, *tasks: dict[str, Any]) -> None:
        super().__init__(*tasks)
        self.answer: dict[str, Any] = dict(UNCLEAR)
        self.edit_schemas: list[dict[str, Any]] = []
        self.tools_reply: Reply | None = None
        self.tools_texts: list[str] = []
        self.fail_parse = False
        self.during_parse: Callable[[], None] | None = None
        """Runs inside the next `parse_edit`, before it answers (a concurrent request)."""

    def generate_json(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        if task_type == "parse_edit":
            self.calls.append(task_type)
            self.edit_prompts.append(prompt)
            self.edit_schemas.append(schema)
            if self.during_parse is not None:
                hook, self.during_parse = self.during_parse, None
                hook()
            if self.fail_parse:
                self.fail_parse = False
                raise RuntimeError("fake: the model did not answer")
            return dict(self.answer)
        return super().generate_json(task_type, prompt, schema)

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
        self.calls.append("run_tools")
        self.tools_texts.append(user_text)
        return self.tools_reply

    def count(self, task_type: str) -> int:
        return self.calls.count(task_type)


@dataclass
class Exits(Editing):
    ai: ExitsAI = field(default_factory=ExitsAI)
    calendar: TasksCalendar = field(default_factory=TasksCalendar)
    store: RecordingStore = field(default_factory=RecordingStore)

    def show(self, *tasks: dict[str, Any], text: str = MEETING_SAID) -> Reply:
        """The proposal is shown: `planning.start` on the tasks the model parses (the meeting by default)."""
        self.ai.says(*(tasks or (meeting(),)))
        reply = self.start(text)
        assert reply.plan is not None and reply.question is not None, f"expected a proposal, got {reply!r}"
        assert reply.question.kind == "plan", reply
        return reply

    def say(
        self,
        text: str,
        reply_to: Question | None,
        *,
        parse: dict[str, Any] | None = None,
        intent: str | None = None,
        now: datetime = NOW,
    ) -> Reply:
        """One phrase through `handle_message`; the model reads it as `parse` / `intent`."""
        self.ai.answer = dict(parse if parse is not None else UNCLEAR)
        self.ai.intent = intent
        try:
            return self.message(text, reply_to, now=now)
        finally:
            self.ai.answer = dict(UNCLEAR)
            self.ai.intent = None

    def answer_plan(
        self,
        plan_id: str,
        fingerprint: str | None,
        text: str,
        *,
        parse: dict[str, Any] | None = None,
        now: datetime = NOW,
    ) -> Reply | None:
        """`planning.answer_plan`; the model reads the phrase as `parse`."""
        self.ai.answer = dict(parse if parse is not None else UNCLEAR)
        try:
            result: Reply | None = new(planning, "answer_plan")(
                self.session,
                plan_id,
                fingerprint,
                text,
                ai=cast(AI, self.ai),
                calendar=cast(GoogleWork, self.calendar),
                store=self.store,
                now=now,
                config=self.config,
            )
            return result
        finally:
            self.ai.answer = dict(UNCLEAR)

    def tools_on(self) -> None:
        self.store.set(self.session.account_id, TOOLS_FLAG, {"on": True})

    def events(self) -> list[tuple[str, datetime, datetime]]:
        return [(e.title, e.start, e.end) for e in self.tc.created]

    def nothing_written(self) -> bool:
        return self.tc.insert_calls == [] and self.tc.insert_task_calls == 0 and self.tc.complete_calls == []


def meeting(start_local: str = "2026-11-12T11:00:00", minutes: int = 60) -> dict[str, Any]:
    return task(MEETING, start_local=start_local, duration_min=minutes)


def bread(start_local: str = "2026-11-12T15:00:00") -> dict[str, Any]:
    return task(BREAD, start_local=start_local, duration_min=30)


def exits() -> Exits:
    return Exits(
        ai=ExitsAI(),
        calendar=TasksCalendar(),
        store=RecordingStore(),
        ask_limits=False,
        ask_priorities=False,
        use_tasks=False,
    )


def items_of(reply: Reply) -> list[tuple[str, str, str]]:
    """The timed items of the proposal: (title, start ISO, end ISO)."""
    assert reply.plan is not None, f"expected a proposal, got {reply!r}"
    return [(str(i["title"]), str(i["start"]), str(i["end"])) for i in reply.plan.items]


def titles_of(reply: Reply) -> set[str]:
    assert reply.plan is not None, f"expected a proposal, got {reply!r}"
    every = [*reply.plan.items, *reply.plan.untimed, *reply.plan.unplaced]
    return {str(i["title"]) for i in every}


def instant(iso: str) -> datetime:
    return datetime.fromisoformat(iso).astimezone(UTC)


def next_reply_to(reply: Reply) -> Question | None:
    """What the page sends as `reply_to` after this reply (`message.js` `nextReplyTo`): its question."""
    return reply.question
