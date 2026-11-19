"""Test helpers of the slice tools-loop: a fake `google-genai` client that answers each `generate_content`
from a script of real `types.GenerateContentResponse` values and records every call; a model fake for
`assistant.handle_message` whose `run_tools` is recorded; stores with and without the `use_tools` flag.

Written by the slice tester from the sealed contract `.engine/slices/tools-loop.md`, without the code.
`NOW` is Monday 9 November 2026, 10:07 Berlin (09:07Z); Europe/Berlin is UTC+1 in November.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, cast

from google.genai import types

from mamamemory import assistant
from mamamemory.config import Config
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Question, Reply
from mamamemory.tools import Tool, ToolContext, ToolResult
from tests.show_schedule_world import AgendaCalendar, timed, utc
from tests.test_one_task_planning import make_config, make_session

NOW = utc(2026, 11, 9, 9, 7)
LATER = utc(2030, 1, 1)
PAST = utc(2020, 1, 1)
FLAG = "settings/use_tools"


def work(calendar: AgendaCalendar) -> GoogleWork:
    return cast(GoogleWork, calendar)


def week_calendar() -> AgendaCalendar:
    """One event a day: today (Mon 9), tomorrow (Tue 10), this week (Thu 12), next week (Tue 17)."""
    return AgendaCalendar(
        "Europe/Berlin",
        timed("Перукар", utc(2026, 11, 9, 14), utc(2026, 11, 9, 15), utc(2026, 11, 9).date()),
        timed("Лікар", utc(2026, 11, 10, 9), utc(2026, 11, 10, 10), utc(2026, 11, 10).date()),
        timed("Банк", utc(2026, 11, 12, 11), utc(2026, 11, 12, 12), utc(2026, 11, 12).date()),
        timed("Аптека", utc(2026, 11, 17, 8), utc(2026, 11, 17, 9), utc(2026, 11, 17).date()),
    )


# --- the fake google-genai client -----------------------------------------------------------------


def call(name: str, args: dict[str, Any] | None, call_id: str, signature: bytes | None = None) -> types.Part:
    return types.Part(
        function_call=types.FunctionCall(id=call_id, name=name, args=args), thought_signature=signature
    )


def answer(*parts: types.Part) -> types.GenerateContentResponse:
    """A model answer whose one candidate holds these parts (role `model`)."""
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=list(parts)))]
    )


def text_part(text: str) -> types.Part:
    return types.Part(text=text)


EMPTY = types.GenerateContentResponse(candidates=[])


@dataclass
class Sent:
    model: str
    contents: list[Any]
    config: types.GenerateContentConfig


Script = Callable[[int], types.GenerateContentResponse]


class FakeModels:
    def __init__(self, script: Script) -> None:
        self.script = script
        self.sent: list[Sent] = []

    def generate_content(self, *args: Any, **kwargs: Any) -> types.GenerateContentResponse:
        model = kwargs.get("model", args[0] if args else "")
        contents = kwargs.get("contents", args[1] if len(args) > 1 else [])
        config = kwargs.get("config", args[2] if len(args) > 2 else None)
        if isinstance(config, dict):
            config = types.GenerateContentConfig.model_validate(config)
        snapshot = list(contents) if isinstance(contents, list) else [contents]
        self.sent.append(Sent(model, snapshot, cast(types.GenerateContentConfig, config)))
        return self.script(len(self.sent) - 1)


class FakeClient:
    def __init__(self, script: Script) -> None:
        self.models = FakeModels(script)


def scripted(*responses: types.GenerateContentResponse) -> Script:
    """Answers the n-th call with the n-th response; the last one repeats."""
    return lambda n: responses[min(n, len(responses) - 1)]


def raising(error: Exception) -> Script:
    def script(n: int) -> types.GenerateContentResponse:
        raise error

    return script


def real_ai(script: Script, config: Config | None = None) -> tuple[AI, FakeClient]:
    client = FakeClient(script)
    return AI(lambda: client, config or make_config()), client


# --- tools and the context ------------------------------------------------------------------------

NO_PARAMS: dict[str, Any] = {"type": "object", "properties": {}}
CARD = Reply("Картка інструмента")


@dataclass
class Recorder:
    runs: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    def tool(self, name: str, result: ToolResult | Exception, schema: dict[str, Any] | None = None) -> Tool:
        def run(context: ToolContext, args: dict[str, Any]) -> ToolResult:
            self.runs.append((name, dict(args)))
            if isinstance(result, Exception):
                raise result
            return result

        return Tool(name, f"Test tool {name}.", schema or NO_PARAMS, run)


def context(
    calendar: AgendaCalendar | None = None,
    *,
    text: str = "що в мене?",
    deadline: datetime = LATER,
    config: Config | None = None,
    ai: AI | None = None,
) -> ToolContext:
    cfg = config or make_config()
    return ToolContext(
        session=make_session(),
        text=text,
        now=NOW,
        deadline=deadline,
        store=InMemoryStore(),
        calendar=cast(GoogleWork, calendar or week_calendar()),
        ai=ai or AI(lambda: FakeClient(raising(RuntimeError("no model in this test"))), cfg),
        config=cfg,
        message_id=None,
        pending_action=None,
    )


# --- handle_message with a recorded run_tools -----------------------------------------------------


@dataclass
class RunToolsCall:
    task_type: str
    system: str
    user_text: str
    tools: list[Any]
    context: Any
    max_steps: int | None


class ToolsAI:
    """The route answers `{"intent": "schedule"}`; `run_tools` is recorded and answers `tools_answer`."""

    def __init__(self, tools_answer: Reply | None = None) -> None:
        self.tools_answer = tools_answer
        self.run_tools_calls: list[RunToolsCall] = []
        self.prompts: dict[str, list[str]] = {}

    def generate_json(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        self.prompts.setdefault(task_type, []).append(prompt)
        if task_type == "route":
            return {"intent": "schedule"}
        return {}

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
        self.run_tools_calls.append(RunToolsCall(task_type, system, user_text, tools, context, max_steps))
        return self.tools_answer


class FailingFlagStore(InMemoryStore):
    """Every read of `settings/use_tools` fails; every other path works."""

    def get(self, account_id: str, path: str) -> dict[str, Any] | None:
        if path == FLAG:
            raise RuntimeError("store down")
        return super().get(account_id, path)


def store_with(flag: dict[str, Any] | None) -> InMemoryStore:
    store = InMemoryStore()
    if flag is not None:
        store.set(make_session().account_id, FLAG, flag)
    return store


def message(
    text: str,
    *,
    ai: ToolsAI,
    store: InMemoryStore,
    calendar: AgendaCalendar | None = None,
    reply_to: Question | None = None,
    config: Config | None = None,
) -> Reply:
    return assistant.handle_message(
        make_session(),
        text,
        reply_to,
        ai=cast(AI, ai),
        calendar=cast(GoogleWork, calendar or week_calendar()),
        store=store,
        config=config or make_config(),
        now=NOW,
    )


def outcome(run: Callable[[], Reply]) -> tuple[Any, ...]:
    """What mama sees: the text and the card, or the type of the error that left `handle_message`."""
    try:
        reply = run()
    except Exception as error:  # the outcome of the old path is compared, whatever it is
        return ("raised", type(error).__name__)
    return ("reply", reply.text, reply.card, None if reply.question is None else reply.question.kind)


def record_run_tools(ai: object) -> list[tuple[Any, ...]]:
    """Gives a model fake of another slice's world a recorded `run_tools` that answers `None`."""
    calls: list[tuple[Any, ...]] = []

    def run_tools(*args: Any, **kwargs: Any) -> None:
        calls.append(args)

    vars(ai)["run_tools"] = run_tools
    return calls


def empty_agenda(calendar: object) -> None:
    """Gives a calendar fake of another slice's world a `list_agenda` with no events."""

    def list_agenda(time_min: datetime, time_max: datetime) -> list[Any]:
        return []

    vars(calendar)["list_agenda"] = list_agenda
