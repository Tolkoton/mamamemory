"""Test helpers of the slice tools-all: one model fake that answers every skill the eight new tools reach
(the route, the note's Розкладач, the material's choice, the case and work answers), whose `run_tools` is
the real tool loop of `AI` over a stand-in `google-genai` client; and a scene that runs the same phrase on
the same state twice: through `handle_message` without the flag (the route), and through `tool.run`.

Written by the slice tester from the sealed contract `.engine/slices/tools-all.md`, without the code.
`NOW` is Thursday 12 November 2026, 09:07Z; the clock of the scene stands at `NOW`; the deadline is far
ahead of the wall clock, so neither the loop nor a skill sees it passed. Generated ids (`uuid4`) are a
counter in both runs, and a 32-hex id is compared up to its renaming in the order it first appears.
"""

import copy
import json
import re
import sys
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, cast

from mamamemory import assistant, tools
from mamamemory.config import Config
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.replies import Question, Reply
from mamamemory.tools import Tool, ToolContext
from tests.case_recall_world import CaseRecall, CaseRecallAI
from tests.move_material_world import case_number, material_number
from tests.note_to_case_world import fill
from tests.test_one_task_planning import make_config
from tests.tools_loop_world import FakeClient, answer, call, scripted, text_part

NOW = datetime(2026, 11, 12, 9, 7, tzinfo=UTC)
DEADLINE = datetime(2036, 1, 1, tzinfo=UTC)
FLAG = "settings/use_tools"
MSG = "msg-7"

NEW_TOOLS = [
    "tasks_add",
    "plan_week",
    "case_note",
    "case_move",
    "case_recall",
    "journal_working_on",
    "journal_ask",
    "help",
]
INTENT = {
    "tasks_add": "new_task",
    "plan_week": "plan_week",
    "case_note": "note",
    "case_move": "move",
    "case_recall": "recall",
    "journal_working_on": "working_on",
    "journal_ask": "work_question",
    "help": "help",
}
PHRASE = {
    "tasks_add": "додай задачу купити хліб",
    "plan_week": "сплануй мені тиждень",
    "case_note": "запиши до пані Шмідт, що в неї алергія на пеніцилін",
    "case_move": "нотатку про ТТГ перенеси в пан Мюллер",
    "case_recall": "що ми знаємо про пані Шмідт?",
    "journal_working_on": "зараз працюю над звітом для каси",
    "journal_ask": "що я робила вчора?",
    "help": "що ти вмієш?",
}
STATES = ["empty", "draft", "cases", "journal", "all"]
"""The states of the account in I1's domain; `all` is the draft, the cases and the journal together."""


def tool_named(name: str) -> Tool:
    found = getattr(tools, name)
    assert isinstance(found, Tool), name
    return found


class AllAI(CaseRecallAI):
    """The case-recall fake that also answers `choose_material` (a material by the first words of its text, a
    case by its name, as `move_material_world` does). `fail_once[task_type]` makes the first call of that type
    raise after it is recorded. `run_tools` is the real loop of `AI` over a client whose model calls
    `loop_call` (a tool name) once and then answers text; every call of `run_tools` is recorded."""

    def __init__(self, config: Config) -> None:
        super().__init__()
        self.pick_move: tuple[str | None, str | None] = (None, None)
        self.fail_once: dict[str, int] = {}
        self.loop_call: str | None = None
        self.loop_runs: list[dict[str, Any]] = []
        self.config = config

    def _answer(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        if self.fail_once.get(task_type, 0) > 0:
            self.fail_once[task_type] -= 1
            raise RuntimeError(f"model failed on {task_type}")
        if task_type == "choose_material":
            self.calls.append(task_type)
            material, case = self.pick_move
            return {
                "material": material_number(prompt, material) if material is not None else None,
                "case": case_number(prompt, case, [material] if material is not None else [])
                if case is not None
                else None,
                "new_case": None,
            }
        if task_type == "describe_case":
            self.calls.append(task_type)
            return fill(schema, "опис справи")
        return super()._answer(task_type, prompt, schema)

    def run_tools(
        self,
        task_type: str,
        system: str,
        user_text: str,
        tool_list: list[Any],
        context: Any,
        *,
        max_steps: int | None = None,
    ) -> Reply | None:
        self.loop_runs.append(
            {"system": system, "names": [t.name for t in tool_list], "context": context, "text": user_text}
        )
        if self.loop_call is None:
            script = scripted(answer(text_part("нічого")))
        else:
            script = scripted(answer(call(self.loop_call, {}, "c-1")), answer(text_part("готово")))
        client = FakeClient(script)
        real = AI(lambda: client, self.config)
        if max_steps is None:
            got = real.run_tools(task_type, system, user_text, tool_list, context)
        else:
            got = real.run_tools(task_type, system, user_text, tool_list, context, max_steps=max_steps)
        assert got is None or isinstance(got, Reply), got
        return got


class Clock:
    def __init__(self, at: datetime = NOW) -> None:
        self.at = at

    def __call__(self) -> datetime:
        return self.at


@dataclass
class Scene(CaseRecall):
    config: Config = field(default_factory=make_config)
    ai: AllAI = field(default_factory=lambda: AllAI(make_config()))
    clock: Any = field(default_factory=Clock)

    # --- the state of the account ---------------------------------------------------------------

    def set_state(self, state: str) -> None:
        if state in ("draft", "all"):
            self.ai.task = {"title": "подзвонити нотаріусу", "start_local": None, "duration_min": None}
            self.ai.plain_intent("plan_week")
            reply = self.send("у четвер подзвонити нотаріусу", "msg-draft")
            assert reply.question is not None, reply
        if state in ("cases", "all"):
            self.put_case("case-1", "пані Шмідт", "лікарка, щитовидка")
            self.put_case("case-2", "пан Мюллер", "податки")
            self.put_material("mat-1", "ТТГ 4,9, повторити через шість тижнів", "case-1")
            self.put_material("mat-2", "декларація за 2025 рік", "case-2")
        if state in ("journal", "all"):
            self.put("w-1", "звіт для каси", "2026-11-11T10:00:00+00:00")
            self.put("w-2", "договір оренди", "2026-11-11T14:00:00+00:00")

    def prepare(self, tool: str) -> None:
        """What the model fake answers for the skill of `tool`."""
        self.ai.plain_intent(INTENT[tool])
        self.ai.task = {"title": "купити хліб", "start_local": None, "duration_min": 30}
        self.ai.file_to("пані Шмідт")
        self.ai.default_name = "пані Шмідт"
        self.ai.pick("пані Шмідт")
        self.ai.pick_move = ("ТТГ 4,9", "пан Мюллер")
        self.ai.calls.clear()

    def flag_on(self) -> None:
        self.store.set(self.session.account_id, FLAG, {"on": True})

    # --- the two paths --------------------------------------------------------------------------

    def send(
        self, text: str, message_id: str | None = MSG, reply_to: Question | None = None, now: datetime = NOW
    ) -> Reply:
        return assistant.handle_message(
            self.session,
            text,
            reply_to,
            ai=cast(AI, self.ai),
            calendar=cast(GoogleWork, self.calendar),
            store=self.store,
            config=self.config,
            now=now,
            message_id=message_id,
            deadline=DEADLINE,
            clock=self.clock,
        )

    def context(self, text: str, message_id: str | None = MSG, clock: Any = "scene") -> ToolContext:
        return ToolContext(
            session=self.session,
            text=text,
            now=NOW,
            deadline=DEADLINE,
            store=self.store,
            calendar=cast(GoogleWork, self.calendar),
            ai=cast(AI, self.ai),
            config=self.config,
            message_id=message_id,
            pending_action=None,
            clock=self.clock if clock == "scene" else clock,
        )

    def run(self, tool: str, text: str, message_id: str | None = MSG) -> tools.ToolResult:
        return tool_named(tool).run(self.context(text, message_id), {})

    def documents(self) -> dict[str, Any]:
        """Every document of the store, by its full path."""
        return copy.deepcopy(dict(vars(self.store)["_documents"]))


def scene(state: str = "empty", tool: str | None = None) -> Scene:
    made = Scene()
    made.set_state(state)
    if tool is not None:
        made.prepare(tool)
    return made


# --- generated ids --------------------------------------------------------------------------------

HEX32 = re.compile(r"\b[0-9a-f]{32}\b")


@contextmanager
def counted_ids() -> Iterator[None]:
    """`uuid4` of the `uuid` module and of every loaded `mamamemory` module that holds it is a counter
    starting at 1: two runs that make ids in the same order make the same ids."""
    original = uuid.uuid4
    counter = iter(range(1, 1_000_000))

    def counted() -> uuid.UUID:
        return uuid.UUID(int=next(counter) | (4 << 76) | (1 << 63))

    patched: list[Any] = [uuid]
    for name, module in list(sys.modules.items()):
        if name.startswith("mamamemory") and getattr(module, "uuid4", None) is original:
            patched.append(module)
    for module in patched:
        module.uuid4 = counted
    try:
        yield
    finally:
        for module in patched:
            module.uuid4 = original


def renamed(value: Any) -> str:
    """`value` as JSON, every 32-hex id renamed `<id-N>` in the order it first appears."""
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, default=repr)
    names: dict[str, str] = {}

    def rename(found: re.Match[str]) -> str:
        return names.setdefault(found.group(0), f"<id-{len(names) + 1}>")

    return HEX32.sub(rename, text)


def outcome(run: Callable[[], Any]) -> Any:
    """What the run gave, or the type of the error that left it."""
    try:
        return run()
    except Exception as error:  # the outcome is compared whatever it is
        return ("raised", type(error).__name__)


def by_route(tool: str, state: str, text: str, message_id: str | None = MSG) -> tuple[Any, dict[str, Any]]:
    """The reply and the documents after the route names the intent of `tool`, without the flag."""
    with counted_ids():
        made = scene(state, tool)
        reply = outcome(lambda: made.send(text, message_id))
    return reply, made.documents()


def by_tool(tool: str, state: str, text: str, message_id: str | None = MSG) -> tuple[Any, dict[str, Any]]:
    """The result of `tool.run` and the documents after it, on the same state."""
    with counted_ids():
        made = scene(state, tool)
        result = outcome(lambda: made.run(tool, text, message_id))
    return result, made.documents()
