"""Contract tests of the slice tools-retry: the tool loop repeats once a model step that came back with
no calls and `finish_reason` `MALFORMED_RESPONSE` / `MALFORMED_FUNCTION_CALL` (Seam 1), and I1.

Written by the slice tester from the sealed contract `.engine/slices/tools-retry.md`, without the code.
The model is the fake `google-genai` client of `tests.tools_loop_world`; a step of the script is a real
`types.GenerateContentResponse` or an exception the fake raises on that call (`tests.tools_retry_world`).
"""

import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import pytest
from google.genai import types

from mamamemory.tools import ToolResult
from tests.tools_loop_world import CARD, EMPTY, PAST, Recorder, answer, call, context, real_ai
from tests.tools_retry_world import (
    FINISH,
    LOOK,
    Step,
    broken,
    client_error,
    look_and_finish,
    malformed,
    server_error,
    slow_first,
    steps,
    stop_text,
    tools_lines,
)

# --- Seam 1: the broken step ---------------------------------------------------------------------


def test_seam1_broken_step_then_a_tool_call_gives_the_tool_reply_after_two_calls_with_the_same_contents(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    rec, tools = look_and_finish()
    ai, client = real_ai(steps(broken("MALFORMED_RESPONSE"), FINISH))
    assert ai.run_tools("tools", "system", "видали задачу купити ліки", tools, context()) is CARD
    sent = client.models.sent
    assert len(sent) == 2
    assert sent[1].contents == sent[0].contents
    assert [name for name, _ in rec.runs] == ["finish"]
    _, lines = tools_lines(capsys, caplog)
    assert [line.get("retried") for line in malformed(lines)] == [True], lines


def test_seam1_broken_twice_is_none_after_two_calls_and_two_lines_true_then_false(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    _, tools = look_and_finish()
    ai, client = real_ai(steps(broken("MALFORMED_RESPONSE"), broken("MALFORMED_RESPONSE"), FINISH))
    assert ai.run_tools("tools", "system", "видали задачу купити ліки", tools, context()) is None
    assert len(client.models.sent) == 2
    _, lines = tools_lines(capsys, caplog)
    assert [line.get("retried") for line in malformed(lines)] == [True, False], lines


def test_seam1_malformed_function_call_is_retried_the_same_way(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    _, tools = look_and_finish()
    ai, client = real_ai(steps(broken("MALFORMED_FUNCTION_CALL"), FINISH))
    assert ai.run_tools("tools", "system", "видали задачу купити ліки", tools, context()) is CARD
    sent = client.models.sent
    assert len(sent) == 2
    assert sent[1].contents == sent[0].contents
    _, lines = tools_lines(capsys, caplog)
    once = malformed(lines)
    assert [line.get("retried") for line in once] == [True], lines
    assert str(once[0].get("finish")).endswith("MALFORMED_FUNCTION_CALL"), once

    ai, client = real_ai(steps(broken("MALFORMED_FUNCTION_CALL"), broken("MALFORMED_FUNCTION_CALL"), FINISH))
    assert ai.run_tools("tools", "system", "видали задачу купити ліки", tools, context()) is None
    assert len(client.models.sent) == 2
    _, lines = tools_lines(capsys, caplog)
    assert [line.get("retried") for line in malformed(lines)] == [True, False], lines


def test_seam1_broken_step_after_a_retried_server_error_is_none_without_a_third_call(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    _, tools = look_and_finish()
    ai, client = real_ai(steps(server_error(), broken("MALFORMED_RESPONSE"), FINISH))
    assert ai.run_tools("tools", "system", "видали задачу купити ліки", tools, context()) is None
    assert len(client.models.sent) == 2
    _, lines = tools_lines(capsys, caplog)
    assert [line.get("retried") for line in malformed(lines)] == [False], lines


def test_seam1_broken_step_is_not_retried_once_the_deadline_has_passed() -> None:
    # the deadline is far: the broken step is retried and the retry answers
    _, tools = look_and_finish()
    ai, client = real_ai(steps(broken("MALFORMED_RESPONSE"), FINISH))
    assert ai.run_tools("tools", "system", "видали задачу купити ліки", tools, context()) is CARD
    assert len(client.models.sent) == 2

    # the deadline passes while the first (broken) call runs: no retry
    ai, client = real_ai(slow_first(broken("MALFORMED_RESPONSE"), FINISH))
    deadline = datetime.now(UTC) + timedelta(seconds=0.3)
    assert (
        ai.run_tools("tools", "system", "видали задачу купити ліки", tools, context(deadline=deadline))
        is None
    )
    assert len(client.models.sent) == 1


def test_seam1_stop_text_is_none_after_one_call_without_a_tools_line_or_tool_failed(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    _, tools = look_and_finish()
    ai, client = real_ai(steps(stop_text(), FINISH))
    assert ai.run_tools("tools", "system", "розкажи анекдот", tools, context()) is None
    assert len(client.models.sent) == 1
    journal, lines = tools_lines(capsys, caplog)
    assert lines == []
    assert "ToolFailed" not in journal, journal


def test_seam1_a_step_without_parts_and_without_finish_reason_is_none_without_an_exception(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    _, tools = look_and_finish()
    for label, step in (
        ("content None", broken(None)),
        ("parts None", broken(None, types.Content(role="model", parts=None))),
    ):
        ai, _ = real_ai(steps(step, FINISH))
        assert ai.run_tools("tools", "system", "видали задачу купити ліки", tools, context()) is None, label
        journal, _ = tools_lines(capsys, caplog)
        assert "ToolFailed" not in journal, (label, journal)
        caplog.clear()


def test_seam1_safety_or_max_tokens_without_parts_is_none_after_one_call_without_a_tools_line(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    _, tools = look_and_finish()
    for finish in ("SAFETY", "MAX_TOKENS"):
        ai, client = real_ai(steps(broken(finish), FINISH))
        assert ai.run_tools("tools", "system", "видали задачу купити ліки", tools, context()) is None, finish
        assert len(client.models.sent) == 1, finish
        _, lines = tools_lines(capsys, caplog)
        assert lines == [], (finish, lines)
        caplog.clear()


def test_seam1_broken_with_content_none_parts_none_or_empty_parts_is_retried_with_the_same_contents() -> None:
    _, tools = look_and_finish()
    for label, content in (
        ("content None", None),
        ("parts None", types.Content(role="model", parts=None)),
        ("parts empty", types.Content(role="model", parts=[])),
    ):
        ai, client = real_ai(steps(broken("MALFORMED_RESPONSE", content), FINISH))
        assert ai.run_tools("tools", "system", "видали задачу купити ліки", tools, context()) is CARD, label
        sent = client.models.sent
        assert len(sent) == 2, label
        assert sent[1].contents == sent[0].contents, label


def test_seam1_max_steps_one_broken_then_a_call_gives_the_reply_after_two_calls() -> None:
    _, tools = look_and_finish()
    ai, client = real_ai(steps(broken("MALFORMED_RESPONSE"), FINISH))
    got = ai.run_tools("tools", "system", "видали задачу купити ліки", tools, context(), max_steps=1)
    assert got is CARD
    assert len(client.models.sent) == 2


def test_seam1_broken_on_step_two_is_retried_with_the_same_contents_and_gives_the_card() -> None:
    for label, content in (("content None", None), ("parts empty", types.Content(role="model", parts=[]))):
        rec, tools = look_and_finish()
        ai, client = real_ai(steps(LOOK, broken("MALFORMED_RESPONSE", content), FINISH))
        assert ai.run_tools("tools", "system", "що у вівторок?", tools, context()) is CARD, label
        assert [name for name, _ in rec.runs] == ["look", "finish"], label
        sent = client.models.sent
        assert len(sent) == 3, label
        assert sent[2].contents == sent[1].contents, label
        assert LOOK.candidates
        assert sent[2].contents.count(LOOK.candidates[0].content) == 1, (label, sent[2].contents)


def test_seam1_broken_then_server_error_on_the_retry_is_none_after_two_calls_with_tool_failed(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    _, tools = look_and_finish()
    ai, client = real_ai(steps(broken("MALFORMED_RESPONSE"), server_error(), FINISH))
    assert ai.run_tools("tools", "system", "видали задачу купити ліки", tools, context()) is None
    assert len(client.models.sent) == 2
    journal, lines = tools_lines(capsys, caplog)
    assert "ToolFailed" in journal and "ServerError" in journal, journal
    assert [line.get("retried") for line in malformed(lines)] == [True], lines


def test_seam_each_broken_step_writes_a_malformed_line_with_finish_and_retried_and_no_names_or_texts(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG")
    rec = Recorder()
    tools = [
        rec.tool("zeta_lookup", ToolResult(None, "ПОДІЯ Шмідт")),
        rec.tool("omega_done", ToolResult(CARD, "ok")),
    ]
    user_text = "видали задачу СЕКРЕТНА покупка"
    ai, client = real_ai(
        steps(
            answer(call("zeta_lookup", {}, "c-1")),
            broken("MALFORMED_RESPONSE"),
            broken("MALFORMED_RESPONSE"),
            answer(call("omega_done", {}, "c-2")),
        )
    )
    assert ai.run_tools("tools", "СИСТЕМНА підказка Кох", user_text, tools, context(text=user_text)) is None
    assert len(client.models.sent) == 3
    _, lines = tools_lines(capsys, caplog)
    found = malformed(lines)
    assert [line.get("retried") for line in found] == [True, False], lines
    for line in found:
        assert line.get("event") == "tools" and line.get("kind") == "Malformed", line
        assert str(line.get("finish")).endswith("MALFORMED_RESPONSE"), line
        assert isinstance(line.get("retried"), bool), line
        written = json.dumps(line, ensure_ascii=False)
        for secret in ("СЕКРЕТНА", "покупка", "СИСТЕМНА", "Кох", "Шмідт", "zeta_lookup", "omega_done"):
            assert secret not in written, (secret, written)


def test_seam_no_retry_on_an_unknown_function_arguments_off_the_schema_or_other_exceptions() -> None:
    rec = Recorder()
    schema = {
        "type": "object",
        "properties": {"period": {"type": "string", "enum": ["week"]}},
        "required": ["period"],
    }
    tools = [rec.tool("pick", ToolResult(CARD, "ok"), schema), rec.tool("finish", ToolResult(CARD, "ok"))]
    for label, first in (
        ("unknown function", answer(call("nope", {}, "c-1"))),
        ("enum value off the schema", answer(call("pick", {"period": "month"}, "c-1"))),
        ("required argument missing", answer(call("pick", {}, "c-1"))),
        ("client error", client_error()),
        ("other exception", ValueError("модель")),
    ):
        ai, client = real_ai(steps(first, FINISH))
        assert ai.run_tools("tools", "system", "видали задачу купити ліки", tools, context()) is None, label
        assert len(client.models.sent) == 1, label
    assert rec.runs == []


# --- I1 ------------------------------------------------------------------------------------------


def test_I1_model_called_at_most_max_steps_plus_one_once_retried_only_after_server_error_or_malformed() -> (
    None
):
    se, m, mf = server_error, broken("MALFORMED_RESPONSE"), broken("MALFORMED_FUNCTION_CALL")
    no_candidates = types.GenerateContentResponse(candidates=None)

    cases: Sequence[tuple[str, Sequence[Step], int, object, int]] = (
        # label, script, max_steps, expected reply (CARD / None), exact model calls
        ("malformed always", (m,), 4, None, 2),
        ("malformed function call always", (mf,), 4, None, 2),
        ("malformed, then the card", (m, FINISH), 4, CARD, 2),
        ("both malformed kinds share the one retry", (m, mf, FINISH), 4, None, 2),
        ("malformed between every step", (m, LOOK, m, LOOK, m, FINISH), 4, None, 3),
        ("malformed, a step, then server error", (m, LOOK, se(), FINISH), 4, None, 3),
        ("server error, a step, then malformed", (se(), LOOK, m, FINISH), 4, None, 3),
        ("server error, then malformed", (se(), m, FINISH), 4, None, 2),
        ("malformed, then server error", (m, se(), FINISH), 4, None, 2),
        ("malformed, then another exception", (m, ValueError("x"), FINISH), 4, None, 2),
        ("STOP text", (stop_text(), FINISH), 4, None, 1),
        ("STOP without parts", (broken("STOP"), FINISH), 4, None, 1),
        ("no finish_reason, no parts", (broken(None), FINISH), 4, None, 1),
        ("SAFETY without parts", (broken("SAFETY"), FINISH), 4, None, 1),
        ("MAX_TOKENS without parts", (broken("MAX_TOKENS"), FINISH), 4, None, 1),
        ("UNEXPECTED_TOOL_CALL without parts", (broken("UNEXPECTED_TOOL_CALL"), FINISH), 4, None, 1),
        ("an unknown pseudo-member without parts", (broken("SOMETHING_NEW"), FINISH), 4, None, 1),
        ("no candidates", (EMPTY, FINISH), 4, None, 1),
        ("candidates None", (no_candidates, FINISH), 4, None, 1),
        ("client error", (client_error(), FINISH), 4, None, 1),
        ("other exception", (ValueError("x"), FINISH), 4, None, 1),
        ("STOP after a step", (LOOK, stop_text(), FINISH), 4, None, 2),
        ("malformed on the last step, the retry answers", (LOOK, LOOK, LOOK, m, FINISH), 4, CARD, 5),
        ("malformed twice on the last step", (LOOK, LOOK, LOOK, m, m, FINISH), 4, None, 5),
        ("steps run out after the retry", (m, LOOK, LOOK, LOOK, LOOK, FINISH), 4, None, 5),
        ("steps run out, malformed never reached", (LOOK, LOOK, LOOK, LOOK, m, FINISH), 4, None, 4),
        ("one step: malformed, then the card", (m, FINISH), 1, CARD, 2),
        ("one step: malformed twice", (m, m, FINISH), 1, None, 2),
        ("one step: malformed, then a step with no reply", (m, LOOK, FINISH), 1, None, 2),
        ("one step: server error, then malformed", (se(), m, FINISH), 1, None, 2),
        ("one step: no reply", (LOOK, FINISH), 1, None, 1),
        ("two steps: malformed on the second, the retry answers", (LOOK, m, FINISH), 2, CARD, 3),
    )
    for label, script, max_steps, expected, exact in cases:
        _, tools = look_and_finish()
        ai, client = real_ai(steps(*script))
        got = ai.run_tools("tools", "system", "що там?", tools, context(), max_steps=max_steps)
        calls = len(client.models.sent)
        assert got is expected, label
        assert calls <= max_steps + 1, (label, calls)
        assert calls == exact, (label, calls)

    # a deadline already passed: no retry, whatever the step
    for script in ((m, FINISH), (mf, FINISH), (se(), FINISH)):
        _, tools = look_and_finish()
        ai, client = real_ai(steps(*script))
        assert ai.run_tools("tools", "system", "що там?", tools, context(deadline=PAST)) is None
        assert len(client.models.sent) <= 1

    # the deadline passes during the broken call: no retry
    _, tools = look_and_finish()
    ai, client = real_ai(slow_first(m, FINISH))
    deadline = datetime.now(UTC) + timedelta(seconds=0.3)
    assert ai.run_tools("tools", "system", "що там?", tools, context(deadline=deadline)) is None
    assert len(client.models.sent) == 1

    # one retry per run_tools call: a second call on the same AI, after the first used its retry, has its own
    _, tools = look_and_finish()
    ai, client = real_ai(steps(m, FINISH, mf, FINISH))
    assert ai.run_tools("tools", "system", "перше", tools, context()) is CARD
    assert ai.run_tools("tools", "system", "друге", tools, context()) is CARD
    assert len(client.models.sent) == 4
