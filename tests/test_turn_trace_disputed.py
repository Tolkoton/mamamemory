"""Disputed contract tests of the slice turn-trace: each fixes one reading of the sealed contract
`.engine/slices/turn-trace.md` that the slice tester asked the planner about. Not sealed until answered.

- Q1: a JSON call that json-retry repeats after a `ServerError` is two calls in `calls` (one per
  `generate_content`), the first with `outcome` `ServerError`, the second `ok`.
- Q2: «рядок довший за 64 КБ» is the printed line, in bytes of UTF-8, over 64 × 1024 = 65 536: a line of
  exactly 65 536 bytes keeps its inputs, one of 65 537 is cut.
- Q3: `path` holds a step only for a stage that ran on this message, in the order it ran: no `pending` without
  a pending question, no `loop` when the loop did not run, no `which` when it did not answer.

Written by the slice tester from the contract, without the code. The app and the client are those of
`tests.turn_trace_world`; `NOW` is Monday 10 November 2036, 10:07 Berlin (09:07Z).
"""

import json
from typing import Any

import pytest

from mamamemory import trace
from mamamemory.replies import Question
from tests.f6_close_world import LiveGoogle, task
from tests.f6_tools_world import NOW
from tests.json_retry_world import parsed_when, server_error, steps
from tests.tools_loop_world import real_ai
from tests.turn_trace_world import TraceApp, WhenCase, one_turn, steps_of, traced_config
from tests.when_answer_all_world import answer as when_answer

SCHEMA: dict[str, Any] = {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]}
LIMIT = 64 * 1024


def test_q1_a_call_repeated_after_a_server_error_is_two_calls_server_error_then_ok(
    capsys: pytest.CaptureFixture[str],
) -> None:
    ai, client = real_ai(steps(server_error(504), {"n": 1}), traced_config())
    capsys.readouterr()
    with trace.turn(account="acc-1", conversation=None, message_id="m-1", text="коли?", revision="", now=NOW):
        assert ai.generate_json("parse_when", "підказка", SCHEMA) == {"n": 1}
        trace.emit("Записала в календар.", "text", 1.0, None)
    line = one_turn(capsys)

    assert len(client.models.sent) == 2
    assert [(c["type"], c["model"], c["outcome"]) for c in line["calls"]] == [
        ("parse_when", "m-parse_when", "ServerError"),
        ("parse_when", "m-parse_when", "ok"),
    ]


def raw_turn_line(capsys: pytest.CaptureFixture[str], memory: str) -> str:
    """The printed turn line of a turn whose every field is ASCII and whose one step carries `memory`."""
    capsys.readouterr()
    with trace.turn(account="acc-1", conversation=None, message_id="m-1", text="q", revision="r", now=NOW):
        trace.step("loop", {"memory": memory}, "none")
        trace.emit("a", "text", 0.5, None)
    printed = capsys.readouterr()
    found = []
    for line in (printed.out + printed.err).splitlines():
        try:
            parsed = json.loads(line)
        except ValueError:
            continue
        if isinstance(parsed, dict) and parsed.get("event") == "turn":
            found.append(line)
    assert len(found) == 1, found
    return found[0]


def test_q2_a_line_of_exactly_64_kib_keeps_its_inputs_and_one_byte_more_is_cut(
    capsys: pytest.CaptureFixture[str],
) -> None:
    # The line grows by one byte with each ASCII letter of the input: its size without the input is measured.
    probe = raw_turn_line(capsys, "a" * 10)
    rest = len(probe.encode("utf-8")) - 10

    at_limit = raw_turn_line(capsys, "a" * (LIMIT - rest))
    assert len(at_limit.encode("utf-8")) == LIMIT
    kept = json.loads(at_limit)
    assert kept["context_cut"] is False
    assert kept["path"][0]["input"] == {"memory": "a" * (LIMIT - rest)}

    over = json.loads(raw_turn_line(capsys, "a" * (LIMIT - rest + 1)))
    assert over["context_cut"] is True
    assert over["path"][0].get("input") is None


def test_q3_the_path_holds_only_the_steps_that_ran_on_the_message_in_their_order(
    capsys: pytest.CaptureFixture[str],
) -> None:
    router = TraceApp(LiveGoogle([task("t-1", "Купити ліки")], []), tools=False)
    router.model.answers["route"] = {"intent": "tasks"}
    capsys.readouterr()
    router.message("які в мене задачі?", "r-1")
    assert steps_of(one_turn(capsys)) == ["route"]
    router.model.answers["route"] = {"intent": "unsure", "options": ["tasks", "schedule"]}
    asked = router.message("задачі на завтра", "r-2")
    assert steps_of(one_turn(capsys)) == ["route"]
    router.model.answers["choose_option"] = {"option": 1}
    router.message("перше", "r-3", reply_to=asked["question"])
    assert steps_of(one_turn(capsys)) == ["clarify"]

    app = TraceApp(LiveGoogle([task("t-1", "aSXSA"), task("t-2", "Купити ліки")], []), tools=True)
    app.model.answers["route"] = {"intent": "other"}
    app.model.plan("tasks_list", {})
    capsys.readouterr()
    app.message("які в мене задачі?", "l-1")
    assert steps_of(one_turn(capsys)) == ["loop"]
    app.message("ну не знаю", "l-2")
    assert steps_of(one_turn(capsys)) == ["loop", "route"]
    app.message("видали його", "l-3")
    assert steps_of(one_turn(capsys)) == ["loop", "which"]
    app.model.plan("tasks_delete", {"title": "aSXSA"})
    asked = app.message("видали задачу aSXSA", "l-4")
    one_turn(capsys)
    app.message("так", "l-5", reply_to=asked["question"])
    assert steps_of(one_turn(capsys)) == ["pending"]
    app.model.plan("tasks_delete", {"title": "Купити ліки"})
    asked = app.message("видали задачу Купити ліки", "l-6")
    one_turn(capsys)
    app.message("ну не знаю", "l-7", reply_to=asked["question"])
    assert steps_of(one_turn(capsys)) == ["pending", "loop", "route"]

    accepted = WhenCase(parsed_when("2036-11-11", "2036-11-11T10:00"))
    question = accepted.ask_when()
    capsys.readouterr()
    accepted.say("завтра о десятій", question, "w-1")
    assert steps_of(one_turn(capsys)) == ["short"]
    refused = WhenCase(when_answer(is_answer=False), {"intent": "other"})
    question = refused.ask_when()
    capsys.readouterr()
    refused.say("ну не знаю", question, "w-2")
    assert steps_of(one_turn(capsys)) == ["short", "route"]
    stale = WhenCase(parsed_when("2036-11-11", "2036-11-11T10:00"))
    stale.ask_when()
    capsys.readouterr()
    stale.say("завтра о десятій", Question("when", "not-the-plan", None), "w-3")
    assert steps_of(one_turn(capsys)) == ["short"]
