"""Contract tests of cannot-do (f11 S4): Seams 1–4, I1, the tool, the route's `edit`, the eval cases.

Written by the slice tester from the sealed contract `.engine/slices/cannot-do.md` and the public signatures,
without the code (catch-up: the code exists). The world is `tests/cannot_do_contract_world.py`; `NOW` is
Wednesday 2 December 2026, 9:30 Berlin. Every expected text is written by hand from the contract.
"""

import json
from pathlib import Path
from typing import Any

from mamamemory import replies
from mamamemory.replies import Reply
from tests.cannot_do_contract_world import (
    CANNOT_DO,
    DOCTOR,
    NOT_UNDERSTOOD,
    App,
    Body,
    SealedStore,
    action_question,
    doctor_today,
    is_cannot_do,
    shown_card,
)
from tests.plan_edit_exits_world import NEW_COMMAND, NOT_UNDERSTOOD_EDIT, exits
from tests.rename_contract_world import Ev, Google, berlin, context, tool

DESCRIPTION = (
    "Mom asks to change something about an existing task or event that no other tool can change: make it "
    "repeat, add or change a reminder, a colour, guests or attendees, a description, a location. Nothing is "
    "changed; the app tells her what it can do instead. Not for moving or changing its time or day "
    "(calendar_edit / tasks_edit), its title (rename), deleting, completing, or adding a new task."
)
RENAME_ASKED = "Змінити назву «Лікар» на «Лікар, аналізи»?"
REPEAT = "зроби лікаря повторюваним щотижня"
CHANGE_REPEAT = "зміни лікаря, щоб повторювався"
EVALS = Path(__file__).resolve().parent.parent / "evals" / "cannot-do.jsonl"


# ------------------------------------------------------------------ the text and the declaration


def test_text_is_s17_verbatim() -> None:
    assert replies.CANNOT_DO_TEXT == CANNOT_DO


def test_seam4_cannot_do_is_last_with_the_spike_description_and_an_optional_what() -> None:
    from mamamemory import tools

    last = tools.TOOLS[-1]
    assert last.name == "cannot_do"
    assert [t.name for t in tools.TOOLS].count("cannot_do") == 1
    assert last.description == DESCRIPTION
    assert last.parameters_json_schema == {
        "type": "object",
        "properties": {"what": {"type": "string", "description": "What she asked to change"}},
    }
    assert "required" not in last.parameters_json_schema


# ------------------------------------------------------------------ the tool called directly


def test_tool_answers_s17_no_match_and_cannot_do_whatever_what() -> None:
    google = doctor_today()
    for args in ({}, {"what": ""}, {"what": "повторювати щотижня"}, {"what": "колір червоний"}):
        result = tool("cannot_do").run(context(google), dict(args))
        assert result.summary == "cannot do", args
        assert result.reply == Reply(CANNOT_DO), (args, result.reply)
        assert result.reply is not None and result.reply.state == "no-match", args
        assert result.reply.question is None and result.reply.choices is None, args
    assert google.writes == []


def test_tool_reads_nothing_and_writes_nothing_so_cannot_fail() -> None:
    google = Google(events=[Ev("e-doc", DOCTOR, berlin(11), berlin(12))], raises=RuntimeError("Google down"))
    result = tool("cannot_do").run(context(google, store=SealedStore()), {"what": "нагадування"})
    assert result.reply is not None and result.reply.text == CANNOT_DO
    assert result.summary == "cannot do"
    assert google.writes == []


# ------------------------------------------------------------------ Seam 1: AC-57 through the HTTP app


def test_seam1_ac57_the_page_answers_s17_exactly_and_nothing_changes() -> None:
    google = doctor_today()
    app = App(google)
    body = app.say(REPEAT, ("cannot_do", {"what": "повторювати щотижня"}))
    assert body["text"] == CANNOT_DO
    assert body.get("state") == "no-match"
    assert body.get("question") is None
    assert not body.get("choices")
    assert google.writes == []
    assert app.proposal() is None
    assert len(app.loop.contexts) == 1
    assert app.loop.routes() == 0
    assert google.event("e-doc").title == DOCTOR


# ------------------------------------------------------------------ Seam 2: the route's `edit`


def test_seam2_route_edit_without_a_live_plan_gives_s17() -> None:
    google = doctor_today()
    app = App(google)
    body = app.say(CHANGE_REPEAT, None, route="edit")
    assert app.loop.routes() == 1
    assert body["text"] == CANNOT_DO
    assert body.get("state") == "no-match"
    assert body.get("question") is None
    assert google.writes == []
    assert app.proposal() is None


def test_seam2_an_intent_dispatch_does_not_know_still_gives_cannot_text() -> None:
    google = doctor_today()
    app = App(google)
    body = app.say(CHANGE_REPEAT, None, route="something_else")
    assert app.loop.routes() == 1
    assert body["text"] == NOT_UNDERSTOOD
    assert body["text"] != CANNOT_DO


def test_seam2_under_a_live_plan_question_the_phrase_goes_to_the_plan_not_the_route() -> None:
    w = exits()
    w.tools_on()
    shown = w.show()
    assert shown.question is not None and shown.question.kind == "plan"
    reply = w.say("зміни лікаря на 11", shown.question, intent="edit")
    assert w.ai.count("parse_edit") == 1
    assert w.ai.count("route") == 0
    assert reply.text == NOT_UNDERSTOOD_EDIT
    assert reply.text != CANNOT_DO


def test_route_edit_after_the_plan_parser_passes_the_phrase_on_gives_s17() -> None:
    w = exits()
    w.tools_on()
    shown = w.show()
    reply = w.say(CHANGE_REPEAT, shown.question, parse=NEW_COMMAND, intent="edit")
    assert w.ai.count("route") == 1
    assert reply.text == CANNOT_DO
    assert reply.state == "no-match"
    assert reply.question is None
    assert w.nothing_written()


# ------------------------------------------------------------------ Seam 3: under a live rename question


def test_seam3_under_a_live_rename_question_s17_and_a_later_yes_writes_nothing() -> None:
    google = doctor_today()
    app = App(google)
    asked = app.say(
        "перейменуй лікаря на Лікар, аналізи", ("rename", {"title": DOCTOR, "new_title": "Лікар, аналізи"})
    )
    assert asked["text"] == RENAME_ASKED
    question = action_question(asked)

    body = app.say("зроби його повторюваним щотижня", ("cannot_do", {}), reply_to=question)
    assert is_cannot_do(body), body
    assert google.writes == []
    assert app.proposal() is None

    app.press_yes(question)
    assert google.writes == []
    assert google.event("e-doc").title == DOCTOR


# ------------------------------------------------------------------ I1


def _day_card(app: App) -> list[Body]:
    day = app.say("що в мене сьогодні?", ("calendar_list", {"period": "today"}))
    return shown_card(day)


def _rename_question(app: App, shown: list[Body] | None = None) -> Body:
    if shown:
        step = ("rename", {"at_time": "11:00", "append": "аналізи"})
    else:
        step = ("rename", {"title": DOCTOR, "new_title": "Лікар, аналізи"})
    asked = app.say("допиши до лікаря аналізи", step, shown=shown)
    assert asked["text"] == RENAME_ASKED, asked
    return action_question(asked)


def _delete_question(app: App, shown: list[Body] | None = None) -> Body:
    asked = app.say("видали лікаря", ("calendar_delete", {"title": DOCTOR}), shown=shown)
    return action_question(asked)


def test_I1_a_turn_answered_s17_writes_nothing_creates_no_proposal_and_a_later_yes_writes_nothing() -> None:
    tool_step = ("cannot_do", {"what": "повтор"})
    cases: list[tuple[str, bool, str]] = [
        # (the path to S17, a day card shown, the question before it)
        ("tool", False, "none"),
        ("tool", True, "none"),
        ("tool", True, "rename"),
        ("tool", False, "delete"),
        ("route", False, "none"),
        ("route", True, "none"),
        ("route", True, "rename"),
        ("route", False, "delete"),
        ("route", False, "rename"),
        ("tool", True, "delete"),
    ]
    for path, card, before in cases:
        label = (path, card, before)
        google = doctor_today()
        app = App(google)
        shown = _day_card(app) if card else None
        question: Body | None = None
        if before == "rename":
            question = _rename_question(app, shown)
        elif before == "delete":
            question = _delete_question(app, shown)
        assert google.writes == [], label

        step: Any = tool_step if path == "tool" else None
        route = "edit" if path == "route" else None
        body = app.say(REPEAT, step, route=route, reply_to=question, shown=shown)
        assert is_cannot_do(body), (label, body)
        assert google.writes == [], label
        assert app.proposal() is None, label

        # a repeat of the same S17 turn changes nothing either
        again = app.say(REPEAT, step, route=route, shown=shown)
        assert is_cannot_do(again), (label, again)
        assert google.writes == [], label
        assert app.proposal() is None, label

        if question is not None:
            app.press_yes(question, shown)
            assert google.writes == [], label
            typed = app.say("так", None, reply_to=question, shown=shown)
            assert google.writes == [], (label, typed)
        assert [e.title for e in google.events] == [DOCTOR], label
        assert google.gone == set(), label


# ------------------------------------------------------------------ the eval cases


def _eval_cases() -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for line in EVALS.read_text(encoding="utf-8").splitlines():
        if line.strip():
            case = json.loads(line)
            found[case["id"]] = case
    return found


EXPECTED_TOOLS = {
    "cannot-do-repeat": "cannot_do",
    "cannot-do-repeat-no-card": "cannot_do",
    "cannot-do-repeat-daily": "cannot_do",
    "cannot-do-reminder": "cannot_do",
    "cannot-do-colour": "cannot_do",
    "cannot-do-guests": "cannot_do",
    "cannot-do-description": "cannot_do",
    "cannot-do-place": "cannot_do",
    "cannot-do-guest-add": "cannot_do",
    "cannot-do-task-repeat": "cannot_do",
    "cannot-do-move": "calendar_edit",
    "cannot-do-time": "calendar_edit",
    "cannot-do-task-move": "tasks_edit",
    "cannot-do-rename": "rename",
    "cannot-do-rename-change": "rename",
    "cannot-do-append": "rename",
    "cannot-do-add-task": "tasks_add",
    "cannot-do-task-done": "tasks_complete",
    "cannot-do-delete": "calendar_delete",
    "cannot-do-help": "help",
}


def test_eval_file_holds_every_named_case_with_its_tool_kind_loop_and_source() -> None:
    cases = _eval_cases()
    for case_id, expected in EXPECTED_TOOLS.items():
        assert case_id in cases, case_id
        case = cases[case_id]
        assert case["kind"] == "loop", case_id
        assert case["source"] == "spike:cannot-do", case_id
        assert case["expect"].get("tool") == expected, case
    unclear = cases["cannot-do-unclear"]
    assert unclear["kind"] == "loop"
    assert unclear["source"] == "spike:cannot-do"
    assert unclear["expect"].get("no_tool") is True, unclear
    assert unclear["expect"].get("tool") is None, unclear
