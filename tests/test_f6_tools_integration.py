"""Integration tests of the feature f6-tools: one test for every connection between the built slices (the
lines of «Inter-slice contracts» whose two ends exist: S1 tools-loop, S2 google-writes, S3 confirm-core,
S4 confirm-edit, S5 action-ui). S6 show-document is not built, so `S6 → сторінка` has no test yet; the
feature is not closed, so there are no acceptance-criterion tests yet.

Written by the slice tester (mode block) from `.engine/architecture/feature/f6-tools.md` and the public
signatures, without the code. Each test drives the app through its routes, with the real tool loop, the
real tools, `actions` and the real `GoogleWork` over a stand-in Google (`tests/f6_tools_world.py`).
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from mamamemory import tools
from mamamemory.replies import Reply
from mamamemory.tools import Tool, ToolContext
from tests.f6_tools_world import (
    BROKEN_500,
    DOCTOR_TUE,
    EVENTS_PATH,
    FAILED,
    NOW,
    TASKS_PATH,
    F6App,
    StandInGoogle,
    action,
    google_task,
    pending_texts,
)
from tests.test_one_task_http import SUB
from tests.tools_loop_world import ToolsAI


def three_tests() -> StandInGoogle:
    return StandInGoogle(
        [
            google_task("t-1", "тест 1"),
            google_task("t-2", "тест 2"),
            google_task("t-3", "тест 3"),
            google_task("t-4", "Купити ліки"),
        ],
        [DOCTOR_TUE],
    )


def test_s1_to_s3_the_loop_runs_a_registered_proposing_tool_and_shows_its_reply_as_is() -> None:
    # S1 → S3, S6, S7: the registry is a list of `Tool(name, description, parameters_json_schema, run)`.
    registry: list[Tool] = tools.TOOLS
    names = [t.name for t in registry]
    assert len(names) == len(set(names))
    for entry in registry:
        assert isinstance(entry, Tool)
        assert entry.name and isinstance(entry.name, str)
        assert entry.description and isinstance(entry.description, str)
        assert entry.parameters_json_schema.get("type") == "object"
        assert callable(entry.run)
    assert {"tasks_delete", "tasks_complete", "calendar_delete", "calendar_edit", "tasks_edit"} <= set(names)

    google = three_tests()
    app = F6App(google)
    app.model.plan("tasks_delete", {"title": "тест"})
    reply = app.message("видали тестові таски", "m-1")

    # The loop declared the registry to the model, ran the S3 tool, and its reply reached the page as is.
    assert app.model.declared() == names
    question = action(reply)
    assert reply["text"] == "Видалити «тест 1» (1 з 3)?"
    assert question["id"].endswith(":0")
    # A proposing tool only proposes: Google saw searches, no write.
    assert google.writes() == []


def test_s2_to_s3_google_writes_go_out_in_iso_and_a_google_error_is_a_failed_answer() -> None:
    google = StandInGoogle([google_task("t-9", "aSXSA"), google_task("t-8", "Купити ліки")], [DOCTOR_TUE])
    google.fail[("DELETE", "t-9")] = BROKEN_500
    app = F6App(google)

    # A Google error is an exception of GoogleWork: actions answers «не вдалося» with the same question.
    app.model.plan("tasks_delete", {"title": "aSXSA"})
    asked = action(app.message("видали задачу aSXSA", "m-1"))
    failed = app.button(asked, "так")
    assert failed["text"].startswith(FAILED)
    assert action(failed)["id"] == asked["id"]
    done = app.button(asked, "так")
    assert done["text"] == "Видалила «aSXSA»."
    assert done.get("question") is None
    deletes = [w for w in google.writes() if w[0] == "DELETE"]
    assert [w[1] for w in deletes] == [f"{TASKS_PATH}/t-9", f"{TASKS_PATH}/t-9"]

    # A move: the new start goes to Google as an RFC 3339 instant, the old duration kept.
    app.model.plan("calendar_edit", {"title": "лікар", "new_start_local": "2036-11-13T10:00"})
    move = action(app.message("перенеси лікаря на четвер о десятій", "m-2"))
    assert google.writes()[len(deletes) :] == []
    moved = app.button(move, "так")
    assert moved["text"].startswith("Перенесла «Лікар»")
    patches = [w for w in google.writes() if w[0] == "PATCH" and w[1] == f"{EVENTS_PATH}/e-1"]
    assert len(patches) == 1
    body = patches[0][2]
    start = datetime.fromisoformat(body["start"]["dateTime"].replace("Z", "+00:00"))
    end = datetime.fromisoformat(body["end"]["dateTime"].replace("Z", "+00:00"))
    assert start == datetime(2036, 11, 13, 9, 0, tzinfo=UTC)
    assert end - start == timedelta(hours=1)
    assert start.utcoffset() == timedelta(0)

    # A task's new day: `due` as the ISO date at midnight UTC.
    app.model.plan("tasks_edit", {"title": "ліки", "new_day": "2036-11-13"})
    edit = action(app.message("перенеси задачу купити ліки на четвер", "m-3"))
    app.button(edit, "так")
    task_patches = [w for w in google.writes() if w[0] == "PATCH" and w[1] == f"{TASKS_PATH}/t-8"]
    assert len(task_patches) == 1
    assert task_patches[0][2]["due"] == "2036-11-13T00:00:00.000Z"


def test_s3_to_s5_action_questions_carry_k_of_n_and_the_page_names_what_it_is_doing(tmp_path: Path) -> None:
    google = three_tests()
    app = F6App(google)

    app.model.plan("tasks_delete", {"title": "тест"})
    first = app.message("видали тестові таски", "m-1")
    second = app.button(action(first), "так")
    third = app.button(action(second), "ні")
    last = app.button(action(third), "так")
    assert "(1 з 3)" in first["text"]
    assert "(2 з 3)" in second["text"]
    assert "(3 з 3)" in third["text"]
    assert last.get("question") is None

    app.model.plan("tasks_complete", {"title": "тест"})
    complete = app.message("я зробила тестові таски", "m-2")
    action(complete)
    assert "(1 з 3)" in complete["text"]

    app.model.plan("calendar_edit", {"title": "лікар", "new_start_local": "2036-11-13T10:00"})
    move = app.message("перенеси лікаря на четвер о десятій", "m-3")
    action(move)

    shown = pending_texts(
        app.client,
        tmp_path,
        [first["text"], second["text"], third["text"], complete["text"], move["text"]],
    )
    assert shown == ["Видаляю…", "Видаляю…", "Видаляю…", "Позначаю…", "Переношу…"]


def test_s1_context_is_built_by_the_server_and_reaches_the_loop() -> None:
    ai = ToolsAI(Reply("з інструментів"))
    app = F6App(three_tests(), ai=ai)
    reply = app.message("які в мене задачі?", "m-ctx")
    assert reply["text"] == "з інструментів"
    assert len(ai.run_tools_calls) == 1
    run = ai.run_tools_calls[0]
    assert run.tools == tools.TOOLS
    context: Any = run.context
    assert isinstance(context, ToolContext)
    assert context.session.account_id == SUB
    assert context.text == "які в мене задачі?"
    assert context.message_id == "m-ctx"
    assert context.now == NOW
    assert isinstance(context.deadline, datetime) and context.deadline > NOW
    assert context.store is app.store
    assert context.calendar is app.work
    assert id(context.ai) == id(ai)
    assert context.config is app.config
    assert context.pending_action is None


def test_use_tools_is_per_account_and_off_by_default() -> None:
    ai = ToolsAI(Reply("з інструментів"))
    app = F6App(three_tests(), ai=ai, flags=(SUB,), google_b=StandInGoogle([], [DOCTOR_TUE]))

    mine = app.message("що в мене на тиждень?", "m-a")
    assert mine["text"] == "з інструментів"
    assert [c.user_text for c in ai.run_tools_calls] == ["що в мене на тиждень?"]

    # The second account never turned the flag on: the old routing, no loop.
    theirs = app.message("що в мене на тиждень?", "m-b", client=app.client_b)
    assert theirs["text"] != "з інструментів"
    assert len(ai.run_tools_calls) == 1
    assert ai.prompts.get("route")
