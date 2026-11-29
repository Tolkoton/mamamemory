"""Contract tests of the slice eval-run: `WatchingAI` and `replay` (Seam 0, Seam 1, Seam 4).

Written by the slice tester from the sealed contract `.engine/slices/eval-run.md`, without the code. Every
case runs on the real `WatchingAI` over a scripted `google-genai` client (`tests.eval_run_world`); where the
contract speaks of a fake `AI`, it is a subclass of `WatchingAI` that records what `replay` hands it and
then calls the real method. The case times are in the past, so a deadline counted from the case's `now`
has passed before the first call.
"""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from google.genai import errors

from mamamemory import assistant, tools
from mamamemory.config import Config
from mamamemory.dataset import Case
from mamamemory.eval_run import WatchingAI, replay, right
from mamamemory.replies import Question
from tests.eval_run_world import (
    CASE_NOW,
    NO_CALL,
    NO_TOOL,
    SERVED,
    THREE_TASKS_ANSWER,
    TOMORROW_AT_NINE_ANSWER,
    YES,
    FakeClient,
    call_answer,
    instant,
    loop_case,
    read_timeout,
    route_case,
    row,
    scripted,
    seed_when,
    served,
    server_error,
    slow,
    text_answer,
    watching,
)

SCHEMA: dict[str, Any] = {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]}
DELETE_SOAP = {"tool": "tasks_delete", "args_contain": {"*": ["мило"]}}


class SeeingAI(WatchingAI):
    """`WatchingAI` that writes down every `run_tools` and `generate_json` it is handed, then runs it."""

    def __init__(self, client: FakeClient, config: Config = SERVED) -> None:
        super().__init__(lambda: client, config)
        self.loops: list[SimpleNamespace] = []
        self.asked: list[tuple[str, str, dict[str, Any]]] = []

    def run_tools(
        self,
        task_type: str,
        system: str,
        user_text: str,
        tools: list[Any],
        context: Any,
        *,
        max_steps: int = 4,
    ) -> Any:
        self.loops.append(
            SimpleNamespace(
                task_type=task_type,
                system=system,
                user_text=user_text,
                tools=list(tools),
                context=context,
                at=datetime.now(UTC),
            )
        )
        return super().run_tools(task_type, system, user_text, tools, context, max_steps=max_steps)

    def generate_json(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        self.asked.append((task_type, prompt, schema))
        return super().generate_json(task_type, prompt, schema)


class SilentAI(WatchingAI):
    """A fake `AI` whose route and loop decide without any model call."""

    def generate_json(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        return {"intent": "yes"}

    def run_tools(
        self,
        task_type: str,
        system: str,
        user_text: str,
        tools: list[Any],
        context: Any,
        *,
        max_steps: int = 4,
    ) -> Any:
        return None


class BrokenAI(WatchingAI):
    """A fake `AI` whose route and loop raise out of the step."""

    def generate_json(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        raise KeyError("intent")

    def run_tools(
        self,
        task_type: str,
        system: str,
        user_text: str,
        tools: list[Any],
        context: Any,
        *,
        max_steps: int = 4,
    ) -> Any:
        raise RuntimeError("the loop broke")


def _nowhere() -> FakeClient:
    return FakeClient(scripted(AssertionError("this fake AI makes no model call")))


# ------------------------------------------------------------------ WatchingAI


def test_watching_ai_records_ok_or_the_exception_class_of_every_model_call_since_forget() -> None:
    ai, _ = watching(scripted(server_error(), text_answer({"n": 1})))
    ai.forget()
    assert ai.generate_json("route", "підказка", SCHEMA) == {"n": 1}
    assert ai.outcomes() == ["ServerError", "ok"]
    ai.forget()
    assert ai.outcomes() == []

    # a step of the tool loop goes through the same call
    loop_ai, _ = watching(scripted(NO_CALL))
    loop_ai.forget()
    context = SimpleNamespace(deadline=datetime.now(UTC) + timedelta(minutes=1))
    assert loop_ai.run_tools("tools", "system", "ну не знаю", [], context) is None
    assert loop_ai.outcomes() == ["ok"]


def test_watching_ai_lets_the_exception_of_a_call_through_as_it_was() -> None:
    error = read_timeout()
    ai, _ = watching(scripted(error))
    ai.forget()
    with pytest.raises(httpx.ReadTimeout) as caught:
        ai.generate_json("route", "підказка", SCHEMA)
    assert caught.value is error
    assert ai.outcomes() == ["ReadTimeout"]


# ---------------------------------------------------------- Seam 0: a model failure is seen, never right


def test_seam0_a_loop_whose_model_fails_is_an_error_not_a_right_no_tool() -> None:
    case = loop_case("loop-nothing", "ну не знаю", NO_TOOL)
    for error, name in ((server_error(), "ServerError"), (read_timeout(), "ReadTimeout")):
        ai, _ = watching(scripted(error))
        seen = replay(case, ai, SERVED)
        assert seen.error == name, (name, seen)
        assert seen.got == NO_TOOL, (name, seen)
        assert right(case, seen) is False, (name, seen)


def test_seam0_a_route_whose_model_fails_is_an_error_with_no_got() -> None:
    case = route_case("route-yes", "так, записуй", YES)
    for error, name in ((server_error(), "ServerError"), (read_timeout(), "ReadTimeout")):
        ai, _ = watching(scripted(error))
        seen = replay(case, ai, SERVED)
        assert seen.error == name, (name, seen)
        assert seen.got is None, (name, seen)
        assert right(case, seen) is False, (name, seen)


def test_seam0_one_server_error_then_an_answer_is_no_error() -> None:
    route = route_case("route-yes", "так, записуй", YES)
    ai, client = watching(scripted(server_error(), text_answer({"intent": "yes"})))
    seen = replay(route, ai, SERVED)
    assert (seen.error, seen.got) == (None, YES)
    assert right(route, seen) is True
    assert len(client.models.sent) == 2

    loop = loop_case("loop-nothing", "ну не знаю", NO_TOOL)
    ai, client = watching(scripted(server_error(), NO_CALL))
    seen = replay(loop, ai, SERVED)
    assert (seen.error, seen.got) == (None, NO_TOOL)
    assert right(loop, seen) is True
    assert len(client.models.sent) == 2


def test_a_when_step_whose_parse_when_fails_is_an_error() -> None:
    case = seed_when("owner-not-an-answer-question")
    ai, _ = watching(scripted(server_error()))
    seen = replay(case, ai, SERVED)
    assert seen.error == "ServerError", seen
    assert right(case, seen) is False


def test_a_route_or_loop_with_no_model_call_is_a_no_model_call_error() -> None:
    for case in (
        route_case("route-yes", "так, записуй", YES),
        loop_case("loop-nothing", "ну не знаю", NO_TOOL),
    ):
        ai = SilentAI(lambda: _nowhere(), SERVED)
        seen = replay(case, ai, SERVED)
        assert seen.error == "NoModelCall", (case.kind, seen)
        assert right(case, seen) is False, (case.kind, seen)


def test_replay_never_raises_an_exception_of_its_step_is_its_error() -> None:
    for case, name in (
        (route_case("route-yes", "так, записуй", YES), "KeyError"),
        (loop_case("loop-nothing", "ну не знаю", NO_TOOL), "RuntimeError"),
    ):
        ai = BrokenAI(lambda: _nowhere(), SERVED)
        seen = replay(case, ai, SERVED)
        assert (seen.got, seen.error) == (None, name), (case.kind, seen)


# ------------------------------------------------------------------ got of each kind


def test_route_got_is_the_intent_alone_or_null() -> None:
    case = route_case("route-yes", "так, записуй", YES)
    for answer, got in (
        ({"intent": "yes", "options": ["yes", "edit"]}, {"intent": "yes"}),
        ({"intent": "edit"}, {"intent": "edit"}),
        ({}, {"intent": None}),
    ):
        ai, _ = watching(scripted(text_answer(answer)))
        seen = replay(case, ai, SERVED)
        assert (seen.got, seen.error) == (got, None), (answer, seen)


def test_loop_got_is_the_first_tool_call_with_its_args_or_no_tool() -> None:
    case = loop_case("loop-delete", "видали його", DELETE_SOAP)
    args = {"title": "Купити мило", "other_titles": ["aSXSA"]}
    for answer, got in (
        (call_answer(("tasks_delete", args)), {"tool": "tasks_delete", "args": args}),
        (
            call_answer(
                ("tasks_delete", {"title": "Купити мило"}), ("calendar_list", {"period": "tomorrow"})
            ),
            {"tool": "tasks_delete", "args": {"title": "Купити мило"}},
        ),
        (NO_CALL, NO_TOOL),
    ):
        ai, client = watching(scripted(answer, AssertionError("a second step after the first tool call")))
        seen = replay(case, ai, SERVED)
        assert (seen.got, seen.error) == (got, None), (got, seen)
        assert len(client.models.sent) == 1, (got, len(client.models.sent))


def test_seconds_run_from_the_start_to_the_end_of_the_step() -> None:
    ai, _ = watching(scripted(slow(0.3, text_answer({"intent": "yes"}))))
    seen = replay(route_case("route-yes", "так, записуй", YES), ai, SERVED)
    assert seen.error is None, seen
    assert 0.3 <= seen.seconds < 30, seen.seconds


def test_said_is_the_text_of_a_when_reply_and_none_otherwise() -> None:
    ai, _ = watching(scripted(AssertionError("no model call on the clock's path")))
    clock = replay(seed_when("owner-twelve-thirty"), ai, SERVED)
    assert isinstance(clock.said, str) and clock.said.strip(), clock

    ai, _ = watching(scripted(AssertionError("no model call for a new request")))
    assert replay(seed_when("owner-not-an-answer-new-task"), ai, SERVED).said is None

    ai, _ = watching(scripted(text_answer({"intent": "yes"})))
    assert replay(route_case("route-yes", "так, записуй", YES), ai, SERVED).said is None

    ai, _ = watching(scripted(call_answer(("tasks_delete", {"title": "Купити мило"}))))
    assert replay(loop_case("loop-delete", "видали його", DELETE_SOAP), ai, SERVED).said is None


def test_replay_forgets_the_calls_made_before_it() -> None:
    ai, _ = watching(scripted(server_error()))
    ai.forget()
    with pytest.raises(errors.ServerError):
        ai.generate_json("route", "підказка", SCHEMA)
    assert ai.outcomes()[-1] == "ServerError"

    seen = replay(seed_when("owner-twelve-thirty"), ai, SERVED)
    assert seen.error is None, seen
    assert ai.outcomes() == []


# ---------------------------------------------------- Seam 1: the real clock's deadlines, the case's now


def test_seam1_the_loop_runs_on_the_case_now_with_a_deadline_from_the_real_clock() -> None:
    case = loop_case("loop-delete", "видали його", DELETE_SOAP)
    ai = SeeingAI(FakeClient(scripted(call_answer(("tasks_delete", {"title": "Купити мило"})))))
    started = datetime.now(UTC)
    seen = replay(case, ai, SERVED)
    ended = datetime.now(UTC)

    assert (seen.got, seen.error) == ({"tool": "tasks_delete", "args": {"title": "Купити мило"}}, None)
    assert len(ai.loops) == 1, ai.loops
    loop = ai.loops[0]
    # request_timeout_s 60 − 2 · call_timeout_s 15 = 30 s from the real clock
    assert started + timedelta(seconds=30) <= loop.context.deadline <= ended + timedelta(seconds=30)
    assert loop.context.deadline > loop.at
    assert loop.context.now == instant(CASE_NOW)
    assert loop.task_type == "tools"
    assert loop.user_text == "видали його"
    value = case.input
    assert loop.system == assistant.loop_system(
        str(value["zone"]), instant(CASE_NOW), value["memory"], value["exchanges"]
    )


def test_the_loop_offers_the_declarations_of_tools_and_each_run_answers_its_name() -> None:
    ai = SeeingAI(FakeClient(scripted(NO_CALL)))
    replay(loop_case("loop-nothing", "ну не знаю", NO_TOOL), ai, SERVED)
    assert len(ai.loops) == 1, ai.loops
    offered = ai.loops[0].tools
    assert {t.name: (t.description, t.parameters_json_schema) for t in offered} == {
        t.name: (t.description, t.parameters_json_schema) for t in tools.TOOLS
    }
    for tool in offered:
        answered = tool.run(ai.loops[0].context, {"title": "Купити мило"})
        assert answered.reply is not None and answered.reply.text == tool.name, (tool.name, answered)


def test_seam1_the_route_chain_deadline_is_the_real_clock_plus_request_less_two_calls() -> None:
    config = served(request_timeout_s=4, call_timeout_s=1)  # the chain has 4 − 2·1 = 2 s
    case = route_case("route-yes", "так, записуй", YES)

    ai, client = watching(scripted(slow(2.5, server_error()), text_answer({"intent": "yes"})), config)
    late = replay(case, ai, config)
    assert (late.got, late.error) == (None, "ServerError"), late
    assert len(client.models.sent) == 1, "a retry after the chain's deadline passed"

    ai, client = watching(scripted(slow(0.1, server_error()), text_answer({"intent": "yes"})), config)
    early = replay(case, ai, config)
    assert (early.got, early.error) == (YES, None), early
    assert len(client.models.sent) == 2, "no retry while the chain's deadline is ahead"


def test_the_route_asks_generate_json_with_the_route_prompt_and_schema_of_its_question() -> None:
    plan = route_case("route-plan", "так, записуй", YES, titles=["подзвонити нотаріусу", "купити ліки"])
    case_question = route_case(
        "route-case",
        "так, до неї",
        YES,
        reply_to={"kind": "case", "id": "c-1"},
        titles=[],
        asked="Це до Шмідт?",
    )
    no_question = Case(
        "route-none",
        "route",
        "що в мене завтра?",
        {"reply_to": None, "titles": [], "asked": None},
        YES,
        "test",
    )
    expected: list[tuple[Case, Question | None]] = [
        (plan, Question("plan", "p-1", None)),
        (case_question, Question("case", "c-1", None)),
        (no_question, None),
    ]
    for case, question in expected:
        ai = SeeingAI(FakeClient(scripted(text_answer({"intent": "yes"}))))
        replay(case, ai, SERVED)
        value = case.input
        assert ai.asked == [
            (
                "route",
                assistant._route_prompt(case.phrase, question, value["titles"], value["asked"]),
                assistant.route_schema(question),
            )
        ], case.id


# ------------------------------------------------------------------ Seam 4: when, to the draft after the step


def test_seam4_twelve_thirty_already_past_is_read_by_the_clock_with_no_model_call() -> None:
    # when-exits step 5: the seed's now is 12:35 Europe/Berlin, so «12:30» today has passed —
    # the asked task is left without a time and without today's day, and the reply asks again.
    case = seed_when("owner-twelve-thirty")
    ai, client = watching(scripted(AssertionError("no model call on the clock's path")))
    seen = replay(case, ai, SERVED)
    assert seen.error is None, seen
    assert seen.got == {
        "times": {
            "t1": row(None, None, None),
            "t2": row("2026-11-20", None, None),
            "t3": row("2026-11-20", None, None),
        }
    }
    assert seen.said == "12:30 сьогодні вже минула. На коли «Пропрацювати зустріч з Люцом»?", seen
    assert client.models.sent == []


def test_seam4_a_new_request_is_not_an_answer_with_no_model_call() -> None:
    case = seed_when("owner-not-an-answer-new-task")
    ai, client = watching(scripted(AssertionError("no model call for a new request")))
    seen = replay(case, ai, SERVED)
    assert (seen.got, seen.error) == ({"not_answer": True}, None), seen
    assert client.models.sent == []
    assert right(case, seen) is True


def test_seam4_a_right_parse_when_gives_the_draft_its_times_and_is_right() -> None:
    three = seed_when("owner-three-tasks-at-once")
    ai, client = watching(scripted(text_answer(THREE_TASKS_ANSWER)))
    seen = replay(three, ai, SERVED)
    assert seen.error is None, seen
    assert seen.got == {
        "times": {
            "t1": row("2026-11-20", "2026-11-20T12:35", "2026-11-20T13:15", True),
            "t2": row("2026-11-20", "2026-11-20T13:00", "2026-11-20T15:00"),
            "t3": row("2026-11-20", "2026-11-20T15:00", "2026-11-20T18:00"),
        }
    }
    assert len(client.models.sent) == 1
    assert right(three, seen) is True

    nine = seed_when("owner-tomorrow-at-nine")
    ai, _ = watching(scripted(text_answer(TOMORROW_AT_NINE_ANSWER)))
    seen = replay(nine, ai, SERVED)
    assert seen.error is None, seen
    assert seen.got == {"times": {"t1": row("2026-11-21", "2026-11-21T09:00", None)}}
    assert right(nine, seen) is True
