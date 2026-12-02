"""Contract tests of slice cannot-do (f11 S4, J-2 S17, AC-57): `.engine/slices/cannot-do.md`, behaviours in
`.engine/slices/cannot-do.behaviors.md`. Written by the builder (risk policy: no risk), test first.
"""

from typing import Any

import pytest

from mamamemory import actions, planning, replies, tools
from mamamemory.planning import plan
from mamamemory.replies import CANNOT_TEXT
from tests.rename_core_world import Ev, RenameApp, RenameGoogle, at
from tests.test_one_task_http import SUB

DESCRIPTION = (
    "Mom asks to change something about an existing task or event that no other tool can change: make it "
    "repeat, add or change a reminder, a colour, guests or attendees, a description, a location. Nothing is "
    "changed; the app tells her what it can do instead. Not for moving or changing its time or day "
    "(calendar_edit / tasks_edit), its title (rename), deleting, completing, or adding a new task."
)
S17 = "Цього я ще не вмію. Можу перенести, змінити назву, позначити виконаною чи видалити."


def test_b1_cannot_do_is_the_last_tool_declared_as_the_contract_says() -> None:
    last = tools.TOOLS[-1]
    assert last.name == "cannot_do"
    assert last.description == DESCRIPTION
    schema = last.parameters_json_schema
    assert schema["properties"]["what"]["type"] == "string"
    assert "required" not in schema
    assert replies.CANNOT_DO_TEXT == S17


# ------------------------------------------------------------------ the HTTP app (Seams 1–3, I1)

DOCTOR = "Лікар"
TOOL_PHRASE = "зроби лікаря повторюваним щотижня"
ROUTE_PHRASE = (
    "зміни лікаря, щоб повторювався"  # no pronoun: `recent.unclear_reference` does not answer first
)
CANNOT_DO = ("cannot_do", {"what": "повтор щотижня"})


def _app() -> RenameApp:
    return RenameApp(RenameGoogle(events=[Ev("e-doc", DOCTOR, at(16), at(17))]))


def _day_card(app: RenameApp) -> list[dict[str, Any]]:
    status, day = app.say("що в мене сьогодні?", ("calendar_list", {"period": "today"}))
    assert status == 200 and day.get("card"), day
    return [{"card_id": "c1", "source": day["card"]["source"]}]


def _no_proposal(app: RenameApp) -> bool:
    return app.store.get(SUB, actions.ACTION_PATH) is None


def test_b2_ac57_the_tool_answers_the_s17_text_and_changes_nothing() -> None:
    app = _app()
    shown = _day_card(app)
    status, got = app.say(TOOL_PHRASE, CANNOT_DO, shown=shown)
    assert status == 200
    assert got["text"] == S17
    assert got.get("state") == "no-match"
    assert got.get("question") is None and not got.get("choices")
    assert app.google.writes == [] and _no_proposal(app)
    assert len(app.ai.contexts) == 2  # one loop call per turn
    assert app.ai.asked.get("route", 0) == 0


def test_b3_without_a_card_the_tool_answers_the_same() -> None:
    app = _app()
    status, got = app.say(TOOL_PHRASE, CANNOT_DO)
    assert status == 200 and got["text"] == S17 and got.get("state") == "no-match"
    assert app.google.writes == [] and _no_proposal(app)


def test_b4_the_routes_edit_without_a_live_plan_answers_the_s17_text() -> None:
    app = _app()
    app.ai.answers["route"] = [{"intent": "edit"}]
    status, got = app.say(ROUTE_PHRASE)
    assert status == 200
    assert got["text"] == S17
    assert got.get("state") == "no-match"
    assert app.ai.asked.get("route") == 1
    assert app.google.writes == [] and _no_proposal(app)


def test_b5_an_intent_the_dispatch_does_not_know_still_answers_cannot_text() -> None:
    app = _app()
    app.ai.answers["route"] = [{"intent": "something_else"}]
    status, got = app.say(ROUTE_PHRASE)
    assert status == 200 and got["text"] == CANNOT_TEXT


def test_b6_under_a_live_plan_the_phrase_goes_to_the_plan_not_to_the_route() -> None:
    app = _app()
    app.store.set(
        SUB,
        planning.DRAFT_PATH,
        {
            "plan_id": "p-1",
            "state": plan.SHOWN,
            "t0": "2026-12-02T08:30:00+00:00",
            "horizon_end": "2026-12-09T08:30:00+00:00",
            "tasks": [
                {
                    "task_id": "t1", "title": "подзвонити нотаріусу", "needs_time": True, "duration_min": 30,
                    "start_local": None, "constraints": {"day": None}, "order": 1, "source": "speech",
                    "written": {"event_id": None, "tasks_id": None, "closed": False},
                }
            ],
        },
    )  # fmt: skip
    app.ai.answers["parse_edit"] = [{"kind": "unclear"}]
    status, got = app.say("зміни лікаря на 11", reply_to={"kind": "plan", "id": "p-1", "fingerprint": None})
    assert status == 200
    assert got["text"] == planning.NOT_UNDERSTOOD_EDIT
    assert app.ai.asked.get("route", 0) == 0
    assert app.ai.contexts == []  # the loop did not run


def _rename_question(app: RenameApp, shown: list[dict[str, Any]]) -> dict[str, Any]:
    status, asked = app.say(
        "допиши до лікаря аналізи", ("rename", {"title": "лікар", "append": "аналізи"}), shown=shown
    )
    assert status == 200 and asked["text"] == f"Змінити назву «{DOCTOR}» на «{DOCTOR}, аналізи»?", asked
    question: dict[str, Any] = asked["question"]
    return question


def _delete_question(app: RenameApp, shown: list[dict[str, Any]]) -> dict[str, Any]:
    status, asked = app.say("видали лікаря", ("calendar_delete", {"title": "лікар"}), shown=shown)
    assert status == 200 and asked.get("question"), asked
    question: dict[str, Any] = asked["question"]
    return question


def test_b7_under_a_live_rename_question_the_s17_text_and_the_old_yes_writes_nothing() -> None:
    app = _app()
    shown = _day_card(app)
    question = _rename_question(app, shown)
    status, got = app.say("зроби його повторюваним щотижня", CANNOT_DO, reply_to=question, shown=shown)
    assert status == 200 and got["text"] == S17
    assert app.google.writes == [] and _no_proposal(app)
    status, late = app.answer(question, "так", shown=shown)
    assert status == 200 and late["text"] == actions.NOT_ACTUAL and late.get("state") != "error"
    assert app.google.writes == []


@pytest.mark.parametrize(
    ("source", "card", "before"),
    [
        ("tool", False, None),
        ("tool", True, None),
        ("tool", True, "rename"),
        ("tool", True, "delete"),
        ("route", False, None),
        ("route", True, None),
        ("route", True, "rename"),
        ("route", True, "delete"),
    ],
)
def test_I1_a_turn_answered_with_the_s17_text_changes_nothing(
    source: str, card: bool, before: str | None
) -> None:
    app = _app()
    shown = _day_card(app) if card else []
    question = None
    if before == "rename":
        question = _rename_question(app, shown)
    elif before == "delete":
        question = _delete_question(app, shown)
    if source == "tool":
        status, got = app.say(TOOL_PHRASE, CANNOT_DO, reply_to=question, shown=shown)
    else:
        app.ai.answers["route"] = [{"intent": "edit"}]
        status, got = app.say(ROUTE_PHRASE, None, reply_to=question, shown=shown)
    assert status == 200 and got["text"] == S17
    assert app.google.writes == [] and _no_proposal(app)
    if question is not None:
        status, late = app.answer(question, "так", shown=shown)
        assert status == 200 and late["text"] == actions.NOT_ACTUAL and late.get("state") != "error"
        assert app.google.writes == []


ADD_TO = (
    "Whatever X is — «нотатки», a word, a note — «додай до <item> X» and «допиши X» add X to the title: "
    "this tool, never cannot_do."
)


def test_b8_rename_says_add_to_x_is_a_title_change_never_cannot_do() -> None:
    """Q5 (self-added after the eval: «додай до Prep Codecentric нотатки» went to cannot_do 0/3)."""
    rename = next(t for t in tools.TOOLS if t.name == "rename")
    assert rename.description.endswith(ADD_TO)
