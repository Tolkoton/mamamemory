"""Contract tests of the slice turn-trace through `POST /api/message`: one turn line per answer and its path
(Seam 1), the router's input under a refused «коли» answer (Seam 2), the model calls of a message (Seam 3),
the loop's system rebuilt from the `loop` step (Seam 5), I1, I2 and what the trace must leave as it was.

Written by the slice tester from the sealed contract `.engine/slices/turn-trace.md`, without the code.
The app is the whole app with the real `AI` over a stand-in model client and the real `GoogleWork` over a
stand-in Google (`tests.turn_trace_world`); the «коли» question is the owner's case of json-retry. The lines
are read from what the app printed. Every expected text and value is written by hand; `NOW` is Monday
10 November 2036, 10:07 Berlin (09:07Z).
"""

import copy
import os
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from mamamemory import assistant, memory, recent
from mamamemory.replies import Question, Reply
from tests.f6_close_world import LiveGoogle, task, text_of
from tests.f6_tools_world import NOW
from tests.json_retry_world import parsed_when
from tests.test_one_task_http import SUB
from tests.turn_trace_world import (
    CANNOT_TEXT,
    FAILED_TEXT,
    TURN_FIELDS,
    WHICH_TEXT,
    TraceApp,
    WhenCase,
    broken_emit,
    broken_step,
    instant,
    is_number,
    no_trace,
    one_turn,
    step_named,
    steps_of,
    turns,
)
from tests.when_answer_all_world import answer as when_answer

ZONE = "Europe/Berlin"
REVISION = "mamamemory-00065-abc"
NOT_ACTUAL = "Це питання вже не актуальне."
SCHMIDT = "пані Шмідт"
SAID = "Покажи задачі"
ANSWERED = "Задачі в списку:\n• Купити ліки"
SAID_AT = datetime(2036, 11, 10, 9, 0, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[1]


def calls_of(line: dict[str, Any]) -> list[tuple[str, str, str]]:
    return [(c["type"], c["model"], c["outcome"]) for c in line["calls"]]


def ok(seen: list[tuple[str, str]]) -> list[tuple[str, str, str]]:
    """The calls the stand-in client saw, each answered."""
    return [(task_type, model, "ok") for task_type, model in seen]


def router_app(*tasks: dict[str, Any]) -> TraceApp:
    """Mama's account without the tools mode: every phrase goes to the router."""
    return TraceApp(LiveGoogle(list(tasks), []), tools=False)


def loop_app(*tasks: dict[str, Any]) -> TraceApp:
    """Mama's account with the tools mode: a phrase without a question goes to the tool loop first."""
    return TraceApp(LiveGoogle(list(tasks), []), tools=True)


def remember_one(app: TraceApp) -> None:
    """One exchange of the conversation `c-1`: «Покажи задачі» answered by the list."""
    recent.remember(app.session(), app.store, "c-1", SAID, Reply(ANSWERED), SAID_AT)
    app.store.writes.clear()


# ------------------------------------------------------------------ Seam 1: one line per answer


def test_seam1_a_router_answer_is_one_turn_line_with_the_fields_of_its_request(
    capsys: pytest.CaptureFixture[str],
) -> None:
    app = router_app(task("t-1", "Купити ліки"))
    app.model.answers["route"] = {"intent": "tasks"}
    capsys.readouterr()
    body = app.message("які в мене задачі?", "m-1", conversation="c-1")
    line = one_turn(capsys)

    assert TURN_FIELDS <= set(line), sorted(TURN_FIELDS - set(line))
    assert line["event"] == "turn"
    assert (line["account"], line["conversation"], line["message_id"]) == (SUB, "c-1", "m-1")
    assert line["text"] == "які в мене задачі?"
    assert isinstance(line["revision"], str)
    assert instant(line["at"]) == NOW
    assert body["text"] == ANSWERED
    assert line["reply"] == {"text": ANSWERED, "kind": "card"}
    assert line["error"] is None
    assert line["intent"] == "tasks"
    assert steps_of(line)[-1] == "route"
    route = step_named(line, "route")
    assert route["result"] == "tasks"
    assert set(route["input"]) == {"reply_to", "titles", "asked"}
    assert route["input"]["reply_to"] is None
    assert line["tools"] == []
    assert calls_of(line) == [("route", "m-route", "ok")]
    assert all(is_number(c["seconds"]) for c in line["calls"]) and is_number(line["seconds"]), line
    assert line["context_cut"] is False


REVISION_SCRIPT = """
from tests.turn_trace_world import TraceApp
app = TraceApp(tools=False)
app.model.answers["route"] = {"intent": "other"}
app.message("ну не знаю", "m-1")
"""


def revision_of_a_process(revision: str | None) -> str:
    """The revision of the turn line of one message, answered by the app in a process of its own whose
    environment has `K_REVISION` = `revision` (`None` — no such variable): whenever the app reads it."""
    env = {name: value for name, value in os.environ.items() if name != "K_REVISION"}
    if revision is not None:
        env["K_REVISION"] = revision
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT), str(ROOT / "src")])
    done = subprocess.run(
        [sys.executable, "-c", REVISION_SCRIPT],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    lines = turns(SimpleNamespace(out=done.stdout, err=done.stderr))
    assert len(lines) == 1, (done.stdout, done.stderr)
    found: str = lines[0]["revision"]
    return found


def test_seam1_the_revision_is_k_revision_of_the_process_and_empty_without_it() -> None:
    assert revision_of_a_process(REVISION) == REVISION
    assert revision_of_a_process(None) == ""


def test_seam1_the_loop_that_answered_is_the_last_step_with_its_input_and_its_tool_as_is(
    capsys: pytest.CaptureFixture[str],
) -> None:
    app = loop_app(task("t-1", "aSXSA"), task("t-2", "Купити ліки"))
    app.model.plan("tasks_delete", {"title": "Купити ліки"})
    capsys.readouterr()
    body = app.message("видали задачу Купити ліки", "m-1")
    line = one_turn(capsys)

    assert body["text"] == "Видалити задачу «Купити ліки»?"
    assert steps_of(line)[-1] == "loop"
    assert "route" not in steps_of(line)
    loop = step_named(line, "loop")
    assert loop["result"] == "tasks_delete"
    assert set(loop["input"]) == {"memory", "exchanges", "zone", "now"}
    assert loop["input"]["zone"] == ZONE
    assert instant(loop["input"]["now"]) == NOW
    assert loop["input"]["exchanges"] == []
    assert isinstance(loop["input"]["memory"], str)
    assert line["tools"] == [{"name": "tasks_delete", "args": {"title": "Купити ліки"}}]
    assert line["reply"] == {"text": "Видалити задачу «Купити ліки»?", "kind": "action"}
    assert calls_of(line) == ok(app.model.seen_calls())


def test_seam1_a_silent_loop_is_the_loop_step_none_and_then_the_router_decides(
    capsys: pytest.CaptureFixture[str],
) -> None:
    app = loop_app(task("t-1", "aSXSA"))
    app.model.answers["route"] = {"intent": "other"}
    capsys.readouterr()
    body = app.message("ну не знаю", "m-1")
    line = one_turn(capsys)

    assert body["text"] == CANNOT_TEXT
    steps = steps_of(line)
    assert steps[-1] == "route"
    assert steps.index("loop") < steps.index("route")
    assert step_named(line, "loop")["result"] == "none"
    assert step_named(line, "route")["result"] == "other"
    assert line["intent"] == "other"
    assert line["reply"] == {"text": CANNOT_TEXT, "kind": "text"}
    assert calls_of(line) == [("tools", "m-tools", "ok"), ("route", "m-route", "ok")]


def test_seam1_which_after_a_silent_loop_is_the_step_that_decided(capsys: pytest.CaptureFixture[str]) -> None:
    app = loop_app(task("t-1", "aSXSA"), task("t-2", "Купити ліки"))
    capsys.readouterr()
    body = app.message("видали його", "m-1")
    line = one_turn(capsys)

    assert body["text"] == WHICH_TEXT
    steps = steps_of(line)
    assert steps[-1] == "which"
    assert "route" not in steps
    assert step_named(line, "loop")["result"] == "none"
    assert line["reply"] == {"text": WHICH_TEXT, "kind": "text"}
    assert calls_of(line) == [("tools", "m-tools", "ok")]


def test_seam1_under_an_action_question_yes_is_the_pending_step_answered_and_another_phrase_passed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    app = loop_app(task("t-1", "aSXSA"), task("t-2", "Купити ліки"))
    app.model.plan("tasks_delete", {"title": "aSXSA"})
    asked = app.message("видали задачу aSXSA", "m-1")
    capsys.readouterr()
    done = app.message("так", "m-2", reply_to=asked["question"])
    line = one_turn(capsys)
    assert done["text"] == "Видалила «aSXSA»."
    assert steps_of(line)[-1] == "pending"
    assert step_named(line, "pending")["result"] == "answered"
    assert line["reply"] == {"text": "Видалила «aSXSA».", "kind": "text"}

    app.model.plan("tasks_delete", {"title": "Купити ліки"})
    asked = app.message("видали задачу Купити ліки", "m-3")
    app.model.answers["route"] = {"intent": "other"}
    capsys.readouterr()
    app.message("ну не знаю", "m-4", reply_to=asked["question"])
    line = one_turn(capsys)
    assert steps_of(line)[0] == "pending"
    assert step_named(line, "pending")["result"] == "passed"


def test_seam1_an_exception_in_handle_message_is_failed_text_with_its_class_in_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    app = router_app()
    app.model.fail["route"] = RuntimeError("model down")
    capsys.readouterr()
    body = app.message("ну не знаю", "m-1")
    line = one_turn(capsys)

    assert body["text"] == FAILED_TEXT
    assert line["reply"] == {"text": FAILED_TEXT, "kind": "text"}
    assert line["error"] == "RuntimeError"
    assert calls_of(line) == [("route", "m-route", "RuntimeError")]
    assert line["conversation"] is None


def test_seam1_no_turn_line_without_a_session_and_one_after_signing_in(
    capsys: pytest.CaptureFixture[str],
) -> None:
    app = router_app()
    app.model.answers["route"] = {"intent": "other"}
    cookie = app.client.cookies.get("mm_session")
    assert cookie is not None
    app.client.cookies.clear()
    capsys.readouterr()
    refused = app.post("ну не знаю", "m-1")
    assert refused.status_code == 401, refused.text
    assert turns(capsys.readouterr()) == []

    app.client.cookies.set("mm_session", cookie)
    app.message("ну не знаю", "m-2")
    assert one_turn(capsys)["message_id"] == "m-2"


def test_seam1_an_accepted_when_answer_is_one_short_step_with_the_draft_as_read_before_the_write(
    capsys: pytest.CaptureFixture[str],
) -> None:
    case = WhenCase(parsed_when("2036-11-11", "2036-11-11T10:00"))
    question = case.ask_when()
    before = case.draft()
    capsys.readouterr()
    body = case.say("завтра о десятій", question, "m-1")
    line = one_turn(capsys)

    assert body["plan"] is not None, body
    assert case.draft() != before
    steps = steps_of(line)
    assert steps[-1] == "short"
    assert steps.count("short") == 1, steps
    short = step_named(line, "short")
    assert short["result"] == "when"
    assert set(short["input"]) == {"draft", "zone", "now"}
    assert short["input"]["draft"] == before
    assert short["input"]["zone"] == ZONE
    assert instant(short["input"]["now"]) == NOW
    assert line["reply"] == {"text": body["text"], "kind": "plan"}
    assert calls_of(line) == [("parse_when", "m-parse_when", "ok")]


def test_seam1_a_when_answer_to_another_plan_is_one_short_step_without_input(
    capsys: pytest.CaptureFixture[str],
) -> None:
    case = WhenCase(parsed_when("2036-11-11", "2036-11-11T10:00"))
    case.ask_when()
    capsys.readouterr()
    body = case.say("завтра о десятій", Question("when", "not-the-plan", None), "m-1")
    line = one_turn(capsys)

    assert body["text"] == NOT_ACTUAL
    assert steps_of(line).count("short") == 1, line["path"]
    short = step_named(line, "short")
    assert short.get("input") is None
    assert short["result"] == "when"


def test_the_trace_makes_no_new_calendar_call_on_a_when_answer() -> None:
    accepted = WhenCase(parsed_when("2036-11-11", "2036-11-11T10:00"))
    accepted.say("завтра о десятій", accepted.ask_when(), "m-1")
    refused = WhenCase(when_answer(is_answer=False), {"intent": "other"})
    refused.say("ну не знаю", refused.ask_when(), "m-1")
    # As before the slice: two readings of the zone on an accepted answer, one on a refused one.
    assert accepted.calendar.timezone_calls <= 2
    assert refused.calendar.timezone_calls <= 1


# ------------------------------------------------------------------ Seam 2: the router's input


def test_seam2_a_refused_when_answer_reaches_the_router_with_reply_to_null(
    capsys: pytest.CaptureFixture[str],
) -> None:
    case = WhenCase(when_answer(is_answer=False), {"intent": "other"})
    question = case.ask_when()
    capsys.readouterr()
    body = case.say("ну не знаю", question, "m-1")
    line = one_turn(capsys)

    assert body["text"] == CANNOT_TEXT
    steps = steps_of(line)
    assert steps[-1] == "route"
    assert steps.count("short") == 1 and steps.index("short") < steps.index("route"), steps
    short = step_named(line, "short")
    assert short["result"] == "when"
    assert short["input"] is not None and set(short["input"]) == {"draft", "zone", "now"}
    route = step_named(line, "route")
    assert route["input"]["reply_to"] is None
    assert route["result"] == "other"
    assert line["intent"] == "other"
    assert calls_of(line) == [("parse_when", "m-parse_when", "ok"), ("route", "m-route", "ok")]


# ------------------------------------------------------------------ Seam 3: the model calls of a message


def test_seam3_every_model_call_of_a_message_is_in_calls_in_its_order(
    capsys: pytest.CaptureFixture[str],
) -> None:
    app = loop_app(task("t-1", "Купити ліки"))
    app.model.plan("tasks_list", {})
    capsys.readouterr()
    app.message("які в мене задачі?", "m-1")
    line = one_turn(capsys)
    assert calls_of(line) == ok(app.model.seen_calls())
    assert [(t, m) for t, m, _ in calls_of(line)][0] == ("tools", "m-tools")

    app.model.seen.clear()
    app.model.answers["route"] = {"intent": "unsure", "options": ["tasks", "schedule"]}
    asked = app.message("задачі на завтра", "m-2")
    assert asked["question"]["kind"] == "clarify", asked
    line = one_turn(capsys)
    assert calls_of(line) == ok(app.model.seen_calls())
    assert line["reply"] == {"text": asked["text"], "kind": "clarify"}

    app.model.seen.clear()
    app.model.answers["choose_option"] = {"option": 1}
    chosen = app.message("перше", "m-3", reply_to=asked["question"])
    line = one_turn(capsys)
    assert chosen["text"] == ANSWERED
    assert calls_of(line) == ok(app.model.seen_calls())
    assert ("choose_option", "m-choose_option", "ok") in calls_of(line)
    assert all(is_number(c["seconds"]) for c in line["calls"]), line["calls"]


# ------------------------------------------------------------------ Seam 5: the loop's system from its step


def test_seam5_the_loop_system_is_loop_system_of_the_loop_step_input(
    capsys: pytest.CaptureFixture[str],
) -> None:
    app = loop_app(task("t-1", "Купити ліки"))
    app.put_case("c-1", SCHMIDT, "лікарка")
    remember_one(app)
    app.model.plan("tasks_list", {})
    capsys.readouterr()
    app.message("які в мене задачі?", "m-1", conversation="c-1")
    given = step_named(one_turn(capsys), "loop")["input"]
    system = text_of(app.model.tool_configs[0].system_instruction)

    kept = app.store.get(SUB, memory.MEMORY_PATH)
    assert kept is not None and given["memory"] == kept["markdown"]
    assert SCHMIDT in given["memory"]
    assert [(e["said"], e["answered"]) for e in given["exchanges"]] == [(SAID, ANSWERED)]
    assert system == assistant.loop_system(
        given["zone"], instant(given["now"]), given["memory"], given["exchanges"]
    )

    # The memory that cannot be read: the step's `memory` is null and the system has no memory.
    app.store.fail_reads = {memory.MEMORY_PATH}
    app.model.plan("tasks_list", {})
    app.message("які в мене задачі?", "m-2", conversation="c-1")
    given = step_named(one_turn(capsys), "loop")["input"]
    system = text_of(app.model.tool_configs[1].system_instruction)
    assert given["memory"] is None
    assert "Пам'ять асистента:" not in system
    assert system == assistant.loop_system(given["zone"], instant(given["now"]), None, given["exchanges"])


# ------------------------------------------------------------------ I1


def test_I1_every_answered_message_gives_exactly_one_turn_line(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def exactly_one(send: Callable[[], dict[str, Any]], message_id: str) -> dict[str, Any]:
        capsys.readouterr()
        body = send()
        printed = turns(capsys.readouterr())
        assert [line["message_id"] for line in printed] == [message_id], (message_id, printed)
        return body

    # The router: every intent tried, a repeat of the same message, an exception and an answer after it,
    # the clarify question and the word that answers it.
    app = router_app(task("t-1", "Купити ліки"))
    for n, intent in enumerate(("other", "tasks", "schedule")):
        app.model.answers["route"] = {"intent": intent}
        exactly_one(partial(app.message, "що там?", f"r-{n}"), f"r-{n}")
    exactly_one(lambda: app.message("що там?", "r-0"), "r-0")
    app.model.fail["route"] = RuntimeError("model down")
    assert exactly_one(lambda: app.message("що там?", "r-9"), "r-9")["text"] == FAILED_TEXT
    del app.model.fail["route"]
    exactly_one(lambda: app.message("що там?", "r-10"), "r-10")
    app.model.answers["route"] = {"intent": "unsure", "options": ["tasks", "schedule"]}
    asked = exactly_one(lambda: app.message("задачі на завтра", "r-11"), "r-11")
    app.model.answers["choose_option"] = {"option": 1}
    exactly_one(lambda: app.message("перше", "r-12", reply_to=asked["question"]), "r-12")

    # The loop: with a tool and without, «котру саме?», the action question answered and passed over.
    app = loop_app(task("t-1", "aSXSA"), task("t-2", "Купити ліки"))
    app.model.answers["route"] = {"intent": "other"}
    app.model.plan("tasks_list", {})
    exactly_one(lambda: app.message("які в мене задачі?", "l-1"), "l-1")
    exactly_one(lambda: app.message("ну не знаю", "l-2"), "l-2")
    exactly_one(lambda: app.message("видали його", "l-3"), "l-3")
    app.model.plan("tasks_delete", {"title": "aSXSA"})
    asked = exactly_one(lambda: app.message("видали задачу aSXSA", "l-4"), "l-4")
    exactly_one(lambda: app.message("так", "l-5", reply_to=asked["question"]), "l-5")
    app.model.plan("tasks_delete", {"title": "Купити ліки"})
    asked = exactly_one(lambda: app.message("видали задачу Купити ліки", "l-6"), "l-6")
    exactly_one(lambda: app.message("ну не знаю", "l-7", reply_to=asked["question"]), "l-7")

    # A line over 64 KB: a memory of 100 000 characters in the loop's input.
    app = loop_app(task("t-1", "Купити ліки"))
    app.put_case("c-1", SCHMIDT, "x" * 100_000)
    app.model.plan("tasks_list", {})
    exactly_one(lambda: app.message("які в мене задачі?", "b-1"), "b-1")

    # The short answer «коли»: accepted and refused.
    accepted = WhenCase(parsed_when("2036-11-11", "2036-11-11T10:00"))
    question = accepted.ask_when()
    exactly_one(lambda: accepted.say("завтра о десятій", question, "w-1"), "w-1")
    refused = WhenCase(when_answer(is_answer=False), {"intent": "other"})
    question = refused.ask_when()
    exactly_one(lambda: refused.say("ну не знаю", question, "w-2"), "w-2")

    # An exception inside the trace's step.
    app = router_app()
    app.model.answers["route"] = {"intent": "other"}
    broken_step(monkeypatch, "route")
    exactly_one(lambda: app.message("ну не знаю", "t-1"), "t-1")


# ------------------------------------------------------------------ I2 and what stays as it was


def scenes() -> dict[str, Callable[[], list[dict[str, Any]]]]:
    """Every scene from a fresh world: the bodies of its answers, in order."""

    def router() -> list[dict[str, Any]]:
        app = router_app(task("t-1", "Купити ліки"))
        bodies = []
        for n, intent in enumerate(("other", "tasks")):
            app.model.answers["route"] = {"intent": intent}
            bodies.append(app.message("що там?", f"r-{n}"))
        app.model.fail["route"] = RuntimeError("model down")
        bodies.append(app.message("що там?", "r-9"))
        return bodies

    def loop() -> list[dict[str, Any]]:
        app = loop_app(task("t-1", "aSXSA"), task("t-2", "Купити ліки"))
        remember_one(app)
        app.model.answers["route"] = {"intent": "other"}
        app.model.plan("tasks_list", {})
        bodies = [app.message("які в мене задачі?", "l-1", conversation="c-1")]
        bodies.append(app.message("ну не знаю", "l-2", conversation="c-1"))
        bodies.append(app.message("видали його", "l-3", conversation="c-1"))
        app.model.plan("tasks_delete", {"title": "aSXSA"})
        bodies.append(app.message("видали задачу aSXSA", "l-4", conversation="c-1"))
        bodies.append(app.message("так", "l-5", reply_to=bodies[-1]["question"], conversation="c-1"))
        return bodies

    def big() -> list[dict[str, Any]]:
        # A memory of 100 000 characters, and a list of 400 tasks whose reply is itself over 64 KB.
        titles = [f"Задача {n:03d} " + "довга назва " * 20 for n in range(400)]
        app = loop_app(*[task(f"t-{n}", title) for n, title in enumerate(titles)])
        app.put_case("c-1", SCHMIDT, "x" * 100_000)
        app.model.plan("tasks_list", {})
        return [app.message("які в мене задачі?", "b-1")]

    def when() -> list[dict[str, Any]]:
        accepted = WhenCase(parsed_when("2036-11-11", "2036-11-11T10:00"))
        refused = WhenCase(when_answer(is_answer=False), {"intent": "other"})
        return [
            accepted.say("завтра о десятій", accepted.ask_when(), "w-1"),
            refused.say("ну не знаю", refused.ask_when(), "w-2"),
        ]

    return {"router": router, "loop": loop, "big": big, "when": when}


IDS = frozenset({"id", "plan_id", "fingerprint"})


def without_ids(value: Any) -> Any:
    """The body with every id the server makes anew (questions, plans) put as `<id>`."""
    if isinstance(value, dict):
        return {k: "<id>" if k in IDS and v is not None else without_ids(v) for k, v in value.items()}
    if isinstance(value, list):
        return [without_ids(v) for v in value]
    return value


def test_I2_the_reply_with_the_trace_is_the_reply_without_it(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, scene in scenes().items():
        with monkeypatch.context() as off:
            no_trace(off)
            without = without_ids(scene())
        assert without_ids(scene()) == without, name
        for broken in ("step", "emit"):
            with monkeypatch.context() as patched:
                if broken == "step":
                    for step in ("loop", "route", "short", "pending", "which"):
                        broken_step(patched, step)
                else:
                    broken_emit(patched)
                assert without_ids(scene()) == without, (name, broken)


def test_the_trace_changes_no_model_call_and_writes_nothing_to_the_store(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def run(traced: bool) -> tuple[Any, ...]:
        app = loop_app(task("t-1", "aSXSA"), task("t-2", "Купити ліки"))
        remember_one(app)
        app.put_case("c-1", SCHMIDT, "лікарка")
        app.model.answers["route"] = {"intent": "tasks"}
        with monkeypatch.context() as patched:
            if not traced:
                no_trace(patched)
            app.model.plan("tasks_list", {})
            app.message("які в мене задачі?", "l-1", conversation="c-1")
            app.message("ну не знаю", "l-2", conversation="c-1")
            app.message("видали його", "l-3", conversation="c-1")
            app.model.fail["route"] = RuntimeError("model down")
            app.message("що там?", "l-4", conversation="c-1")
        systems = [text_of(config.system_instruction) for config in app.model.tool_configs]
        return app.model.seen, copy.deepcopy(app.model.asked), systems, app.store.writes

    assert run(traced=True) == run(traced=False)
