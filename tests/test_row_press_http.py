"""Contract tests of the slice row-press through the whole app: `POST /api/task/press` (body, refusals,
failures, the exchange and the turn line it leaves), Seam 1 over HTTP, `redraw` in the replies of the press
and of «так» (Seam 3 through the routes), and what `_reply_json` keeps of the new fields.

Written by the slice tester from the sealed contract `.engine/slices/row-press.md`, without the code.
The app is the real one over the stand-in Google of `tests.row_press_world` (one view a request, its own
`changes`); the model raises if called. Every expected text is written by hand from the contract.
"""

from datetime import date
from typing import Any

import pytest

from mamamemory import recent
from mamamemory.http import app as http_app
from mamamemory.integrations.google_work import TaskItem
from mamamemory.planning import schedule
from mamamemory.replies import Card, CardItem, CardSection, Reply
from tests.agenda_card_world import CardCalendar, show, timed, utc
from tests.row_press_world import (
    NO_OPEN,
    PRESS_FAILED,
    SHOWN,
    Google,
    PressApp,
    json_rows,
    question_id,
    reply,
    session,
    task,
)
from tests.tasks_list_world import ListCalendar, listed
from tests.turn_trace_world import turns

SOAP = "Купити мило"
DOCTOR = "Лікар"


def soap_and_doctor() -> Google:
    return Google(open=[task("t-1", SOAP), task("t-2", DOCTOR, date(2026, 11, 24))])


# ------------------------------------------------------------------ the route


def test_press_route_answers_the_question_as_json() -> None:
    app = PressApp(soap_and_doctor())
    body = app.press("t-1", SOAP, "delete")
    question_id(body)
    assert body["text"] == "Видалити задачу «Купити мило»?"
    body = app.press("t-2", DOCTOR, "complete")
    question_id(body)
    assert body["text"] == "Позначити «Лікар» виконаною?"


def test_seam1_press_over_http_writes_nothing_for_open_completed_and_gone_and_yes_writes() -> None:
    google = soap_and_doctor()
    google.elsewhere = {"t-done": "completed", "t-gone": "gone"}
    app = PressApp(google)
    question_id(app.press("t-1", SOAP, "delete", shown=SHOWN))
    assert (
        app.press("t-done", "Полити квіти", "complete", shown=SHOWN)["text"] == "Вже виконано «Полити квіти»."
    )
    assert (
        app.press("t-gone", "Оплатити світло", "delete", shown=SHOWN)["text"]
        == "Вже немає «Оплатити світло»."
    )
    assert google.writes == []
    assert all(view.changes == [] for view in app.views)
    again = app.press("t-1", SOAP, "delete", shown=SHOWN)
    done = app.answer(question_id(again), "так", shown=SHOWN)
    assert done["text"] == "Видалила «Купити мило»."
    assert google.writes == [("delete_task", "t-1", {"due": ""})]


def test_press_body_out_of_schema_is_refused_without_google() -> None:
    bad: list[dict[str, Any]] = [
        {"task_id": "", "title": SOAP, "press": "delete"},
        {"task_id": ".", "title": SOAP, "press": "delete"},
        {"task_id": "..", "title": SOAP, "press": "delete"},
        {"task_id": "x" * 257, "title": SOAP, "press": "delete"},
        {"task_id": 7, "title": SOAP, "press": "delete"},
        {"task_id": None, "title": SOAP, "press": "delete"},
        {"title": SOAP, "press": "delete"},
        {"task_id": "t-1", "title": SOAP, "press": "edit"},
        {"task_id": "t-1", "title": SOAP, "press": "Delete"},
        {"task_id": "t-1", "title": SOAP},
        {"task_id": "t-1", "title": "м" * 1025, "press": "delete"},
        {"task_id": "t-1", "title": 5, "press": "delete"},
        {"task_id": "t-1", "press": "complete"},
    ]
    for body in bad:
        google = soap_and_doctor()
        app = PressApp(google)
        answered = app.post("/api/task/press", body)
        assert answered["text"] == PRESS_FAILED, body
        assert answered.get("question") is None, body
        assert google.reads == [] and google.writes == [], body


def test_press_failure_of_google_says_press_again() -> None:
    google = soap_and_doctor()
    google.list_error = RuntimeError("tasks down")
    app = PressApp(google)
    body = app.press("t-1", SOAP, "delete")
    assert body["text"] == PRESS_FAILED
    assert google.writes == []


def test_press_is_remembered_as_said_in_the_conversation() -> None:
    google = soap_and_doctor()
    google.elsewhere = {"t-gone": "gone"}
    app = PressApp(google)
    app.press("t-1", "мило", "delete", conversation="c-1")
    app.press("t-gone", DOCTOR, "complete", conversation="c-1")
    said = [e["said"] for e in recent.exchanges(session(), app.store, "c-1")]
    assert said[-2:] == ["Видалити «мило»", "Зроблено «Лікар»"], said


def test_press_writes_one_turn_line_with_the_said_text(capsys: pytest.CaptureFixture[str]) -> None:
    app = PressApp(soap_and_doctor())
    capsys.readouterr()
    app.press("t-1", "мило", "delete", conversation="c-1")
    printed = turns(capsys.readouterr())
    assert len(printed) == 1, printed
    assert printed[0]["text"] == "Видалити «мило»"
    app.press("t-2", DOCTOR, "complete", conversation="c-1")
    printed = turns(capsys.readouterr())
    assert len(printed) == 1, printed
    assert printed[0]["text"] == "Зроблено «Лікар»"


# ------------------------------------------------------------------ redraw through the routes


def test_redraw_after_yes_has_the_card_without_the_task_even_when_google_still_lists_it() -> None:
    google = soap_and_doctor()
    google.keep_listed = True
    app = PressApp(google)
    pressed = app.press("t-1", SOAP, "delete", shown=SHOWN)
    assert "redraw" not in pressed, "a press on an open task changes nothing and redraws nothing"
    done = app.answer(question_id(pressed), "так", shown=SHOWN)
    assert done["text"] == "Видалила «Купити мило»."
    assert [entry["card_id"] for entry in done["redraw"]] == ["c1"]
    entry = done["redraw"][0]
    assert json_rows(entry["card"]) == [(DOCTOR, "до 24 листопада", "t-2")]
    assert SOAP not in entry["text"]
    assert DOCTOR in entry["text"]


def test_redraw_after_a_press_on_a_gone_task() -> None:
    google = Google(open=[task("t-2", DOCTOR)], elsewhere={"t-1": "gone"})
    app = PressApp(google)
    body = app.press("t-1", SOAP, "delete", shown=SHOWN)
    assert body["text"] == "Вже немає «Купити мило»."
    assert [entry["card_id"] for entry in body["redraw"]] == ["c1"]
    assert json_rows(body["redraw"][0]["card"]) == [(DOCTOR, None, "t-2")]


def test_redraw_after_yes_on_a_task_gone_in_between() -> None:
    google = soap_and_doctor()
    app = PressApp(google)
    pressed = app.press("t-1", SOAP, "delete", shown=SHOWN)
    google.open = [task("t-2", DOCTOR, date(2026, 11, 24))]
    done = app.answer(question_id(pressed), "так", shown=SHOWN)
    assert done["text"] == "Вже немає «Купити мило»."
    assert json_rows(done["redraw"][0]["card"]) == [(DOCTOR, "до 24 листопада", "t-2")]


def test_redraw_of_the_last_task_is_the_one_row_card_without_task_id() -> None:
    google = Google(open=[task("t-1", SOAP)])
    app = PressApp(google)
    pressed = app.press("t-1", SOAP, "delete", shown=SHOWN)
    done = app.answer(question_id(pressed), "так", shown=SHOWN)
    item = done["redraw"][0]["card"]["sections"][0]["items"]
    assert [i["text"] for i in item] == [NO_OPEN]
    assert "task_id" not in item[0]


def test_redraw_goes_to_every_shown_tasks_card_with_one_read() -> None:
    google = soap_and_doctor()
    google.keep_listed = True
    app = PressApp(google)
    shown = [
        {"card_id": "c1", "source": {"kind": "tasks"}},
        {"card_id": "c4", "source": {"kind": "tasks"}},
    ]
    pressed = app.press("t-1", SOAP, "delete", shown=shown)
    google.reads.clear()
    done = app.answer(question_id(pressed), "так", shown=shown)
    assert sorted(entry["card_id"] for entry in done["redraw"]) == ["c1", "c4"]
    for entry in done["redraw"]:
        assert json_rows(entry["card"]) == [(DOCTOR, "до 24 листопада", "t-2")]
    assert google.reads.count("list_open_tasks") == 1, google.reads


def test_no_redraw_without_a_tasks_card_in_shown() -> None:
    for shown in (None, [], [{"card_id": "c2", "source": {"kind": "agenda"}}]):
        google = soap_and_doctor()
        app = PressApp(google)
        pressed = app.press("t-1", SOAP, "delete", shown=shown)
        done = app.answer(question_id(pressed), "так", shown=shown)
        assert done["text"] == "Видалила «Купити мило»."
        assert "redraw" not in done, shown


def test_shown_entries_out_of_schema_are_left_out() -> None:
    google = soap_and_doctor()
    app = PressApp(google)
    shown: list[Any] = [
        {"card_id": "c1", "source": {"kind": "tasks"}},
        {"card_id": "x" * 16, "source": {"kind": "tasks"}},
        {"card_id": "", "source": {"kind": "tasks"}},
        {"card_id": "y" * 17, "source": {"kind": "tasks"}},
        {"card_id": 3, "source": {"kind": "tasks"}},
        {"card_id": "c5", "source": {"kind": "agenda"}},
        {"card_id": "c6"},
        {"card_id": "c7", "source": "tasks"},
        "c8",
    ]
    pressed = app.press("t-1", SOAP, "delete", shown=shown)
    done = app.answer(question_id(pressed), "так", shown=shown)
    assert done["text"] == "Видалила «Купити мило»."
    assert sorted(entry["card_id"] for entry in done["redraw"]) == sorted(["c1", "x" * 16])


def test_redraw_when_the_reread_fails_is_failed_and_the_report_stays() -> None:
    google = soap_and_doctor()
    app = PressApp(google)
    pressed = app.press("t-1", SOAP, "delete", shown=SHOWN)
    google.list_error = RuntimeError("tasks down")
    done = app.answer(question_id(pressed), "так", shown=SHOWN)
    assert done["text"] == "Видалила «Купити мило»."
    assert done["redraw"] == [{"card_id": "c1", "failed": True}]


# ------------------------------------------------------------------ JSON


def test_reply_json_of_the_tasks_card_carries_task_id_and_source() -> None:
    calendar = ListCalendar(TaskItem("t1", "оплатити світло"), TaskItem("t2", "нотаріус", date(2026, 11, 13)))
    body = http_app._reply_json(listed(calendar))
    assert body["card"]["source"] == {"kind": "tasks"}
    assert json_rows(body["card"]) == [
        ("оплатити світло", None, "t1"),
        ("нотаріус", "до 13 листопада", "t2"),
    ]


def test_reply_json_drops_task_id_none_source_none_stale_row_and_redraw_none() -> None:
    # Superseded by redraw-all: the day card now carries `source` of kind agenda and `row_id` on its rows.
    calendar = CardCalendar(
        timed("Лікар", utc(2026, 11, 9, 13), utc(2026, 11, 9, 14), date(2026, 11, 9)), ids={"Лікар": "e-1"}
    )
    body = http_app._reply_json(show("які плани на сьогодні?", calendar))
    source = body["card"]["source"]
    assert source["kind"] == "agenda" and source["title"] == "На сьогодні", source
    assert isinstance(source["start"], str) and isinstance(source["end"], str), source
    rows = [item for section in body["card"]["sections"] for item in section["items"]]
    for item in rows:
        assert "task_id" not in item, item
    assert [item.get("row_id") for item in rows] == ["e-1"], rows
    bare = http_app._reply_json(
        Reply("Справи.", card=Card("Справи й файли", [CardSection(None, [CardItem(None, "Паспорт")])]))
    )
    assert "source" not in bare["card"], bare
    bare_row = bare["card"]["sections"][0]["items"][0]
    assert "task_id" not in bare_row and "row_id" not in bare_row, bare_row
    assert "stale_row" not in body
    assert "redraw" not in body
    stale = http_app._reply_json(reply("Вже немає «Лікар».", stale_row=True, redraw=None))
    assert "stale_row" not in stale and "redraw" not in stale, stale
    assert stale["text"] == "Вже немає «Лікар»."


def test_tasks_on_an_empty_list_is_still_the_text_only() -> None:
    reply = listed(ListCalendar())
    assert reply.text == schedule.NO_OPEN_TASKS
    assert reply.card is None
