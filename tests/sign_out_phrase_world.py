"""Test helpers of the slice sign-out-phrase: the three phrases of the contract, the answer written by hand, a
calendar that logs every call it gets (Calendar and Tasks alike), and a scene that builds every state of I1's
domain the lawful way, then sends one phrase with the route naming an intent.

Written by the slice tester from the sealed contract `.engine/slices/sign-out-phrase.md`, without the code.
The scene is the new-request-not-answer scene (`NOW` Thursday 12 November 2026, 09:07Z; the deadline far
ahead; its model fake answers every skill the states need, and its `run_tools` is the real tool loop of `AI`
over a stand-in client whose model answers text and calls no tool). Generated ids are a counter in every run
(`counted_ids`), so two runs that build the same state make the same ids, and their stores can be compared.
"""

import copy
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, cast

from mamamemory import access, planning
from mamamemory import cases as case_module
from mamamemory.cases import documents
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_work import AgendaItem, GoogleWork, TaskItem
from mamamemory.replies import Question, Reply
from tests.new_request_world import RequestScene
from tests.show_document_world import BUCKET, material_data
from tests.test_one_task_planning import shown
from tests.tools_all_world import NOW, counted_ids, tool_named
from tests.work_recall_world import ZoneCalendar

SIGN_OUT = "Натисніть «Що я вмію», а внизу — «Вийти»."
"""J-4 4b word for word, as the contract's Seam quotes it."""
PHRASES = ("як вийти з акаунта?", "вийди з акаунта", "як мені вилогінитись?")
ASK = PHRASES[0]
OTHER_HINT = "other — щось інше."
"""The route prompt's line the sign-out line stands before (Seam, `_route_prompt`)."""
SCHMIDT = "пані Шмідт"
MEDS = "купити ліки"
WRITES = (
    "insert_event",
    "insert_task",
    "complete_task",
    "delete_task",
    "delete_event",
    "patch_task",
    "move_event",
)
"""Every call of the calendar fake that changes Google."""


class PhraseCalendar(ZoneCalendar):
    """The work-recall calendar (it logs `timezone` and every Calendar and Tasks call of `SpyCalendar`) that
    also finds, lists and changes tasks and events. Every call is logged by its name; a change is only logged.
    `find_tasks` and `list_open_tasks` answer `tasks` whatever the text; `find_events*` answer nothing."""

    def __init__(self) -> None:
        super().__init__()
        self.tasks: list[TaskItem] = []

    def list_open_tasks(self) -> list[Any]:
        self.log.append("list_open_tasks")
        return list(self.tasks)

    def find_tasks(self, text: str) -> list[TaskItem]:
        self.log.append("find_tasks")
        return list(self.tasks)

    def find_events(self, text: str, time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        self.log.append("find_events")
        return []

    def find_events_any(self, texts: list[str], time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        self.log.append("find_events_any")
        return []

    def list_agenda(self, time_min: datetime, time_max: datetime) -> list[AgendaItem]:
        self.log.append("list_agenda")
        return []

    def insert_task(self, title: str) -> str:
        self.log.append("insert_task")
        return "new-task"

    def complete_task(self, task_id: str, *, due: str = "") -> bool:
        self.log.append("complete_task")
        return True

    def delete_task(self, task_id: str, *, due: str = "") -> bool:
        self.log.append("delete_task")
        return True

    def delete_event(self, event_id: str) -> bool:
        self.log.append("delete_event")
        return True

    def patch_task(self, task_id: str, *, title: str | None = None, due: Any = None) -> bool:
        self.log.append("patch_task")
        return True

    def move_event(self, event_id: str, start: datetime, end: datetime) -> bool:
        self.log.append("move_event")
        return True


@dataclass
class PhraseScene(RequestScene):
    calendar: PhraseCalendar = field(default_factory=PhraseCalendar)

    # --- the states of I1's domain, each made the lawful way ------------------------------------

    def plan_shown(self) -> Question:
        """A plan of one task shown with «Записати?» (`planning.start`, the task 30 minutes long)."""
        self.ai.task = {"title": "подзвонити нотаріусу", "start_local": None, "duration_min": 30}
        reply = planning.start(
            self.session,
            "у четвер подзвонити нотаріусу",
            ai=cast(AI, self.ai),
            calendar=cast(GoogleWork, self.calendar),
            store=self.store,
            now=NOW,
            config=self.config,
        )
        plan_id, fingerprint = shown(reply)
        return Question("plan", plan_id, fingerprint)

    def asking_duration(self) -> Question:
        """A week draft asking how long its task takes; the duration parse then refuses (no duration)."""
        self.ai.task = {"title": "подзвонити нотаріусу", "start_local": None, "duration_min": None}
        self.ai.plain_intent("plan_week")
        reply = self.send("сплануй тиждень: подзвонити нотаріусу", "msg-week")
        assert reply.question is not None and reply.question.kind == "duration", reply
        self.ai.duration = {"duration_min": None}
        return reply.question

    def action_on_screen(self) -> Question:
        """«Видалити «купити ліки»?» with «так» «ні»: the proposal of `tasks_delete` over one found task."""
        self.calendar.tasks = [TaskItem(id="t-1", title=MEDS)]
        context = self.context("видали задачу купити ліки", "msg-act")
        reply = tool_named("tasks_delete").run(context, {"title": MEDS}).reply
        assert reply is not None and reply.question is not None and reply.question.kind == "action", reply
        return reply.question

    def put_document(self, material_id: str, case_id: str, created: datetime) -> None:
        """A photo of the case as `cases.add_file` keeps it (with the `gs_uri` of its object)."""
        account = self.session.account_id
        data = material_data(
            "photo",
            f"фото {material_id}",
            case_id,
            mime="image/jpeg",
            gs_uri=f"gs://{BUCKET}/{account}/{material_id}",
            created=created,
        )
        self.store.set(account, f"{case_module.MATERIALS}/{material_id}", data)

    def two_documents(self) -> None:
        self.put_case("c-1", SCHMIDT, "лікарка")
        self.put_document("p-1", "c-1", datetime(2026, 11, 10, 9, 0, tzinfo=UTC))
        self.put_document("p-2", "c-1", datetime(2026, 11, 11, 9, 0, tzinfo=UTC))

    def show(self, case_name: str | None) -> Reply:
        return documents.show(
            self.session,
            case_name,
            store=self.store,
            ai=cast(AI, self.ai),
            calendar=cast(GoogleWork, self.calendar),
        )

    def document_case(self) -> Question:
        """«Документ якої справи? …» on the screen; the case parse then names no case."""
        self.two_documents()
        reply = self.show(None)
        assert reply.question is not None and reply.question.kind == "document_case", reply
        self.ai.pick_value(None)
        return reply.question

    def document_choose(self) -> Question:
        """«Документи справи «пані Шмідт». Який показати?» with two buttons; the choice then names none."""
        self.two_documents()
        self.ai.pick(SCHMIDT)
        reply = self.show(SCHMIDT)
        assert reply.question is not None and reply.question.kind == "document_choose", reply
        self.ai.pick_value(None)
        return reply.question

    def signed_out(self) -> dict[str, Any] | None:
        return copy.deepcopy(self.store.get(self.session.account_id, access.SIGN_OUT_PATH))


def nothing(scene: PhraseScene) -> Question | None:
    return None


def asking_draft(scene: PhraseScene) -> Question | None:
    scene.asking_when()
    return None


def plan_on_record(scene: PhraseScene) -> Question | None:
    scene.plan_shown()
    return None


def plan_question(scene: PhraseScene) -> Question | None:
    """A plan shown with «Записати?» and the phrase sent under it.

    plan-edit-exits (Seam): under `plan` the phrase goes to `planning.answer_plan` first, whose
    `parse_edit` reads a request to sign out as `new_command` («питання чи інше прохання») — `None`,
    and the phrase goes the path without a question (`reply_to = None`)."""
    question = scene.plan_shown()
    scene.ai.passes_plan()
    return question


STATES: dict[str, Callable[[PhraseScene], Question | None]] = {
    "nothing": nothing,
    "asking draft, no reply_to": asking_draft,
    "plan shown, no reply_to": plan_on_record,
    "plan question": plan_question,
    "case question": PhraseScene.case_on_screen,
    "action question": PhraseScene.action_on_screen,
    "document case question": PhraseScene.document_case,
    "document choose question": PhraseScene.document_choose,
    "clarification without a choice": lambda scene: scene.clarification(),
    "when question, refused": lambda scene: scene.asking_when(),
    "duration question, refused": PhraseScene.asking_duration,
}
"""Every `reply_to` of I1's domain and the three states of the account it names, each made as it arises."""


@dataclass
class Outcome:
    reply: Reply | tuple[str, str]
    """The last reply, or the type of the error that left `handle_message`."""
    documents: dict[str, Any]
    calendar: list[str]
    """The calls the calendar got from the phrase (not from building the state)."""
    signed_out: dict[str, Any] | None
    models: list[str]
    """The model skills the phrase asked, in order (`route` among them when it was asked)."""


def run(state: str, *, flag: bool, intent: str, phrase: str = ASK, times: int = 1) -> Outcome:
    """Builds `state` in a fresh scene, turns the tools flag on or leaves it off, lets the route name
    `intent`, and sends `phrase` `times` times under the state's `reply_to` (a new message id each time)."""
    with counted_ids():
        scene = PhraseScene()
        reply_to = STATES[state](scene)
        if flag:
            scene.flag_on()
        scene.ai.plain_intent(intent)
        mark, asked = len(scene.calendar.log), len(scene.ai.calls)
        reply: Reply | tuple[str, str] = ("not sent", "")
        for n in range(times):
            try:
                reply = scene.send(phrase, f"msg-out-{n}", reply_to)
            except Exception as error:  # the outcome is compared whatever it is
                reply = ("raised", type(error).__name__)
        return Outcome(
            reply=reply,
            documents=scene.documents(),
            calendar=list(scene.calendar.log[mark:]),
            signed_out=scene.signed_out(),
            models=list(scene.ai.calls[asked:]),
        )


def text_of(reply: Reply | tuple[str, str]) -> str:
    assert isinstance(reply, Reply), f"expected a reply, got {reply!r}"
    return reply.text


def hint_before_other(prompt: str) -> str:
    """The route prompt from its last mention of `sign_out` before «other — щось інше.» up to that line."""
    other_at = prompt.find(OTHER_HINT)
    assert other_at >= 0, f"the route prompt has no «{OTHER_HINT}»: {prompt!r}"
    hint_at = prompt.rfind("sign_out", 0, other_at)
    assert hint_at >= 0, f"no sign_out before «{OTHER_HINT}» in the route prompt: {prompt!r}"
    return prompt[hint_at:other_at]
