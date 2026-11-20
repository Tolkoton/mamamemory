"""Contract tests of the slice turn-trace at the level of its module and of `AI`: `mamamemory.trace` (the
line `emit` prints, the copy of a step's input, no open turn, a trace that throws, the 64 KB cut — Seam 4),
the calls and tools `AI` writes (Seam 3) and `assistant.loop_system`.

Written by the slice tester from the sealed contract `.engine/slices/turn-trace.md`, without the code.
`NOW` is Monday 10 November 2036, 10:07 Berlin (09:07Z); Europe/Berlin is UTC+1 in November. The `AI` is
the real one over a stand-in `google-genai` client (`tests.tools_loop_world`), every task its own model
`m-<task>`. Every expected value is written by hand.
"""

import contextlib
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any, cast
from zoneinfo import ZoneInfo

import pytest
from google.genai import errors

from mamamemory import assistant, recent, trace
from mamamemory.integrations.ai import AI
from mamamemory.replies import Question, Reply
from mamamemory.tools import ToolResult
from tests.f6_tools_world import NOW
from tests.json_retry_world import client_error, reply_of
from tests.tools_loop_world import (
    Recorder,
    Script,
    answer,
    call,
    context,
    raising,
    real_ai,
    scripted,
    text_part,
)
from tests.turn_trace_world import (
    TRACE_FAILED,
    TURN_FIELDS,
    Unconvertible,
    failures,
    instant,
    is_number,
    one_turn,
    traced_config,
    turns,
)

BERLIN = ZoneInfo("Europe/Berlin")
ZONE = "Europe/Berlin"
PHRASE = "що в мене завтра?"
SCHEMA: dict[str, Any] = {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]}
TITLE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"title": {"type": "string"}},
    "required": ["title"],
}
GS_URI = "gs://mamamemory-files/acc-1/m-1"
CARD = Reply("Картка інструмента")
MEMORY = "# MEMORY.md\n\n## Фокус\n\n## Що де лежить\n- пані Шмідт — лікарка"
EXCHANGES: list[dict[str, Any]] = [
    {"said": "Покажи задачі", "answered": "Задачі в списку:\n• aSXSA", "at": "2036-11-10T09:00:00+00:00"},
    {"said": "видали її", "answered": "Видалити задачу «aSXSA»?", "at": "2036-11-10T09:05:00+00:00"},
]


@contextlib.contextmanager
def opened(conversation: str | None = "c-1") -> Iterator[None]:
    """A turn of mama's account, message `m-1`, the phrase `PHRASE`, revision `mamamemory-00065-abc`, NOW."""
    with trace.turn(
        account="1000000000000000001",
        conversation=conversation,
        message_id="m-1",
        text=PHRASE,
        revision="mamamemory-00065-abc",
        now=NOW,
    ):
        yield


def ai_over(script: Script) -> AI:
    ai, _ = real_ai(script, traced_config())
    return ai


def call_rows(line: dict[str, Any]) -> list[tuple[str, str, str]]:
    return [(c["type"], c["model"], c["outcome"]) for c in line["calls"]]


# ------------------------------------------------------------------ the line of `emit` (Seam 4)


def test_emit_prints_one_turn_line_with_every_field_of_the_open_turn(
    capsys: pytest.CaptureFixture[str],
) -> None:
    capsys.readouterr()
    with opened():
        trace.step("loop", {"memory": None, "exchanges": [], "zone": ZONE, "now": NOW}, "none")
        trace.step("route", {"reply_to": None, "titles": None, "asked": None}, "tasks")
        trace.intent("tasks")
        trace.call("tools", "m-tools", 0.5, "ok")
        trace.call("route", "m-route", 1.5, "ok")
        trace.tool("tasks_list", {"period": "тиждень"})
        trace.emit("Задачі в списку:\n• aSXSA", "card", 2.5, None)
    line = one_turn(capsys)

    assert TURN_FIELDS <= set(line), sorted(TURN_FIELDS - set(line))
    assert line["event"] == "turn"
    assert instant(line["at"]) == NOW
    assert line["revision"] == "mamamemory-00065-abc"
    assert line["account"] == "1000000000000000001"
    assert line["conversation"] == "c-1"
    assert line["message_id"] == "m-1"
    assert line["text"] == PHRASE
    assert [(e["step"], e["result"]) for e in line["path"]] == [("loop", "none"), ("route", "tasks")]
    loop_input = line["path"][0]["input"]
    assert {k: v for k, v in loop_input.items() if k != "now"} == {
        "memory": None,
        "exchanges": [],
        "zone": ZONE,
    }
    assert instant(loop_input["now"]) == NOW
    assert line["path"][1]["input"] == {"reply_to": None, "titles": None, "asked": None}
    assert line["context_cut"] is False
    assert line["intent"] == "tasks"
    assert line["tools"] == [{"name": "tasks_list", "args": {"period": "тиждень"}}]
    assert line["reply"] == {"text": "Задачі в списку:\n• aSXSA", "kind": "card"}
    assert line["calls"] == [
        {"type": "tools", "model": "m-tools", "seconds": 0.5, "outcome": "ok"},
        {"type": "route", "model": "m-route", "seconds": 1.5, "outcome": "ok"},
    ]
    assert line["seconds"] == 2.5
    assert line["error"] is None


def test_the_turn_prints_nothing_on_its_exit_the_one_line_is_printed_by_emit(
    capsys: pytest.CaptureFixture[str],
) -> None:
    capsys.readouterr()
    with opened():
        trace.step("route", {"reply_to": None, "titles": None, "asked": None}, "other")
        trace.intent("other")
    silent = capsys.readouterr()
    assert (silent.out, silent.err) == ("", "")

    with opened(conversation=None):
        trace.emit("Не вдалося, спробуйте ще раз.", "text", 0.75, "RuntimeError")
        inside = turns(capsys.readouterr())
    after = capsys.readouterr()
    assert len(inside) == 1, inside
    assert inside[0]["conversation"] is None
    assert inside[0]["error"] == "RuntimeError"
    assert inside[0]["reply"] == {"text": "Не вдалося, спробуйте ще раз.", "kind": "text"}
    assert turns(after) == []


# ------------------------------------------------------------------ the input of a step


def test_a_step_input_is_a_deep_copy_taken_at_the_moment_of_the_call(
    capsys: pytest.CaptureFixture[str],
) -> None:
    capsys.readouterr()
    exchanges = [dict(item) for item in EXCHANGES]
    given: dict[str, Any] = {"memory": "перша", "exchanges": exchanges, "zone": ZONE}
    with opened():
        trace.step("loop", given, "none")
        given["memory"] = "друга"
        given["extra"] = 1
        exchanges[0]["said"] = "змінено"
        exchanges.append({"said": "нове", "answered": "нове", "at": "2036-11-10T09:06:00+00:00"})
        trace.emit("Не зрозуміла.", "text", 0.5, None)
    line = one_turn(capsys)
    assert line["path"][0]["input"] == {"memory": "перша", "exchanges": EXCHANGES, "zone": ZONE}


def test_a_question_and_a_datetime_in_a_step_input_become_json_at_any_depth(
    capsys: pytest.CaptureFixture[str],
) -> None:
    capsys.readouterr()
    with opened():
        trace.step("pending", None, "passed")
        trace.step(
            "short",
            {
                "draft": {
                    "tasks": [
                        {
                            "start": datetime(2036, 11, 11, 10, 0, tzinfo=BERLIN),
                            "asked": [Question("when", "p-2", None)],
                        }
                    ]
                },
                "zone": ZONE,
                "now": datetime(2036, 11, 10, 10, 7, tzinfo=BERLIN),
            },
            "when",
        )
        trace.step(
            "route", {"reply_to": Question("plan", "p-1", "fp-9"), "titles": ["Лікар"], "asked": None}, "yes"
        )
        trace.emit("Записала в календар.", "text", 0.5, None)
    line = one_turn(capsys)

    pending, short, route = line["path"]
    assert (pending["step"], pending.get("input"), pending["result"]) == ("pending", None, "passed")
    task = short["input"]["draft"]["tasks"][0]
    assert instant(task["start"]) == datetime(2036, 11, 11, 9, 0, tzinfo=UTC)
    assert task["asked"] == [{"kind": "when", "id": "p-2"}]
    assert instant(short["input"]["now"]) == datetime(2036, 11, 10, 9, 7, tzinfo=UTC)
    assert short["input"]["zone"] == ZONE
    assert route["input"] == {"reply_to": {"kind": "plan", "id": "p-1"}, "titles": ["Лікар"], "asked": None}


# ------------------------------------------------------------------ no open turn (Seam 4)


def test_without_an_open_turn_every_function_does_nothing_and_only_an_open_turn_records(
    capsys: pytest.CaptureFixture[str],
) -> None:
    capsys.readouterr()
    trace.step("route", {"reply_to": Question("plan", "p-1", None)}, "other")
    trace.call("route", "m-route", 0.5, "ok")
    trace.tool("tasks_list", {})
    trace.intent("other")
    trace.emit("Не зрозуміла.", "text", 0.5, None)
    nothing = capsys.readouterr()
    assert (nothing.out, nothing.err) == ("", "")

    # A call of `AI` outside a request (a script, a test): the answer as always, no trace line.
    outside = ai_over(scripted(reply_of({"n": 1})))
    assert outside.generate_json("route", "підказка", SCHEMA) == {"n": 1}
    printed = capsys.readouterr()
    assert turns(printed) == [] and failures(printed) == []

    inside = ai_over(scripted(reply_of({"n": 2})))
    with opened():
        assert inside.generate_json("route", "підказка", SCHEMA) == {"n": 2}
        trace.emit("Не зрозуміла.", "text", 0.5, None)
    line = one_turn(capsys)
    assert line["path"] == []
    assert line["tools"] == []
    assert line["intent"] is None
    assert call_rows(line) == [("route", "m-route", "ok")]


# ------------------------------------------------------------------ a trace that throws (Seam 4)


def test_a_step_that_throws_inside_the_trace_is_caught_and_the_turn_goes_on_without_it(
    capsys: pytest.CaptureFixture[str],
) -> None:
    capsys.readouterr()
    with opened():
        trace.step("loop", {"memory": Unconvertible(), "exchanges": [], "zone": ZONE}, "none")
        trace.step("route", {"reply_to": None, "titles": None, "asked": None}, "other")
        trace.intent("other")
        trace.emit("Не зрозуміла.", "text", 0.5, None)
    printed = capsys.readouterr()

    lines = turns(printed)
    assert len(lines) == 1, lines
    assert [(e["step"], e["result"]) for e in lines[0]["path"]] == [("route", "other")]
    assert lines[0]["reply"] == {"text": "Не зрозуміла.", "kind": "text"}
    assert failures(printed) == [TRACE_FAILED]


def test_an_emit_that_throws_is_caught_with_one_trace_failed_line_and_no_turn_line(
    capsys: pytest.CaptureFixture[str],
) -> None:
    capsys.readouterr()
    with opened():
        trace.step("route", {"reply_to": None, "titles": None, "asked": None}, "other")
        trace.emit("Не зрозуміла.", "text", cast(float, Unconvertible()), None)
    printed = capsys.readouterr()
    assert turns(printed) == []
    assert failures(printed) == [TRACE_FAILED]


# ------------------------------------------------------------------ the 64 KB cut (Seam 4)


def test_a_line_over_64_kb_has_no_input_in_any_step_and_context_cut_true(
    capsys: pytest.CaptureFixture[str],
) -> None:
    capsys.readouterr()
    big = "x" * 200_000
    with opened():
        trace.step("loop", {"memory": big, "exchanges": EXCHANGES, "zone": ZONE, "now": NOW}, "none")
        trace.step("route", {"reply_to": None, "titles": None, "asked": None}, "tasks")
        trace.intent("tasks")
        trace.call("route", "m-route", 0.5, "ok")
        trace.emit("Задачі в списку:\n• aSXSA", "card", 1.5, None)
    line = one_turn(capsys)

    assert line["context_cut"] is True
    assert [(e["step"], e["result"]) for e in line["path"]] == [("loop", "none"), ("route", "tasks")]
    assert all(entry.get("input") is None for entry in line["path"]), line["path"]
    assert line["text"] == PHRASE
    assert line["reply"] == {"text": "Задачі в списку:\n• aSXSA", "kind": "card"}
    assert line["intent"] == "tasks"
    assert call_rows(line) == [("route", "m-route", "ok")]


# ------------------------------------------------------------------ the calls and tools of `AI` (Seam 3)


def test_every_generate_content_of_ai_is_a_call_with_its_type_its_model_and_ok(
    capsys: pytest.CaptureFixture[str],
) -> None:
    ai, client = real_ai(
        scripted(reply_of({"n": 1}), reply_of({"n": 2}), answer(call("show", {}, "c-1"))),
        traced_config(),
    )
    rec = Recorder()
    capsys.readouterr()
    with opened():
        assert ai.generate_json("route", "підказка", SCHEMA) == {"n": 1}
        assert ai.generate_json_with_file("read_file", "підказка", SCHEMA, GS_URI, "image/png") == {"n": 2}
        assert ai.run_tools(
            "tools", "система", PHRASE, [rec.tool("show", ToolResult(CARD, "card"))], context(ai=ai)
        )
        trace.emit(CARD.text, "text", 1.0, None)
    line = one_turn(capsys)

    assert len(client.models.sent) == 3
    assert call_rows(line) == [
        ("route", "m-route", "ok"),
        ("read_file", "m-read_file", "ok"),
        ("tools", "m-tools", "ok"),
    ]
    assert all(is_number(c["seconds"]) for c in line["calls"]), line["calls"]


def test_a_client_exception_is_a_call_with_its_class_name_and_the_same_exception_goes_on(
    capsys: pytest.CaptureFixture[str],
) -> None:
    refused = client_error(400)
    broken = RuntimeError("model down")
    wrong = ValueError("bad answer")
    capsys.readouterr()
    with opened():
        with pytest.raises(errors.ClientError) as first:
            ai_over(raising(refused)).generate_json("route", "підказка", SCHEMA)
        with pytest.raises(RuntimeError) as second:
            ai_over(raising(broken)).generate_json("parse_when", "підказка", SCHEMA)
        with pytest.raises(ValueError) as third:
            ai_over(raising(wrong)).generate_json_with_file(
                "read_file", "підказка", SCHEMA, GS_URI, "image/png"
            )
        with contextlib.suppress(Exception):
            ai_over(raising(client_error(400))).run_tools(
                "tools", "система", PHRASE, [Recorder().tool("show", ToolResult(CARD, "card"))], context()
            )
        trace.emit("Не вдалося, спробуйте ще раз.", "text", 1.0, "ClientError")
    line = one_turn(capsys)

    assert (first.value, second.value, third.value) == (refused, broken, wrong)
    assert call_rows(line) == [
        ("route", "m-route", "ClientError"),
        ("parse_when", "m-parse_when", "RuntimeError"),
        ("read_file", "m-read_file", "ValueError"),
        ("tools", "m-tools", "ClientError"),
    ]
    assert all(is_number(c["seconds"]) for c in line["calls"]), line["calls"]


def test_run_tools_writes_each_tool_with_its_args_before_the_tool_runs(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rec = Recorder()
    failing = rec.tool("tasks_delete", RuntimeError("Google down"), TITLE_SCHEMA)
    showing = rec.tool("calendar_list", ToolResult(CARD, "card"), TITLE_SCHEMA)
    capsys.readouterr()
    with opened():
        with contextlib.suppress(Exception):
            ai_over(
                scripted(answer(call("tasks_delete", {"title": "Купити ліки"}, "c-1")), answer(text_part("")))
            ).run_tools("tools", "система", "видали задачу Купити ліки", [failing], context())
        ai_over(scripted(answer(call("calendar_list", {"title": "Лікар"}, "c-2")))).run_tools(
            "tools", "система", "коли лікар?", [showing], context()
        )
        trace.emit(CARD.text, "text", 1.0, None)
    line = one_turn(capsys)

    assert rec.runs == [("tasks_delete", {"title": "Купити ліки"}), ("calendar_list", {"title": "Лікар"})]
    assert line["tools"] == [
        {"name": "tasks_delete", "args": {"title": "Купити ліки"}},
        {"name": "calendar_list", "args": {"title": "Лікар"}},
    ]


# ------------------------------------------------------------------ `assistant.loop_system`


def test_loop_system_adds_memory_and_exchanges_to_the_system_as_before_and_none_has_no_memory_section() -> (
    None
):
    plain = assistant.loop_system(ZONE, NOW, None, [])
    assert "Пам'ять асистента:" not in plain
    assert assistant.loop_system(ZONE, NOW, MEMORY, []) == plain + "\n\nПам'ять асистента:\n" + MEMORY
    exchanges = recent.prompt_lines(EXCHANGES, ZONE)
    assert assistant.loop_system(ZONE, NOW, None, EXCHANGES) == plain + "\n\n" + exchanges
    assert (
        assistant.loop_system(ZONE, NOW, MEMORY, EXCHANGES)
        == plain + "\n\nПам'ять асистента:\n" + MEMORY + "\n\n" + exchanges
    )
    # «зараз» stands in the zone it is given: 10:07 in Berlin is 11:07 in Kyiv.
    assert assistant.loop_system("Europe/Kyiv", NOW, None, []) != plain
