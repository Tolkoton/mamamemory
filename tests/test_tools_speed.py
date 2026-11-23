"""Contract tests of the slice tools-speed: one retry of the tool-loop model call on `ServerError`
(Seam 1), the tool-loop model thinks `low` (Seam 2), and I1.

Seam 2 superseded by `.engine/slices/model-hydrogen.md` (the tool loop on `gemini-4-hydrogen`, `low`), then by
`.engine/slices/loop-flash.md`: the tool-loop model is `gemini-3.8-flash` again, still `low`.

Written by the slice tester from the sealed contract `.engine/slices/tools-speed.md`, without the code.
The model is the fake `google-genai` client of `tests.tools_loop_world`; a step of the script is either a
real `types.GenerateContentResponse` or an exception the fake raises on that call.
"""

import time
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pytest
from google.genai import errors, types

from mamamemory.config import ModelChoice, load_config
from mamamemory.planning import schedule
from mamamemory.tools import READ_TOOLS, Tool, ToolResult
from tests.test_config import _environ
from tests.test_one_task_planning import make_config, make_session
from tests.tools_loop_world import (
    CARD,
    NOW,
    PAST,
    Recorder,
    Script,
    answer,
    call,
    context,
    real_ai,
    week_calendar,
    work,
)

Step = types.GenerateContentResponse | Exception


def server_error() -> errors.ServerError:
    return errors.ServerError(
        503, {"error": {"code": 503, "message": "unavailable", "status": "UNAVAILABLE"}}
    )


def client_error() -> errors.ClientError:
    return errors.ClientError(400, {"error": {"code": 400, "message": "bad", "status": "INVALID_ARGUMENT"}})


def steps(*script: Step) -> Script:
    """The n-th call gets the n-th step (raised when it is an exception); the last step repeats."""

    def run(n: int) -> types.GenerateContentResponse:
        step = script[min(n, len(script) - 1)]
        if isinstance(step, Exception):
            raise step
        return step

    return run


def logged(capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture) -> str:
    out, err = capsys.readouterr()
    return out + err + caplog.text


def look_and_finish() -> tuple[Recorder, list[Tool]]:
    """`look` gives no reply (the loop goes on); `finish` gives the card."""
    rec = Recorder()
    return rec, [rec.tool("look", ToolResult(None, "три події")), rec.tool("finish", ToolResult(CARD, "ok"))]


LOOK = answer(call("look", {}, "call-look"))
FINISH = answer(call("finish", {}, "call-finish"))


# --- Seam 1: the retry ---------------------------------------------------------------------------


def test_seam1_server_error_then_calendar_list_gives_the_card_on_the_retry() -> None:
    week = answer(call("calendar_list", {"period": "week"}, "c-1"))
    ai, client = real_ai(steps(server_error(), week))
    reply = ai.run_tools("tools", "system", "що в мене на цей тиждень?", READ_TOOLS, context(week_calendar()))
    expected = schedule.show(
        make_session(), "цей тиждень", calendar=work(week_calendar()), now=NOW, config=make_config()
    )
    assert reply == expected
    assert reply is not None and reply.card is not None
    assert len(client.models.sent) == 2
    assert client.models.sent[1].contents == client.models.sent[0].contents


def test_seam1_server_error_twice_is_none_after_exactly_two_model_calls(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    ai, client = real_ai(
        steps(server_error(), server_error(), answer(call("calendar_list", {"period": "week"}, "c")))
    )
    assert ai.run_tools("tools", "system", "що на тижні?", READ_TOOLS, context()) is None
    assert len(client.models.sent) == 2
    journal = logged(capsys, caplog)
    assert "ToolFailed" in journal and "ServerError" in journal, journal


def test_seam1_client_error_and_other_exceptions_are_not_retried() -> None:
    week = answer(call("calendar_list", {"period": "week"}, "c-1"))
    for error in (client_error(), ValueError("модель"), RuntimeError("мережа")):
        ai, client = real_ai(steps(error, week))
        assert ai.run_tools("tools", "system", "що на тижні?", READ_TOOLS, context()) is None, error
        assert len(client.models.sent) == 1, error


def test_seam1_retry_only_while_the_deadline_has_not_passed() -> None:
    week = answer(call("calendar_list", {"period": "week"}, "c-1"))
    # the deadline is far: the ServerError is retried and the retry answers
    ai, client = real_ai(steps(server_error(), week))
    assert ai.run_tools("tools", "system", "що на тижні?", READ_TOOLS, context()) is not None
    assert len(client.models.sent) == 2

    # the deadline passes while the first call runs: no retry
    def slow_failure(n: int) -> types.GenerateContentResponse:
        if n == 0:
            time.sleep(0.6)
            raise server_error()
        return week

    ai, client = real_ai(slow_failure)
    deadline = datetime.now(UTC) + timedelta(seconds=0.3)
    assert ai.run_tools("tools", "system", "що на тижні?", READ_TOOLS, context(deadline=deadline)) is None
    assert len(client.models.sent) == 1


def test_seam1_a_tool_exception_retries_neither_the_model_nor_the_tool() -> None:
    for error in (RuntimeError("Google упав"), server_error()):
        rec = Recorder()
        tools = [rec.tool("boom", error)]
        ai, client = real_ai(steps(answer(call("boom", {}, "c-1")), FINISH))
        assert ai.run_tools("tools", "system", "що там?", tools, context()) is None, error
        assert len(client.models.sent) == 1, error
        assert [name for name, _ in rec.runs] == ["boom"], error


def test_seam1_server_error_on_step_two_is_retried_with_the_same_contents() -> None:
    rec, tools = look_and_finish()
    ai, client = real_ai(steps(LOOK, server_error(), FINISH))
    assert ai.run_tools("tools", "system", "що у вівторок?", tools, context()) is CARD
    assert [name for name, _ in rec.runs] == ["look", "finish"]
    sent = client.models.sent
    assert len(sent) == 3
    assert sent[2].contents == sent[1].contents
    assert LOOK.candidates
    model_content = LOOK.candidates[0].content
    assert sent[2].contents.count(model_content) == 1, sent[2].contents


def test_seam1_server_error_on_step_one_and_again_on_step_two_is_none() -> None:
    rec, tools = look_and_finish()
    ai, client = real_ai(steps(server_error(), LOOK, server_error(), FINISH))
    assert ai.run_tools("tools", "system", "що у вівторок?", tools, context()) is None
    assert len(client.models.sent) == 3
    assert [name for name, _ in rec.runs] == ["look"]


# --- Seam 2: the model ---------------------------------------------------------------------------


def test_seam2_server_config_runs_the_tool_loop_on_flash_low() -> None:
    # superseded by model-hydrogen, then by loop-flash: the loop runs on gemini-3.8-flash, still `low`
    assert load_config(_environ()).models["tools"] == ModelChoice("gemini-3.8-flash", "low")


def test_seam2_the_loop_request_carries_thinking_level_low() -> None:
    week = answer(call("calendar_list", {"period": "week"}, "c-1"))
    ai, client = real_ai(steps(week), load_config(_environ()))
    ai.run_tools("tools", "system", "що на тижні?", READ_TOOLS, context())
    assert len(client.models.sent) == 1
    sent = client.models.sent[0]
    assert sent.model == "gemini-3.8-flash"  # superseded by model-hydrogen, then by loop-flash
    assert sent.config.thinking_config is not None
    assert sent.config.thinking_config.thinking_level == types.ThinkingLevel.LOW


# --- I1 ------------------------------------------------------------------------------------------


def test_I1_model_called_at_most_max_steps_plus_one_and_retried_only_after_server_error() -> None:
    """Exact counts only where retry-as-a-step and retry-beside-the-steps agree (Q1 is the other)."""
    se = server_error

    cases: Sequence[tuple[str, Sequence[Step], int, object, int | None]] = (
        # label, script, max_steps, expected reply (CARD / None), exact calls (None: only the bound)
        ("server error always", (se(),), 4, None, 2),
        ("server error, then the card", (se(), FINISH), 4, CARD, 2),
        ("server error between every step", (se(), LOOK, se(), LOOK, se(), LOOK, se(), LOOK), 4, None, 3),
        ("server error twice at the end of the steps", (LOOK, LOOK, se(), se(), FINISH), 4, None, 4),
        ("client error", (client_error(), FINISH), 4, None, 1),
        ("other error", (ValueError("x"), FINISH), 4, None, 1),
        ("client error after a step", (LOOK, client_error(), FINISH), 4, None, 2),
        ("steps run out", (LOOK,), 4, None, 4),
        ("one step, server error", (se(), LOOK), 1, None, None),
        ("one step, no reply", (LOOK,), 1, None, 1),
    )
    for label, script, max_steps, expected, exact in cases:
        _, tools = look_and_finish()
        ai, client = real_ai(steps(*script))
        got = ai.run_tools("tools", "system", "що там?", tools, context(), max_steps=max_steps)
        calls = len(client.models.sent)
        assert got is expected, label
        assert calls <= max_steps + 1, (label, calls)
        if exact is not None:
            assert calls == exact, (label, calls)

    # a passed deadline: no answer, never above the bound
    _, tools = look_and_finish()
    ai, client = real_ai(steps(se(), FINISH))
    assert ai.run_tools("tools", "system", "що там?", tools, context(deadline=PAST)) is None
    assert len(client.models.sent) <= 5

    # a tool that raises ServerError is not a model failure: one model call
    rec = Recorder()
    ai, client = real_ai(steps(answer(call("boom", {}, "c-1")), FINISH))
    assert ai.run_tools("tools", "system", "що там?", [rec.tool("boom", se())], context()) is None
    assert len(client.models.sent) == 1

    # one retry per run_tools call: a second call on the same AI has its own
    _, tools = look_and_finish()
    ai, client = real_ai(steps(se(), FINISH, se(), FINISH))
    assert ai.run_tools("tools", "system", "перше", tools, context()) is CARD
    assert ai.run_tools("tools", "system", "друге", tools, context()) is CARD
    assert len(client.models.sent) == 4
