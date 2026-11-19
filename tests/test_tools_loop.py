"""Contract tests of the slice tools-loop: `AI.run_tools` (Seam 1), the read tools (Seam 3) and I2.

Written by the slice tester from the sealed contract `.engine/slices/tools-loop.md`, without the code.
The model is a fake `google-genai` client answering real `types.GenerateContentResponse` values.
"""

import dataclasses
from typing import cast

import pytest
from google.genai import types

from mamamemory.integrations.google_work import GoogleWork
from mamamemory.planning import schedule
from mamamemory.replies import Reply
from mamamemory.tools import READ_TOOLS, ToolResult, calendar_list, tasks_list
from tests.test_one_task_planning import make_config, make_session
from tests.tools_loop_world import (
    CARD,
    EMPTY,
    NOW,
    PAST,
    Recorder,
    Script,
    answer,
    call,
    context,
    raising,
    real_ai,
    scripted,
    text_part,
    week_calendar,
    work,
)

PHRASES = {"today": "сьогодні", "tomorrow": "завтра", "week": "цей тиждень", "next_week": "наступний тиждень"}


def logged(capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture) -> str:
    out, err = capsys.readouterr()
    return out + err + caplog.text


# --- Seam 1: the loop ----------------------------------------------------------------------------


def test_seam1_calendar_list_week_gives_the_week_card_in_one_model_call() -> None:
    ai, client = real_ai(scripted(answer(call("calendar_list", {"period": "week"}, "c-1"))))
    calendar = week_calendar()
    reply = ai.run_tools("tools", "system", "що в мене на цей тиждень?", READ_TOOLS, context(calendar))
    expected = schedule.show(
        make_session(), "цей тиждень", calendar=work(week_calendar()), now=NOW, config=make_config()
    )
    assert reply == expected
    assert reply is not None and reply.card is not None
    assert len(client.models.sent) == 1


def test_seam1_each_step_declares_the_tools_auto_without_afc_and_without_schema() -> None:
    ai, client = real_ai(scripted(answer(call("calendar_list", {"period": "today"}, "c-1"))))
    ai.run_tools("tools", "system", "які плани?", READ_TOOLS, context())
    assert len(client.models.sent) == 1
    sent = client.models.sent[0]
    assert sent.model == "gemini-3.5-flash-lite"
    config = sent.config
    declared = [
        d for tool in config.tools or [] for d in (getattr(tool, "function_declarations", None) or [])
    ]
    assert [d.name for d in declared] == ["calendar_list", "tasks_list"]
    assert [d.parameters_json_schema for d in declared] == [t.parameters_json_schema for t in READ_TOOLS]
    assert config.tool_config is not None and config.tool_config.function_calling_config is not None
    assert config.tool_config.function_calling_config.mode == types.FunctionCallingConfigMode.AUTO
    assert config.automatic_function_calling is not None
    assert config.automatic_function_calling.disable is True
    assert config.response_json_schema is None


def test_seam1_text_without_a_call_is_none() -> None:
    ai, client = real_ai(scripted(answer(text_part("Ось ваші плани: нічого."))))
    assert ai.run_tools("tools", "system", "додай задачу купити хліб", READ_TOOLS, context()) is None
    assert len(client.models.sent) == 1


def test_seam1_unknown_function_is_none() -> None:
    rec = Recorder()
    tools = [rec.tool("look", ToolResult(CARD, "card"))]
    ai, _ = real_ai(scripted(answer(call("calendar_delete", {}, "c-1"))))
    assert ai.run_tools("tools", "system", "видали лікаря", tools, context()) is None
    assert rec.runs == []


def test_seam1_args_not_by_the_schema_are_none() -> None:
    for args in ({"period": "month"}, {}):
        ai, _ = real_ai(scripted(answer(call("calendar_list", args, "c-1"))))
        assert ai.run_tools("tools", "system", "що в мене за місяць?", READ_TOOLS, context()) is None, args


def test_seam1_second_step_gets_the_function_response_and_the_model_content_unchanged() -> None:
    rec = Recorder()
    tools = [
        rec.tool("look", ToolResult(None, "три події у вівторок")),
        rec.tool("finish", ToolResult(CARD, "ok")),
    ]
    first = answer(call("look", {}, "call-1", signature=b"thought-sig-1"))
    ai, client = real_ai(scripted(first, answer(call("finish", {}, "call-2"))))
    assert ai.run_tools("tools", "system", "що у вівторок?", tools, context()) is CARD
    assert [name for name, _ in rec.runs] == ["look", "finish"]
    assert len(client.models.sent) == 2
    contents = client.models.sent[1].contents
    assert first.candidates
    model_content = first.candidates[0].content
    assert model_content in contents, contents
    responses = contents[contents.index(model_content) + 1]
    assert isinstance(responses, types.Content), responses
    parts = [p.function_response for p in responses.parts or [] if p.function_response is not None]
    assert [(r.id, r.name) for r in parts] == [("call-1", "look")]
    assert "три події у вівторок" in repr(parts[0].response)


def test_seam1_max_steps_exhausted_is_none() -> None:
    rec = Recorder()
    tools = [rec.tool("look", ToolResult(None, "ще"))]
    for steps, kwargs in ((3, {"max_steps": 3}), (4, {})):
        ai, client = real_ai(scripted(answer(call("look", {}, "call-x"))))
        assert ai.run_tools("tools", "system", "що там?", tools, context(), **kwargs) is None
        assert len(client.models.sent) == steps, kwargs


def test_seam1_passed_deadline_is_none() -> None:
    ai, _ = real_ai(scripted(answer(call("calendar_list", {"period": "week"}, "c-1"))))
    assert ai.run_tools("tools", "system", "що на тижні?", READ_TOOLS, context(deadline=PAST)) is None


def test_seam1_tool_exception_is_none_and_logs_only_name_and_type(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    rec = Recorder()
    tools = [rec.tool("boom_tool", RuntimeError("ПАЦІЄНТКА Шмідт діагноз"))]
    ai, _ = real_ai(scripted(answer(call("boom_tool", {}, "c-1"))))
    caplog.set_level("DEBUG")
    assert (
        ai.run_tools("tools", "system", "СЕКРЕТНА фраза мами", tools, context(text="СЕКРЕТНА фраза мами"))
        is None
    )
    journal = logged(capsys, caplog)
    assert "boom_tool" in journal and "RuntimeError" in journal, journal
    assert "Шмідт" not in journal and "СЕКРЕТНА" not in journal, journal


def test_seam1_model_exception_is_none(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    ai, _ = real_ai(raising(ValueError("модель бачила Шмідт")))
    caplog.set_level("DEBUG")
    assert (
        ai.run_tools("tools", "system", "СЕКРЕТНА фраза", READ_TOOLS, context(text="СЕКРЕТНА фраза")) is None
    )
    journal = logged(capsys, caplog)
    assert "Шмідт" not in journal and "СЕКРЕТНА" not in journal, journal


# --- Seam 3: the tools ---------------------------------------------------------------------------


def test_seam3_calendar_list_schema_is_a_required_period_enum() -> None:
    schema = calendar_list.parameters_json_schema
    assert calendar_list.name == "calendar_list"
    assert list(schema.get("properties", {})) == ["period"], schema
    assert sorted(schema["properties"]["period"]["enum"]) == sorted(
        ["today", "tomorrow", "week", "next_week"]
    )
    assert "period" in schema.get("required", [])


def test_seam3_tasks_list_takes_no_parameters() -> None:
    schema = tasks_list.parameters_json_schema
    assert tasks_list.name == "tasks_list"
    assert schema.get("properties", {}) == {} and schema.get("required", []) == []
    reply = tasks_list.run(context(), {})
    assert isinstance(reply, ToolResult)


def test_seam3_read_tools_are_described_with_their_ukrainian_examples() -> None:
    assert READ_TOOLS == [calendar_list, tasks_list]
    assert "які плани" in calendar_list.description and "today" in calendar_list.description
    assert "які в мене задачі" in tasks_list.description
    assert "що в списку справ" in tasks_list.description


def test_seam3_calendar_list_each_period_is_schedule_show_of_its_phrase() -> None:
    for period, phrase in PHRASES.items():
        ctx = context(week_calendar(), text="а що там у мене?")
        result = calendar_list.run(ctx, {"period": period})
        expected = schedule.show(
            make_session(), phrase, calendar=work(week_calendar()), now=NOW, config=make_config()
        )
        assert result == ToolResult(expected, expected.text), period


def test_seam3_tasks_list_is_schedule_tasks() -> None:
    for config in (make_config(), dataclasses.replace(make_config(), use_tasks=True)):
        result = tasks_list.run(context(week_calendar(), config=config), {})
        expected = schedule.tasks(calendar=cast(GoogleWork, week_calendar()), config=config)
        assert result == ToolResult(expected, expected.text), config.use_tasks


# --- I2 ------------------------------------------------------------------------------------------


def test_I2_run_tools_returns_a_tool_reply_or_none_never_an_error_or_model_text() -> None:
    rec = Recorder()
    tools = [rec.tool("show", ToolResult(CARD, "card")), rec.tool("boom", ValueError("x"))]
    say = text_part("Звісно! Ось балачка моделі.")
    cases: list[tuple[str, Script, object]] = [
        ("text", scripted(answer(say)), None),
        ("call", scripted(answer(call("show", {}, "a"))), CARD),
        ("unknown", scripted(answer(call("nope", {}, "a"))), None),
        ("args not an object", scripted(answer(call("show", {"x": [1]}, "a"))), "either"),
        ("empty answer", scripted(EMPTY), None),
        ("no parts", scripted(types.GenerateContentResponse(candidates=[types.Candidate()])), None),
        ("model raises", raising(RuntimeError("down")), None),
        ("model raises timeout", raising(TimeoutError()), None),
        ("tool raises", scripted(answer(call("boom", {}, "a"))), None),
        ("text and a call", scripted(answer(say, call("show", {}, "a"))), "either"),
        ("unknown then lawful", scripted(answer(call("nope", {}, "a")), answer(call("show", {}, "b"))), None),
    ]
    for label, script, expected in cases:
        ai, _ = real_ai(script)
        for deadline in (PAST, None):
            ctx = context(deadline=deadline) if deadline else context()
            got = ai.run_tools("tools", "system", "що в мене?", tools, ctx)
            assert got is None or isinstance(got, Reply), (label, got)
            assert got is None or got is CARD, (label, got)
            if deadline is PAST:
                assert got is None, (label, "deadline passed")
            elif expected != "either":
                assert got is expected, (label, got)
    # A calendar_list period outside the enum and a missing required period, with the real tool.
    for args in ({"period": "month"}, {"period": 7}, {}, None):
        ai, _ = real_ai(scripted(answer(call("calendar_list", args, "c"))))
        assert ai.run_tools("tools", "system", "що в мене?", READ_TOOLS, context()) is None, args
