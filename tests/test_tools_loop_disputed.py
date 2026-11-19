"""Disputed tests of the slice tools-loop: each depends on a question to the contract (Q1–Q4).

Written by the slice tester from the sealed contract `.engine/slices/tools-loop.md`, without the code.
Sealed only after the slice planner answers the questions.
"""

import re

from mamamemory.tools import READ_TOOLS, ToolResult
from tests.tools_loop_world import (
    CARD,
    PAST,
    Recorder,
    ToolsAI,
    answer,
    call,
    context,
    message,
    real_ai,
    scripted,
    store_with,
)


def plain(text: str) -> str:
    return " ".join(re.sub("[’ʼ`]", "'", text).split())


def test_q1_system_holds_the_rule_word_for_word() -> None:
    ai = ToolsAI(None)
    message("що в мене завтра?", ai=ai, store=store_with({"on": True}))
    assert len(ai.run_tools_calls) == 1
    # superseded by show-document, then by tools-all: «`assistant.TOOLS_RULE` = «викликай інструмент, коли
    # фраза просить одне з того, що вміють інструменти; коли фраза двозначна чи ні про що з цього — нічого не
    # відповідай»»
    rule = (
        "викликай інструмент, коли фраза просить одне з того, що вміють інструменти; "
        "коли фраза двозначна чи ні про що з цього — нічого не відповідай"
    )
    assert plain(rule) in plain(ai.run_tools_calls[0].system), ai.run_tools_calls[0].system


def test_q2_system_names_the_calendar_time_zone() -> None:
    ai = ToolsAI(None)
    message("що в мене завтра?", ai=ai, store=store_with({"on": True}))
    assert len(ai.run_tools_calls) == 1
    assert "Europe/Berlin" in ai.run_tools_calls[0].system, ai.run_tools_calls[0].system


def test_q3_a_reply_before_an_unknown_call_in_one_answer_is_returned() -> None:
    rec = Recorder()
    tools = [rec.tool("show", ToolResult(CARD, "card"))]
    ai, client = real_ai(scripted(answer(call("show", {}, "a"), call("nope", {}, "b"))))
    assert ai.run_tools("tools", "system", "що в мене?", tools, context()) is CARD
    assert len(client.models.sent) == 1


def test_q4_a_deadline_passed_before_the_first_step_calls_no_model() -> None:
    ai, client = real_ai(scripted(answer(call("calendar_list", {"period": "week"}, "c-1"))))
    assert ai.run_tools("tools", "system", "що на тижні?", READ_TOOLS, context(deadline=PAST)) is None
    assert client.models.sent == []
