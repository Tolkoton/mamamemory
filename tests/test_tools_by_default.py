"""Contract tests of the slice tools-by-default in `config` and `assistant.handle_message`: Seam 1.

Written by the slice tester from the sealed contract `.engine/slices/tools-by-default.md`, without the code.
The route of the fake model answers `schedule`; `run_tools` is recorded and answers `TOOL_CARD`.
«Цикл»: `run_tools` is called once, its card is the answer and the route is not asked.
«Маршрутизатор»: `run_tools` is never called, the route is asked and the answer is the schedule's.
"""

from dataclasses import replace
from functools import partial
from typing import Any, cast

from mamamemory import assistant
from mamamemory.access import Session
from mamamemory.config import Config, load_config
from mamamemory.integrations.ai import AI
from mamamemory.integrations.store import InMemoryStore
from mamamemory.planning import schedule
from mamamemory.replies import Question, Reply
from tests.test_config import _environ
from tests.test_one_task_planning import make_config, make_session
from tests.tools_loop_world import (
    FLAG,
    NOW,
    FailingFlagStore,
    ToolsAI,
    outcome,
    store_with,
    week_calendar,
    work,
)

TOOL_CARD = Reply("Картка з інструмента")
ASKED = "що в мене завтра?"
TOOLS_ON = replace(make_config(), tools_by_default=True)
TOOLS_OFF = replace(make_config(), tools_by_default=False)
REPLY_TOS: list[Question] = [
    Question("priorities", "plan-x", None),
    Question("duration", "plan-x", None),
    Question("plan", "plan-x", "fp-x"),
    Question("clarify", "cl-x", None),
    Question("case", "mat-x", None),
]


def say(
    ai: ToolsAI,
    store: InMemoryStore,
    config: Config,
    *,
    session: Session | None = None,
    reply_to: Question | None = None,
) -> Reply:
    return assistant.handle_message(
        session or make_session(),
        ASKED,
        reply_to,
        ai=cast(AI, ai),
        calendar=work(week_calendar()),
        store=store,
        config=config,
        now=NOW,
    )


def routed() -> tuple[str, Any]:
    """What the router answers to «що в мене завтра?»: the schedule of tomorrow."""
    reply = schedule.show(
        make_session(), ASKED, calendar=work(week_calendar()), now=NOW, config=make_config()
    )
    return reply.text, reply.card


def assert_loop(state: str, run: Any) -> None:
    ai = ToolsAI(TOOL_CARD)
    reply = run(ai)
    assert len(ai.run_tools_calls) == 1, state
    assert ai.run_tools_calls[0].user_text == ASKED, state
    assert reply == TOOL_CARD, state
    assert "route" not in ai.prompts, (state, ai.prompts)


def assert_router(state: str, run: Any) -> None:
    ai = ToolsAI(TOOL_CARD)
    reply = run(ai)
    assert ai.run_tools_calls == [], state
    assert ai.prompts.get("route"), (state, ai.prompts)
    assert (reply.text, reply.card) == routed(), state


def test_load_config_turns_tools_by_default_on() -> None:
    assert load_config(_environ()).tools_by_default is True


def test_a_tools_by_default_without_the_document_is_the_loop() -> None:
    assert_loop("acc-1, empty store", lambda ai: say(ai, store_with(None), TOOLS_ON))
    # A new account (mama's, J-4#AC-10) has no document of its own; another account's «off» is not hers.
    store = store_with({"on": False})
    assert_loop("new account", lambda ai: say(ai, store, TOOLS_ON, session=make_session("acc-new")))


def test_b_tools_by_default_and_on_false_is_the_router_without_the_loop_model() -> None:
    assert_router("on false", lambda ai: say(ai, store_with({"on": False}), TOOLS_ON))


def test_c_tools_by_default_and_on_true_is_the_loop() -> None:
    assert_loop("on true", lambda ai: say(ai, store_with({"on": True}), TOOLS_ON))


def test_d_tools_by_default_and_on_tak_is_as_without_the_document() -> None:
    assert_loop("on так", lambda ai: say(ai, store_with({"on": "так"}), TOOLS_ON))


def test_e_tools_by_default_and_a_failed_read_is_as_without_the_document() -> None:
    assert_loop("read fails", lambda ai: say(ai, FailingFlagStore(), TOOLS_ON))


def test_without_tools_by_default_and_without_the_document_is_the_router_as_before() -> None:
    assert make_config().tools_by_default is False
    assert_router("config built by hand", lambda ai: say(ai, store_with(None), make_config()))
    assert_router("tools_by_default=False", lambda ai: say(ai, store_with(None), TOOLS_OFF))


def test_d_without_tools_by_default_and_on_tak_is_the_router() -> None:
    assert_router("on так, False", lambda ai: say(ai, store_with({"on": "так"}), TOOLS_OFF))


def test_tools_by_default_and_on_null_or_zero_is_the_loop() -> None:
    assert_loop("on null", lambda ai: say(ai, store_with({"on": None}), TOOLS_ON))
    assert_loop("on 0", lambda ai: say(ai, store_with({"on": 0}), TOOLS_ON))


def test_tools_by_default_writes_no_flag_document() -> None:
    store = store_with(None)
    say(ToolsAI(TOOL_CARD), store, TOOLS_ON)
    say(ToolsAI(TOOL_CARD), store, TOOLS_ON, session=make_session("acc-new"))
    assert store.get(make_session().account_id, FLAG) is None
    assert store.get("acc-new", FLAG) is None


def test_tools_by_default_with_a_reply_to_keeps_the_path_without_the_loop() -> None:
    for reply_to in REPLY_TOS:
        on = ToolsAI(TOOL_CARD)
        got = outcome(partial(say, on, store_with(None), TOOLS_ON, reply_to=reply_to))
        off = ToolsAI(TOOL_CARD)
        was = outcome(partial(say, off, store_with(None), TOOLS_OFF, reply_to=reply_to))
        assert on.run_tools_calls == [], reply_to
        assert got == was, reply_to
