"""Integration tests that close the feature f6-tools: one test for every acceptance criterion of the feature
(J-1#AC-2, 3, 5, 8; J-2#AC-1 … 12; J-3#AC-1 … 5; J-1#AC-1, 4, 6, 7 not broken; the [тех] switch and eval), and
one for every connection between its slices that `tests/test_f6_tools_integration.py` did not have yet
(S1 → S6, S1 → S7, S6 → сторінка; S6 and S7 were not built then).

Written by the slice tester (mode block) from `.engine/architecture/feature/f6-tools.md`, the journeys
it cites (their standing text) and the public signatures, without the code. Each test drives the app through
its routes with the real tool loop and the real JSON tasks of `AI` over a stand-in model client, the real
tools, `actions`, `cases.documents` and the real `GoogleWork` over a stand-in Google that keeps its state
(`tests/f6_close_world.py`). The flag `use_tools` is on for mama's account unless a test says otherwise.
Every expected text, date and time is written by hand; `NOW` is Monday 10 November 2036, 10:07 Berlin.
"""

import copy
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, cast

from mamamemory import evaluation, planning, tools
from mamamemory.assistant import ROUTE_SCHEMA
from mamamemory.evaluation import Run
from mamamemory.integrations.ai import AI
from tests.f6_close_world import (
    JPEG,
    PDF,
    CloseApp,
    LiveGoogle,
    action,
    card_rows,
    event,
    full_screen,
    task,
)
from tests.f6_tools_world import EVENTS_PATH, FLAG, NOW, SUB_B, TASKS_PATH
from tests.test_one_task_http import SUB
from tests.test_one_task_planning import FakeAI

WEEK_PHRASE = "що в мене на цей тиждень?"
TASKS_PHRASE = "які в мене задачі?"
MOVE_PHRASE = "перенеси лікаря на четвер о десятій"
THURSDAY_TEN = {"title": "лікар", "new_start_local": "2036-11-13T10:00"}
NOTHING_CHANGED = "Добре, нічого не змінюю."
NOT_ACTUAL = "Питання вже не діє."
NOT_HEARD = "Не почула, спробуйте ще раз."
CASE_NOT_FOUND = "Не знайшла такої справи. Скажіть ім'я чи назву інакше."
SCHMIDT = "пані Шмідт"
KOVAL = "пан Коваль"
WOLF = "пан Вольф"
S7_TOOLS = {
    "tasks_add",
    "plan_week",
    "case_note",
    "case_move",
    "case_recall",
    "journal_working_on",
    "journal_ask",
    "help",
}

# Berlin local times (UTC+1). The week of NOW is Monday 10 – Sunday 16 November 2036.
HAIRDRESSER_TODAY = event("e-5", "Перукар", "2036-11-10T15:00:00+01:00", "2036-11-10T16:00:00+01:00")
DOCTOR_TUE = event("e-1", "Лікар", "2036-11-11T14:00:00+01:00", "2036-11-11T15:00:00+01:00")
PHARMACY_THU = event("e-3", "Аптека", "2036-11-13T10:00:00+01:00", "2036-11-13T11:00:00+01:00")
DOCTOR_FRI = event("e-2", "Лікар", "2036-11-14T09:00:00+01:00", "2036-11-14T10:00:00+01:00")
BANK_NEXT_MONDAY = event("e-4", "Банк", "2036-11-17T09:00:00+01:00", "2036-11-17T10:00:00+01:00")

# Materials: 3, 5 and 7 November 09:00Z are the same days in Berlin (10:00).
DAY_3 = datetime(2036, 11, 3, 9, 0, tzinfo=UTC)
DAY_5 = datetime(2036, 11, 5, 9, 0, tzinfo=UTC)
DAY_7 = datetime(2036, 11, 7, 9, 0, tzinfo=UTC)
PHOTO_P1 = {
    "material_id": "p-1",
    "kind": "photo",
    "mime": "image/jpeg",
    "title": SCHMIDT,
    "date": "7 листопада",
}


def split_move(text: str) -> tuple[str, str]:
    """«Перенести «X» з <було> на <стане>?» → (було, стане)."""
    assert text.startswith("Перенести «Лікар» з "), text
    assert text.endswith("?"), text
    old, sep, new = text.removeprefix("Перенести «Лікар» з ").partition(" на ")
    assert sep, text
    return old, new


def texts_of(reply: dict[str, Any]) -> list[str]:
    return [text for _, rows in card_rows(reply) for _, text, _ in rows]


def deletes(google: LiveGoogle) -> list[str]:
    return [where for method, where, _ in google.writes() if method == "DELETE"]


def doctor_question(app: CloseApp) -> dict[str, Any]:
    app.model.plan("calendar_edit", dict(THURSDAY_TEN))
    reply = app.message(MOVE_PHRASE, "m-move")
    action(reply)
    old, new = split_move(reply["text"])
    assert "14:00" in old and "10:00" in new, reply["text"]
    question: dict[str, Any] = reply["question"]
    return question


def schmidt_with_one_photo(app: CloseApp) -> None:
    app.put_case("c-1", SCHMIDT)
    app.put_document("p-1", "c-1", DAY_7, summary="Аналіз крові пані Шмідт")
    app.put_case("c-2", KOVAL)
    app.put_document("k-1", "c-2", DAY_3, summary="Договір оренди")


# ------------------------------------------------------------------ connections between slices


def test_s1_to_s6_the_loop_runs_case_show_material_and_its_documents_reach_the_page_as_is() -> None:
    app = CloseApp()
    schmidt_with_one_photo(app)
    app.model.pick(SCHMIDT)
    app.model.plan("case_show_material", {"case_name": SCHMIDT})
    reply = app.message("покажи документ пані Шмідт", "m-1")

    assert "case_show_material" in app.model.declared()
    assert reply["documents"] == [PHOTO_P1]
    assert reply.get("question") is None
    assert "route" not in app.model.asked, "the router answered, not the loop"


def test_s1_to_s7_the_loop_runs_help_and_its_reply_is_the_guide_as_is() -> None:
    app = CloseApp()
    app.model.plan("help", {})
    reply = app.message("що ти вмієш?", "m-1")

    assert S7_TOOLS <= set(app.model.declared())
    guide = app.client.get("/api/guide")
    assert guide.status_code == 200, guide.text
    assert reply["text"] == guide.json()["reply"]["text"]
    assert reply.get("question") is None
    assert "route" not in app.model.asked, "the router answered, not the loop"


def test_s6_to_the_page_a_document_carries_its_file_address_served_only_to_its_own_account() -> None:
    app = CloseApp()
    app.put_case("c-1", SCHMIDT)
    app.put_document(
        "f-1", "c-1", DAY_5, data=PDF, mime="application/pdf", kind="file", summary="Лист з банку"
    )
    app.put_case("c-9", WOLF, account=SUB_B)
    app.put_document("w-1", "c-9", DAY_5, summary="Аналіз крові пана Вольфа", account=SUB_B)
    app.model.pick(SCHMIDT)
    app.model.plan("case_show_material", {"case_name": SCHMIDT})
    reply = app.message("покажи документ пані Шмідт", "m-1")

    assert reply["documents"] == [
        {
            "material_id": "f-1",
            "kind": "file",
            "mime": "application/pdf",
            "title": SCHMIDT,
            "date": "5 листопада",
        }
    ]
    own = app.client.get("/api/files/f-1")
    assert own.status_code == 200
    assert own.content == PDF
    assert own.headers["content-type"].split(";")[0].strip() == "application/pdf"
    foreign = app.client.get("/api/files/w-1")
    unknown = app.client.get("/api/files/no-such-file")
    assert foreign.status_code == 404 and unknown.status_code == 404
    assert foreign.content == unknown.content
    assert app.client_b.get("/api/files/w-1").content == JPEG
    nobody = app.signed_in(SUB, "mama@example.com")
    nobody.cookies.clear()
    assert nobody.get("/api/files/f-1").status_code == 401


# ------------------------------------------------------------------ J-1: what I have


def test_J1_AC2_the_week_is_a_card_of_its_days_with_timed_events_and_tasks_without_time() -> None:
    google = LiveGoogle(
        [task("t-1", "Оплатити світло", date(2036, 11, 12))], [DOCTOR_TUE, PHARMACY_THU, BANK_NEXT_MONDAY]
    )
    app = CloseApp(google)
    app.model.plan("calendar_list", {"period": "week"})
    reply = app.message(WEEK_PHRASE, "m-1")

    assert len(app.model.tool_configs) >= 1
    assert reply["card"]["title"] == "На цей тиждень"
    assert [(heading, [(time, text) for time, text, _ in rows]) for heading, rows in card_rows(reply)] == [
        ("Вівторок, 11 листопада", [("14:00", "Лікар")]),
        ("Четвер, 13 листопада", [("10:00", "Аптека")]),
        ("Задачі без часу", [(None, "Оплатити світло")]),
    ]


def test_J1_AC8_today_through_the_tools_is_the_card_for_today_with_its_events_and_their_times() -> None:
    app = CloseApp(LiveGoogle([], [HAIRDRESSER_TODAY, DOCTOR_TUE]))
    app.model.plan("calendar_list", {"period": "today"})
    reply = app.message("що в мене сьогодні?", "m-1")

    assert reply["card"]["title"] == "На сьогодні"
    assert [(time, text) for _, rows in card_rows(reply) for time, text, _ in rows] == [("15:00", "Перукар")]


def test_J1_AC3_tasks_through_the_tools_are_every_open_task_with_its_due_date_beside_it() -> None:
    google = LiveGoogle(
        [
            task("t-1", "Оплатити світло", date(2036, 11, 13)),
            task("t-2", "Купити ліки"),
            task("t-3", "Старий звіт", date(2036, 11, 3), status="completed"),
        ],
        [],
    )
    app = CloseApp(google)
    app.model.plan("tasks_list", {})
    reply = app.message(TASKS_PHRASE, "m-1")

    assert reply["card"]["title"] == "Задачі в списку"
    rows = [(text, note) for _, section in card_rows(reply) for _, text, note in section]
    assert sorted(rows, key=lambda r: r[0]) == [("Купити ліки", None), ("Оплатити світло", "до 13 листопада")]


def test_J1_AC5_a_calendar_that_does_not_answer_and_a_lost_sign_in_are_told_in_human_words() -> None:
    google = LiveGoogle([task("t-1", "Оплатити світло", date(2036, 11, 12))], [DOCTOR_TUE])
    google.down.add("events")
    app = CloseApp(google)
    app.model.answers["route"] = {"intent": "schedule"}
    app.model.plan("calendar_list", {"period": "week"})
    reply = app.message(WEEK_PHRASE, "m-1")
    # What happened and what to do, in words: it failed, ask again (the exact words — Q1, the disputed file).
    assert reply["text"].startswith("Не вдалося"), reply
    assert reply["text"].endswith("спробуйте ще раз."), reply
    assert reply.get("card") is None and reply.get("question") is None, reply

    # The Google sign-in ran out: the page gets 401 without a redirect, its cue to show «Увійти».
    google.down.clear()
    app.expired.add(SUB)
    app.model.plan("calendar_list", {"period": "week"})
    refused = app.post(WEEK_PHRASE, "m-2")
    assert refused.status_code == 401, refused.text
    assert "location" not in refused.headers


def test_J1_AC1_with_tools_on_the_open_shows_nothing_of_a_draft_plan_with_its_open_question() -> None:
    app = CloseApp(LiveGoogle([], [DOCTOR_TUE]))
    asked = planning.start(
        app.session(),
        "у четвер подзвонити нотаріусу",
        ai=cast(AI, FakeAI(duration_min=None)),
        calendar=app.works[SUB],
        store=app.store,
        now=NOW,
        config=app.config,
    )
    assert asked.question is not None, asked
    app.model.plan("calendar_list", {"period": "week"})
    app.message(WEEK_PHRASE, "m-1")
    draft = copy.deepcopy(app.store.get(SUB, planning.DRAFT_PATH))

    opened = app.open()
    for reply in opened["replies"]:
        assert reply.get("plan") is None, reply
        question = reply.get("question")
        assert question is None or question["kind"] == "case", reply
    assert opened["login_needed"] is False
    assert app.store.get(SUB, planning.DRAFT_PATH) == draft


def test_J1_AC4_the_card_from_the_tools_is_read_aloud_whole() -> None:
    app = CloseApp(LiveGoogle([], [DOCTOR_TUE, PHARMACY_THU]))
    app.model.plan("calendar_list", {"period": "week"})
    reply = app.message(WEEK_PHRASE, "m-1")
    assert reply["card"]["title"] == "На цей тиждень"

    first = app.client.post("/api/speak", json={"text": reply["text"], "part": 0})
    assert first.status_code == 200, first.text
    for part in range(1, int(first.headers["x-parts"])):
        more = app.client.post("/api/speak", json={"text": reply["text"], "part": part})
        assert more.status_code == 200, more.text
    spoken = " ".join(said for said, _, _ in app.speaker.calls)
    for shown in ("Лікар", "14:00", "Аптека", "10:00"):
        assert shown in spoken, (shown, spoken)


def test_J1_AC6_a_spoken_question_is_heard_and_then_answered_through_the_tools_like_a_typed_one() -> None:
    app = CloseApp(LiveGoogle([], [DOCTOR_TUE]))
    app.model.answers["transcribe"] = "Що в мене на цей тиждень?"
    heard = app.client.post(
        "/api/transcribe", content=b"OggS fake opus", headers={"content-type": "audio/ogg"}
    )
    assert heard.status_code == 200, heard.text
    assert heard.json() == {"text": "Що в мене на цей тиждень?"}

    app.model.plan("calendar_list", {"period": "week"})
    reply = app.message(heard.json()["text"], "m-1")
    assert reply["card"]["title"] == "На цей тиждень"
    assert texts_of(reply) == ["Лікар"]


def test_J1_AC7_nothing_heard_is_said_in_human_words_and_reaches_no_tool() -> None:
    app = CloseApp(LiveGoogle([], [DOCTOR_TUE]))
    app.model.answers["transcribe"] = ""
    silent = app.client.post(
        "/api/transcribe", content=b"OggS fake opus", headers={"content-type": "audio/ogg"}
    )
    assert silent.status_code == 400, silent.text
    assert silent.json() == {"error": NOT_HEARD}
    empty = app.client.post("/api/transcribe", content=b"", headers={"content-type": "audio/ogg"})
    assert empty.status_code == 400, empty.text
    assert empty.json() == {"error": NOT_HEARD}
    assert app.model.tool_configs == []


# ------------------------------------------------------------------ J-2: change or delete


def test_J2_AC1_a_delete_asks_by_the_tasks_name_with_yes_and_no_and_the_task_stays() -> None:
    google = LiveGoogle([task("t-1", "aSXSA"), task("t-2", "Купити ліки")], [DOCTOR_TUE])
    app = CloseApp(google)
    app.model.plan("tasks_delete", {"title": "aSXSA"})
    reply = app.message("видали задачу aSXSA", "m-1")

    action(reply)
    assert reply["text"] == "Видалити задачу «aSXSA»?"
    assert google.writes() == []
    assert google.task_titles() == ["aSXSA", "Купити ліки"]


def test_J2_AC2_yes_by_button_or_by_word_deletes_the_task_in_google_and_says_so() -> None:
    for how in ("button", "word"):
        google = LiveGoogle([task("t-1", "aSXSA"), task("t-2", "Купити ліки")], [])
        app = CloseApp(google)
        app.model.plan("tasks_delete", {"title": "aSXSA"})
        question = action(app.message("видали задачу aSXSA", "m-1"))
        done = app.button(question, "так") if how == "button" else app.say(question, "так", "m-2")

        assert done["text"] == "Видалила «aSXSA».", how
        assert done.get("question") is None, how
        assert deletes(google) == [f"{TASKS_PATH}/t-1"], how
        assert google.task_titles() == ["Купити ліки"], how


def test_J2_AC3_no_stop_or_another_phrase_under_a_move_change_nothing_in_the_calendar() -> None:
    for said in ("ні", "стоп", TASKS_PHRASE):
        google = LiveGoogle([task("t-2", "Купити ліки")], [DOCTOR_TUE])
        app = CloseApp(google)
        question = doctor_question(app)
        if said == TASKS_PHRASE:
            app.model.plan("tasks_list", {})
        reply = app.say(question, said, "m-2")

        if said == TASKS_PHRASE:
            assert reply["card"]["title"] == "Задачі в списку", reply
            assert texts_of(reply) == ["Купити ліки"]
        else:
            assert reply["text"] == NOTHING_CHANGED, (said, reply)
        assert reply.get("question") is None, (said, reply)
        assert google.writes() == [], said
        assert google.events == [DOCTOR_TUE], said


def test_J2_AC4_a_move_shows_from_which_day_and_time_to_which_with_yes_and_no() -> None:
    google = LiveGoogle([], [DOCTOR_TUE])
    app = CloseApp(google)
    app.model.plan("calendar_edit", dict(THURSDAY_TEN))
    reply = app.message(MOVE_PHRASE, "m-1")

    action(reply)
    old, new = split_move(reply["text"])
    assert "14:00" in old and ("вівтор" in old or "11 листопада" in old), reply["text"]
    assert "10:00" in new and ("четвер" in new or "13 листопада" in new), reply["text"]
    assert google.writes() == []


def test_J2_AC5_a_name_that_nothing_matches_is_not_found_in_words_and_nothing_changes() -> None:
    google = LiveGoogle([task("t-1", "aSXSA"), task("t-2", "Оплатити світло")], [DOCTOR_TUE])
    app = CloseApp(google)
    asks = [
        ("tasks_delete", {"title": "купити слона"}, "видали задачу купити слона"),
        ("tasks_complete", {"title": "купити слона"}, "я зробила купити слона"),
        (
            "calendar_edit",
            {"title": "стоматолог", "new_start_local": "2036-11-13T10:00"},
            "перенеси стоматолога",
        ),
    ]
    for number, (name, args, said) in enumerate(asks):
        app.model.plan(name, args)
        reply = app.message(said, f"m-{number}")
        assert reply["text"].startswith("Не знайшла"), (name, reply)
        assert "Скажіть назву інакше" in reply["text"], (name, reply)
        assert reply.get("question") is None, (name, reply)
    assert google.writes() == []
    assert google.task_titles() == ["aSXSA", "Оплатити світло"]
    assert google.events == [DOCTOR_TUE]


def test_J2_AC6_three_matching_tasks_are_asked_one_by_one_and_only_the_yes_ones_are_deleted() -> None:
    google = LiveGoogle(
        [task("t-1", "тест 1"), task("t-2", "тест 2"), task("t-3", "тест 3"), task("t-4", "Купити ліки")], []
    )
    app = CloseApp(google)
    app.model.plan("tasks_delete", {"title": "тест"})
    first = app.message("видали тестові таски", "m-1")
    assert "«тест 1» (1 з 3)" in first["text"], first
    assert google.writes() == []
    second = app.button(action(first), "так")
    assert "«тест 2» (2 з 3)" in second["text"], second
    third = app.button(action(second), "ні")
    assert "«тест 3» (3 з 3)" in third["text"], third
    last = app.button(action(third), "так")

    assert last.get("question") is None, last
    assert deletes(google) == [f"{TASKS_PATH}/t-1", f"{TASKS_PATH}/t-3"]
    assert google.task_titles() == ["тест 2", "Купити ліки"]


def test_J2_AC7_closing_and_opening_the_app_again_shows_no_question_and_changes_nothing() -> None:
    google = LiveGoogle([task("t-1", "aSXSA")], [])
    app = CloseApp(google)
    app.model.plan("tasks_delete", {"title": "aSXSA"})
    action(app.message("видали задачу aSXSA", "m-1"))

    opened = app.open()
    for reply in opened["replies"]:
        question = reply.get("question")
        assert question is None or question["kind"] != "action", reply
        assert "aSXSA" not in reply.get("text", ""), reply
    assert google.writes() == []
    assert google.task_titles() == ["aSXSA"]


def test_J2_AC8_two_events_of_one_name_are_offered_with_day_and_time_and_nothing_moves_before_yes() -> None:
    google = LiveGoogle([], [DOCTOR_TUE, DOCTOR_FRI])
    app = CloseApp(google)
    app.model.plan("calendar_edit", dict(THURSDAY_TEN))
    reply = app.message(MOVE_PHRASE, "m-1")

    question = reply["question"]
    assert question is not None and question["kind"] == "action", reply
    labels = reply["choices"]
    assert len(labels) == 2, labels
    tuesday = [label for label in labels if "14:00" in label]
    friday = [label for label in labels if "9:00" in label]
    assert len(tuesday) == 1 and len(friday) == 1, labels
    assert "11 листопада" in tuesday[0] or "вівтор" in tuesday[0].lower(), labels
    assert "14 листопада" in friday[0] or "ятниц" in friday[0].lower(), labels
    assert google.writes() == []

    chosen = app.button(question, friday[0])
    move = action(chosen)
    old, new = split_move(chosen["text"])
    assert "9:00" in old and ("14 листопада" in old or "ятниц" in old), chosen["text"]
    assert "10:00" in new, chosen["text"]
    assert google.writes() == []

    app.button(move, "так")
    patches = [(where, body) for method, where, body in google.writes() if method == "PATCH"]
    assert [where for where, _ in patches] == [f"{EVENTS_PATH}/e-2"]
    start = datetime.fromisoformat(patches[0][1]["start"]["dateTime"])
    end = datetime.fromisoformat(patches[0][1]["end"]["dateTime"])
    assert start == datetime(2036, 11, 13, 9, 0, tzinfo=UTC)
    assert end - start == timedelta(hours=1)


def test_J2_AC9_no_with_a_new_time_under_a_move_is_a_new_question_with_that_time_and_nothing_moves() -> None:
    google = LiveGoogle([], [DOCTOR_TUE])
    app = CloseApp(google)
    question = doctor_question(app)
    app.model.answers["parse_when"] = {
        "is_answer": True,
        "day": "2036-11-14",
        "start_local": "2036-11-14T10:00",
    }
    reply = app.say(question, "ні, на п'ятницю о десятій", "m-2")

    action(reply)
    _, new = split_move(reply["text"])
    assert "10:00" in new and ("14 листопада" in new or "ятниц" in new.lower()), reply["text"]
    assert google.writes() == []
    assert google.events == [DOCTOR_TUE]


def test_J2_AC10_an_old_yes_after_an_answer_or_another_phrase_deletes_nothing_and_is_not_actual() -> None:
    for how in ("button", "word", "another phrase"):
        google = LiveGoogle([task("t-1", "aSXSA"), task("t-2", "Купити ліки")], [])
        app = CloseApp(google)
        app.model.plan("tasks_delete", {"title": "aSXSA"})
        question = action(app.message("видали задачу aSXSA", "m-1"))
        if how == "button":
            app.button(question, "ні")
        elif how == "word":
            app.say(question, "ні", "m-2")
        else:
            app.model.plan("tasks_list", {})
            app.say(question, TASKS_PHRASE, "m-2")
        old = app.button(question, "так")

        assert old["text"] == NOT_ACTUAL, (how, old)
        assert old.get("question") is None, (how, old)
        assert google.writes() == [], how
        assert google.task_titles() == ["aSXSA", "Купити ліки"], how


def test_J2_AC11_repeat_under_a_delete_question_gives_the_same_question_and_buttons_and_deletes_nothing() -> (
    None
):
    google = LiveGoogle([task("t-1", "aSXSA"), task("t-2", "Купити ліки")], [])
    app = CloseApp(google)
    app.model.plan("tasks_delete", {"title": "aSXSA"})
    asked = app.message("видали задачу aSXSA", "m-1")
    again = app.say(action(asked), "повтори", "m-2")

    assert again["text"] == asked["text"]
    repeated = action(again)
    assert google.writes() == []
    assert app.button(repeated, "так")["text"] == "Видалила «aSXSA»."
    assert deletes(google) == [f"{TASKS_PATH}/t-1"]


def test_J2_AC12_i_did_it_asks_to_mark_it_done_and_yes_takes_it_off_the_task_list() -> None:
    google = LiveGoogle([task("t-1", "Купити ліки"), task("t-2", "Оплатити світло")], [])
    app = CloseApp(google)
    app.model.plan("tasks_complete", {"title": "Купити ліки"})
    asked = app.message("я зробила «Купити ліки»", "m-1")

    assert asked["text"] == "Позначити «Купити ліки» виконаною?"
    assert google.writes() == []
    done = app.button(action(asked), "так")
    assert done["text"] == "Позначила «Купити ліки» виконаною."
    assert google.task_titles() == ["Оплатити світло"]

    app.model.plan("tasks_list", {})
    listed = app.message(TASKS_PHRASE, "m-2")
    assert texts_of(listed) == ["Оплатити світло"]


# ------------------------------------------------------------------ J-3: show a document


def test_J3_AC1_after_talking_about_a_case_its_one_photo_is_shown_with_the_cases_name_and_date() -> None:
    app = CloseApp()
    schmidt_with_one_photo(app)
    app.model.pick(SCHMIDT)
    app.model.answers["answer_case"] = {
        "found": True,
        "answer": "Пані Шмідт: HbA1c 7,2, повторити через місяць.",
    }
    app.model.plan("case_recall", {})
    told = app.message("Що ми знаємо про пані Шмідт?", "m-1")
    assert told.get("documents") is None, told

    app.model.pick(None)
    app.model.plan("case_show_material", {})
    shown = app.message("покажи мені сам документ", "m-2")
    assert shown["documents"] == [PHOTO_P1]
    # The name and the date are in the words of the reply too: J-3 S3 reads them aloud on 🔊.
    assert SCHMIDT in shown["text"] and "7 листопада" in shown["text"], shown
    assert shown.get("question") is None, shown
    assert app.client.get("/api/files/p-1").content == JPEG


def test_J3_AC2_a_shown_photo_opens_on_the_whole_screen_and_closes_back_to_the_conversation(
    tmp_path: Path,
) -> None:
    app = CloseApp()
    schmidt_with_one_photo(app)
    app.model.pick(SCHMIDT)
    app.model.plan("case_show_material", {"case_name": SCHMIDT})
    shown = app.message("покажи документ пані Шмідт", "m-1")
    assert shown["documents"] == [PHOTO_P1]

    page = full_screen(app.client, tmp_path, shown["documents"][0])
    assert page["blockImages"] == ["/api/files/p-1"], page
    assert page["fullScreenButtons"] == 1, page
    assert page["opened"] == ["p-1"], page
    assert page["viewerShown"] is True, page
    assert page["viewerImages"] == ["/api/files/p-1"], page
    assert page["closeButtons"] == 1, page
    assert page["viewerShownAfterClose"] is False, page
    assert page["blockStillShown"] is True, page
    assert app.client.get(page["viewerImages"][0]).content == JPEG


def test_J3_AC3_three_documents_are_a_list_of_three_different_rows_and_a_press_shows_exactly_that_one() -> (
    None
):
    app = CloseApp()
    app.put_case("c-1", SCHMIDT)
    app.put_document("p-1", "c-1", DAY_3, summary="Аналіз крові")
    app.put_document("p-2", "c-1", DAY_5, mime="image/png", summary="Рецепт з аптеки")
    app.put_document(
        "f-1", "c-1", DAY_7, data=PDF, mime="application/pdf", kind="file", summary="Лист з банку"
    )
    app.put_note("n-1", "c-1", "аналізи здати натщесерце", DAY_5)
    app.model.pick(SCHMIDT)
    app.model.plan("case_show_material", {"case_name": SCHMIDT})
    listed = app.message("покажи документ пані Шмідт", "m-1")

    question = listed["question"]
    assert question is not None and question["kind"] == "document_choose", listed
    labels = listed["choices"]
    assert len(labels) == 3 and len(set(labels)) == 3, labels
    for summary, day in (
        ("Аналіз крові", "3 листопада"),
        ("Рецепт з аптеки", "5 листопада"),
        ("Лист з банку", "7 листопада"),
    ):
        rows = [label for label in labels if summary in label]
        assert len(rows) == 1 and day in rows[0], (summary, labels)
    assert sorted(d["material_id"] for d in listed["documents"]) == ["f-1", "p-1", "p-2"]

    pressed = app.press_document(question, "p-2")
    assert pressed["documents"] == [
        {"material_id": "p-2", "kind": "photo", "mime": "image/png", "title": SCHMIDT, "date": "5 листопада"}
    ]


def test_J3_AC4_a_case_with_notes_only_or_no_such_case_is_said_in_human_words() -> None:
    app = CloseApp()
    schmidt_with_one_photo(app)
    app.put_case("c-3", "пані Мюллер")
    app.put_note("n-1", "c-3", "пані Мюллер просила передзвонити", DAY_5)

    app.model.pick("пані Мюллер")
    app.model.plan("case_show_material", {"case_name": "пані Мюллер"})
    notes = app.message("покажи документ пані Мюллер", "m-1")
    assert notes["text"] == "У справі «пані Мюллер» немає документів, лише записи."
    assert notes.get("documents") is None and notes.get("question") is None, notes

    app.model.pick("пан Бергер")
    app.model.plan("case_show_material", {"case_name": "пан Бергер"})
    missing = app.message("покажи документ пана Бергера", "m-2")
    assert missing["text"] == CASE_NOT_FOUND
    assert missing.get("documents") is None, missing


def test_J3_AC5_a_document_of_another_account_is_not_found_by_its_case_name_and_its_file_stays_hidden() -> (
    None
):
    app = CloseApp(flags=(SUB, SUB_B))
    schmidt_with_one_photo(app)
    app.put_case("c-9", WOLF, account=SUB_B)
    app.put_document("w-1", "c-9", DAY_5, summary="Аналіз крові пана Вольфа", account=SUB_B)

    app.model.pick(WOLF)
    app.model.plan("case_show_material", {"case_name": WOLF})
    reply = app.message("покажи документ пана Вольфа", "m-1")
    assert reply["text"] == CASE_NOT_FOUND
    assert reply.get("documents") is None, reply
    foreign = app.client.get("/api/files/w-1")
    unknown = app.client.get("/api/files/no-such-file")
    assert foreign.status_code == 404 and unknown.status_code == 404
    assert foreign.content == unknown.content

    # The same request of the account it belongs to shows it: the document is there, only not for mama.
    app.model.plan("case_show_material", {"case_name": WOLF})
    own = app.message("покажи документ пана Вольфа", "m-2", client=app.client_b)
    assert [d["material_id"] for d in own["documents"]] == ["w-1"]


# ------------------------------------------------------------------ [тех]: the switch and the eval


def test_tech_use_tools_switches_the_path_and_the_eval_holds_loop_and_router_on_the_same_phrases() -> None:
    google = LiveGoogle([task("t-1", "Купити ліки")], [])
    app = CloseApp(google, flags=())
    app.model.answers["route"] = {"intent": "tasks"}
    before = app.message(TASKS_PHRASE, "m-1")
    assert app.model.tool_configs == [], "the loop ran without the flag"
    assert texts_of(before) == ["Купити ліки"]

    app.store.set(SUB, FLAG, {"on": True})
    app.model.plan("tasks_list", {})
    after = app.message(TASKS_PHRASE, "m-2")
    assert len(app.model.tool_configs) == 1
    assert texts_of(after) == ["Купити ліки"]

    corpus = evaluation.CORPUS
    plain = [case for case in corpus if case.reply_to is None]
    assert {t.name for t in tools.TOOLS} <= {case.tool for case in plain}
    assert {case.intent for case in corpus if case.intent is not None} <= set(
        ROUTE_SCHEMA["properties"]["intent"]["enum"]
    )
    runs = [Run(case, "loop", "loop-model", case.tool, 1.0, False) for case in corpus]
    runs += [Run(case, "route", "router", case.intent, 1.0, False) for case in corpus]
    loop, route = evaluation.scores(runs)
    assert (loop.kind, route.kind) == ("loop", "route")
    assert loop.total == len(plain) == route.plain_total
    assert loop.right == len(plain)
    assert route.plain_right == len([case for case in plain if case.intent is not None])
    assert route.total == len(corpus)
