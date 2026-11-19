"""Test helpers of the slice new-request-not-answer: the tasks and phrases of the contract's scenes, the
asking drafts of the add-simply world, and a tools-all scene whose when parse answers as told.

Written by the slice tester from the sealed contract `.engine/slices/new-request-not-answer.md`, without the
code. Two worlds hold the scenes. The add-simply world (`NOW` Monday 9 November 2026, 10:07 Berlin, 09:07Z)
holds the route without the tools flag and `try_answer_when` / `try_answer_duration`: its model fake answers
the route with `intent`, the task parse with what was `spoken`, `parse_when` with `ai.when` and
`parse_duration` with `ai.raw_durations`. The tools-all scene (`NOW` Thursday 12 November 2026, 09:07Z) holds
the tools flag, the case question and the clarification: its task parse answers `ai.task`, its route
`plain_intent` or `unsure`, its `choose_option` `ai.option`, and here its `parse_when` answers `ai.when`.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from mamamemory import planning
from mamamemory.config import Config
from mamamemory.replies import Question, Reply
from tests.add_simply_world import AddSimply, ask_when, when, when_question
from tests.several_tasks_world import NOTARY, items, task
from tests.stuck_question_world import asked
from tests.test_one_task_planning import instant, make_config
from tests.tools_all_world import NOW as SCENE_NOW
from tests.tools_all_world import AllAI, Scene

FITTER = "Fitter завдання Finanzamt Umsatzsteuermittel"
BREAD = "купити хліб"
SOAP = "купити мило"
CARD = "карту привітати Раймунда"
WEBER = "пані Вебер"

ADD_BREAD = "Додай задачу купити хліб"
ADD_SOAP = "Додай ще задачу купити мило"
ADD_CARD = "Додай на 24 грудня карту привітати Раймунда"

# Thursday 12 November 2026, 10:00 Berlin = 09:00Z: inside the horizon of the add-simply `NOW`.
THURSDAY = "2026-11-12"
AT_THURSDAY_TEN = "2026-11-12T10:00"
# Tuesday 10 November 2026, 10:00 Berlin = 09:00Z.
AT_TUESDAY_TEN = "2026-11-10T10:00"


def asking_when(w: AddSimply, title: str = FITTER) -> Question:
    """An `add` draft asking «Коли «<title>»? …» (no day, no time said)."""
    return when_question(w.add(task(title, duration_min=None), text=f"додай задачу {title}"), w)


def asking_duration(w: AddSimply, title: str = NOTARY) -> Question:
    """A week draft asking «Скільки часу займе «<title>»?»."""
    return asked(w.plan_week(task(title, duration_min=None)), "duration")


def placed(reply: Reply | None, title: str) -> tuple[datetime, datetime]:
    """The start and the end of `title` in the plan shown."""
    assert reply is not None, "expected a plan, got None"
    found = items(reply)
    assert title in found, (title, found)
    start, end = found[title]
    return instant(start), instant(end)


def asks_when_about(reply: Reply, title: str) -> None:
    """The reply is the «коли?» question about `title` (a new `add` draft, add-simply)."""
    assert ask_when(title) in reply.text, reply
    assert reply.question is not None and reply.question.kind == "when", reply


class WhenAllAI(AllAI):
    """The tools-all fake whose when parse answers `self.when` (not an answer while unset); every call of it
    is recorded in `when_types`."""

    def __init__(self, config: Config) -> None:
        super().__init__(config)
        self.when: dict[str, Any] = when(is_answer=False)
        self.when_types: list[str] = []

    def _answer(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        if "when" in task_type:
            self.calls.append(task_type)
            self.when_types.append(task_type)
            return dict(self.when)
        return super()._answer(task_type, prompt, schema)


@dataclass
class RequestScene(Scene):
    ai: WhenAllAI = field(default_factory=lambda: WhenAllAI(make_config()))

    def task_said(self, title: str, *, duration_min: int | None = None) -> None:
        """The task parse answers one task `title` with no day and no time."""
        self.ai.task = {"title": title, "start_local": None, "duration_min": duration_min}

    def says(
        self,
        text: str,
        message_id: str,
        reply_to: Question | None = None,
        *,
        intent: str,
        title: str,
        now: datetime = SCENE_NOW,
    ) -> Reply:
        """A message by the route: the route names `intent`, the task parse answers `title`."""
        self.ai.plain_intent(intent)
        self.task_said(title)
        return self.send(text, message_id, reply_to, now)

    def asking_when(self, title: str = FITTER) -> Question:
        """An `add` draft asking «Коли «<title>»? …», made by the route."""
        reply = self.says(f"додай задачу {title}", "msg-old", intent="new_task", title=title)
        assert reply.question is not None and reply.question.kind == "when", reply
        assert ask_when(title) in reply.text, reply
        return reply.question

    def case_on_screen(self) -> Question:
        """A note the Розкладач proposes a new case for: «Створити справу «пані Вебер»?» is on the screen."""
        self.ai.plain_intent("note")
        self.ai.new_case(WEBER)
        self.ai.default_name = WEBER
        reply = self.send("запиши: пані Вебер просила рецепт", "msg-note")
        assert reply.question == Question("case", "msg-note", None), reply
        return reply.question

    def clarification(self, text: str = "пані Вебер рецепт") -> Question:
        """The route is unsure between a task and a note: «Не зовсім зрозуміла: …» stands on the screen."""
        self.ai.unsure("new_task", "note")
        reply = self.send(text, "msg-unsure")
        assert reply.question is not None and reply.question.kind == "clarify", reply
        return reply.question

    def draft(self) -> dict[str, Any] | None:
        return self.store.get(self.session.account_id, planning.DRAFT_PATH)

    def titles(self) -> list[str]:
        current = self.draft()
        assert current is not None, "expected a draft"
        return [str(t["title"]) for t in current["tasks"]]

    def mode(self) -> Any:
        current = self.draft()
        assert current is not None, "expected a draft"
        return current.get("mode", "week")
