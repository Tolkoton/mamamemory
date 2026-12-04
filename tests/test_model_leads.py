"""Contract tests of the slice model-leads (`.engine/slices/model-leads.md`): the model leads the
conversation, the code holds «так» before every write to Calendar and Tasks and says what Google shows
after a write.

Seams 1–6 and invariants I1–I4 of the contract; the model is a scripted fake, Google — the emulator `walker`.
"""

import json
from datetime import timedelta
from typing import Any

import pytest
from google.genai import errors

from mamamemory import lead
from mamamemory.integrations.ai import DeadlinePassed
from mamamemory.replies import Question, Reply
from tests.model_leads_world import (
    ADD_MEETING,
    CONVERSATION,
    NOW,
    World,
    call,
    calls,
    names_answered,
    names_called,
    says,
    server_error,
    texts_of,
    well_formed,
)

FAILED = (DeadlinePassed, errors.ServerError)


def proposed(
    world: World, changes: dict[str, Any], text: str = "Додай зустріч з Шарлоттою в неділю об 11-й"
) -> Reply:
    world.model.then(calls(call("propose_changes", changes)), says("Записати?"))
    reply = world.say(text)
    assert reply.plan is not None and reply.question is not None
    return reply


def plan_question(reply: Reply) -> Question:
    assert reply.question is not None
    return reply.question


def plan_id_of(reply: Reply) -> str:
    assert reply.plan is not None
    return reply.plan.plan_id


# --- Seam 1 / I1: nothing is written without «так» ------------------------------------------------------


def test_I1_no_phrase_without_yes_writes_to_calendar_or_tasks() -> None:
    world = World()
    task = world.task("Купити ліки")
    event = world.event("Перукар", "2026-12-05T15:00")
    before = world.google()
    changes = {
        "changes": [
            {"op": "calendar_add", "title": "Нотаріус", "start": "2026-12-07T10:00"},
            {"op": "calendar_update", "id": event, "start": "2026-12-05T16:00"},
            {"op": "calendar_delete", "id": event},
            {"op": "task_add", "title": "Хліб"},
            {"op": "task_complete", "id": task},
            {"op": "task_delete", "id": task},
        ]
    }
    world.model.then(
        calls(call("propose_changes", changes), call("case_create", {"name": "До ремонту"})),
        calls(call("case_note", {"case": "До ремонту", "text": "фарба біла"})),
        says("Записати?"),
    )
    reply = world.say("Зроби все це")
    assert reply.plan is not None
    assert world.google() == before
    for later in ("Ні, о 12-й", "добре", "так, тільки до 14-ї"):
        world.model.then(says("Добре."))
        world.say(later, plan_question(reply))
        assert world.google() == before


@pytest.mark.parametrize("tool", sorted(lead.OLD))
def test_seam1_old_tools_write_nothing_to_google(tool: str) -> None:
    world = World()
    world.task("Купити ліки")
    before = world.google()
    world.model.then(calls(call(tool, {"what": "резюме"} if tool == "document_find" else {})), says("{}"))
    try:
        world.say("Що ти вмієш?" if tool == "help" else "зараз працюю над звітом")
    except FAILED:
        pass
    assert world.google() == before


def test_seam1_after_the_press_the_shown_plan_is_written() -> None:
    world = World()
    reply = proposed(world, ADD_MEETING)
    done = world.press(reply)
    assert any("Шарлоттою" in row for row in world.google()["calendar"])
    assert "Шарлоттою" in done.text


# --- Seam 2 / I3: the summary is read from Google -------------------------------------------------------


def test_I3_a_monthly_task_deleted_is_named_back_in_the_list() -> None:
    world = World()
    monthly = world.task("Оплатити квартиру", "2026-12-10", monthly=True)
    world.model.then(
        calls(call("propose_changes", {"changes": [{"op": "task_delete", "id": monthly}]})), says("Видалити?")
    )
    reply = world.say("Видали оплату квартири")
    assert "Видалити?" in reply.text
    done = world.press(reply)
    assert "знову в списку" in done.text
    assert "Оплатити квартиру" in done.text


def test_I3_an_event_that_google_does_not_show_is_not_called_written(monkeypatch: pytest.MonkeyPatch) -> None:
    world = World()
    reply = proposed(world, ADD_MEETING)
    original = world.memory.request

    def refusing(method: str, url: str, **kwargs: Any) -> Any:
        if method == "POST":
            raise RuntimeError("google is down")
        return original(method, url, **kwargs)

    monkeypatch.setattr(world.memory, "request", refusing)
    done = world.press(reply)
    assert "не записано" in done.text.casefold()


# --- Seam 3 / I4: the history between requests ---------------------------------------------------------


def test_seam3_the_second_request_holds_the_first_phrase_its_call_and_answer() -> None:
    world = World()
    world.model.then(calls(call("tasks_list")), says("У вас одна задача."))
    world.task("Купити ліки")
    world.say("Які в мене задачі?")
    world.model.then(says("Добре."))
    world.say("А ще?")
    sent = world.last_sent()
    assert "Які в мене задачі?" in "\n".join(texts_of(sent))
    assert names_called(sent) == ["tasks_list"] and names_answered(sent) == ["tasks_list"]
    assert well_formed(sent)


def test_seam3_a_tool_with_a_ready_reply_leaves_every_call_answered() -> None:
    world = World()
    world.model.then(calls(call("help"), call("tasks_list")))
    world.say("Що ти вмієш?")
    world.model.then(says("Так."))
    world.say("Дякую")
    sent = world.last_sent()
    assert sorted(names_called(sent)) == sorted(names_answered(sent)) == ["help", "tasks_list"]
    assert well_formed(sent)


def test_I4_history_stays_within_the_bytes_over_many_phrases(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lead, "HISTORY_BYTES", 6_000)
    monkeypatch.setattr(lead, "TOOL_RESULT_CHARS", 1_500)
    world = World()
    for n in range(12):
        world.task(f"Задача номер {n} " + "дуже довга назва " * 10)
    for n in range(8):
        world.model.then(calls(call("tasks_list")), says("Ось задачі."))
        world.say(f"Які в мене задачі? {n}")
        stored = json.dumps(world.stored_history(), ensure_ascii=False).encode()
        assert len(stored) <= lead.HISTORY_BYTES
    world.model.then(says("Добре."))
    world.say("Дякую")
    assert well_formed(world.last_sent())


def test_I4_one_phrase_longer_than_the_bytes_is_cut_and_the_next_works(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(lead, "HISTORY_BYTES", 3_000)
    world = World()
    long = "слово " * 2_000
    world.model.then(says("Зрозуміла."))
    world.say(long)
    assert long in "\n".join(texts_of(world.model.sent[-1]))
    assert len(json.dumps(world.stored_history(), ensure_ascii=False).encode()) <= lead.HISTORY_BYTES
    world.model.then(says("Добре."))
    world.say("Дякую")
    assert well_formed(world.last_sent())


def test_I4_history_survives_a_new_conversation_store_read() -> None:
    world = World()
    world.model.then(calls(call("case_create", {"name": "До ремонту"})), says("Створила."))
    world.say("Створи папку до ремонту")
    world.model.then(says("Так."))
    world.say("Добре")
    assert well_formed(world.last_sent())
    assert names_called(world.last_sent()) == ["case_create"]


# --- Seam 4: another phrase drops the plan; J-5 S6 «ні» -----------------------------------------------------


def test_seam4_no_under_the_plan_declines_without_the_model() -> None:
    world = World()
    reply = proposed(world, ADD_MEETING)
    asked = len(world.model.sent)
    declined = world.say("ні", plan_question(reply))
    assert declined.text == "Добре, нічого не записую."
    assert declined.plan is None and declined.state == "ideal"
    assert declined.question == reply.question
    assert len(world.model.sent) == asked
    yes = world.say("А, так, записуй", plan_question(declined))
    assert any("Шарлоттою" in row for row in world.google()["calendar"])
    assert "Шарлоттою" in yes.text


def test_seam4_no_then_press_writes_the_plan() -> None:
    world = World()
    reply = proposed(world, ADD_MEETING)
    world.say("ні", plan_question(reply))
    world.press(reply)
    assert any("Шарлоттою" in row for row in world.google()["calendar"])


def test_seam4_no_then_another_phrase_drops_the_plan_and_tells_the_model() -> None:
    world = World()
    reply = proposed(world, ADD_MEETING)
    declined = world.say("ні", plan_question(reply))
    world.model.then(says("Добре."))
    world.say("Що в мене завтра?", plan_question(declined))
    assert "план відхилено" in "\n".join(texts_of(world.last_sent()))
    assert world.plan_state(plan_id_of(reply)) == "dropped"
    assert "не діє" in world.press(reply).text
    assert world.google()["calendar"] == []


def test_seam4_a_plan_older_than_ten_minutes_is_not_written_by_press_or_by_yes() -> None:
    world = World()
    reply = proposed(world, ADD_MEETING)
    world.clock.at = NOW + timedelta(minutes=11)
    assert world.press(reply).text == "Цей план уже не діє."
    world.model.then(says("Добре."))
    world.say("так", plan_question(reply))
    assert world.google()["calendar"] == []


def test_seam4_after_the_press_the_next_phrase_hears_what_was_done() -> None:
    world = World()
    reply = proposed(world, ADD_MEETING)
    world.press(reply)
    world.model.then(says("Добре."))
    world.say("Дякую")
    said = "\n".join(texts_of(world.last_sent()))
    assert "виконано" in said and "нічого не записано" not in said
    assert world.plan_state(plan_id_of(reply)) == "written"


@pytest.mark.parametrize("phrase", ["ні, о 12-й", "так, тільки до 14-ї", "добре"])
def test_seam4_a_phrase_that_is_not_yes_drops_the_live_plan(phrase: str) -> None:
    world = World()
    reply = proposed(world, ADD_MEETING)
    world.model.then(says("Добре."))
    world.say(phrase, plan_question(reply))
    assert world.plan_state(plan_id_of(reply)) == "dropped"
    world.press(reply)
    assert world.google()["calendar"] == []


def test_seam4_yes_under_a_dropped_plan_or_a_plan_of_another_conversation_writes_nothing() -> None:
    world = World()
    other = World(memory=world.memory, store=world.store, model=world.model, clock=world.clock)
    reply = proposed(other, ADD_MEETING)
    world.model.then(says("Добре."))
    world.say("так", plan_question(reply), conversation="c2")
    assert world.google()["calendar"] == []
    world.model.then(says("Добре."))
    world.say("Що там?")
    world.model.then(says("Добре."))
    world.say("так", plan_question(reply))
    assert world.google()["calendar"] == []


# --- Seam 5 / I2: the named plan, once ------------------------------------------------------------------


def test_I2_press_twice_writes_once_and_answers_the_summary() -> None:
    world = World()
    reply = proposed(world, ADD_MEETING)
    first = world.press(reply)
    second = world.press(reply)
    assert len(world.google()["calendar"]) == 1
    assert "Шарлоттою" in second.text and first.text == second.text


def test_I2_plan_a_after_plan_b_is_not_written_and_a_wrong_fingerprint_is_refused() -> None:
    world = World()
    a = proposed(world, ADD_MEETING)
    b = proposed(world, {"changes": [{"op": "task_add", "title": "Хліб"}]}, "Ні, краще задача купити хліб")
    world.press(a)
    assert world.google()["calendar"] == [] and world.google()["tasks"] == []
    assert world.press(b, "0" * 16).text == "Цей план уже не діє."
    assert world.google()["tasks"] == []
    world.press(b)
    assert len(world.google()["tasks"]) == 1 and world.google()["calendar"] == []


def test_I2_a_plan_in_writing_is_not_written_again() -> None:
    world = World()
    reply = proposed(world, ADD_MEETING)
    path = f"{lead.PLANS}/{plan_id_of(reply)}"
    doc = world.store.get(world.session.account_id, path) or {}
    world.store.set(world.session.account_id, path, doc | {"state": "writing"})
    done = world.press(reply)
    assert world.google()["calendar"] == []
    assert "не записано" in done.text.casefold()


# --- Seam 6: the deadline in the middle of a phrase; the same message again ------------------------------


def test_seam6_deadline_after_case_create_keeps_the_pair_once() -> None:
    world = World()

    def late() -> Any:
        world.clock.at = NOW + timedelta(seconds=60)
        return calls(call("case_list"))

    world.model.then(calls(call("case_create", {"name": "До ремонту"})), late)
    with pytest.raises(FAILED):
        world.say("Створи папку до ремонту")
    world.clock.at = NOW + timedelta(minutes=1)
    world.model.then(says("Папка вже є."))
    world.say("Ну що там?")
    sent = world.last_sent()
    assert names_called(sent).count("case_create") == 1
    assert "\n".join(texts_of(sent)).count("Створи папку до ремонту") == 1
    assert well_formed(sent)


def test_seam6_the_same_message_after_success_does_not_call_the_model() -> None:
    world = World()
    world.model.then(says("Привіт!"))
    first = world.say("Привіт", message_id="same")
    asked = len(world.model.sent)
    again = world.say("Привіт", message_id="same")
    assert again == first and len(world.model.sent) == asked


def test_seam6_a_retry_after_case_note_and_the_deadline_keeps_one_note() -> None:
    world = World()

    def late() -> Any:
        world.clock.at = NOW + timedelta(seconds=60)
        raise server_error()

    world.model.then(calls(call("case_note", {"case": "Шмідт", "text": "алергія на пеніцилін"})), late)
    with pytest.raises(FAILED):
        world.say("Запиши до Шмідт: алергія на пеніцилін", message_id="m-note")
    world.clock.at = NOW + timedelta(seconds=1)
    world.model.then(says("Записала."))
    reply = world.say("Запиши до Шмідт: алергія на пеніцилін", message_id="m-note")
    assert reply.text == "Записала."
    notes = [d for _, d in world.store.list(world.session.account_id, "materials") if d["kind"] == "note"]
    assert len(notes) == 1
    sent = world.last_sent()
    assert names_called(sent) == ["case_note"]
    assert "(фраза не вдалася)" not in "\n".join(texts_of(sent))
    assert "\n".join(texts_of(sent)).count("алергія на пеніцилін") == 1
    assert well_formed(sent)


def test_seam6_a_retry_after_a_proposal_and_the_deadline_carries_the_same_plan() -> None:
    world = World()

    def late() -> Any:
        world.clock.at = NOW + timedelta(seconds=60)
        raise server_error()

    world.model.then(calls(call("propose_changes", ADD_MEETING)), late)
    with pytest.raises(FAILED):
        world.say("Додай зустріч з Шарлоттою в неділю об 11-й", message_id="m-plan")
    world.clock.at = NOW + timedelta(seconds=1)
    world.model.then(says("Записати?"))
    reply = world.say("Додай зустріч з Шарлоттою в неділю об 11-й", message_id="m-plan")
    assert reply.plan is not None
    plan_id = reply.plan.plan_id
    assert world.plan_state(plan_id) == "shown"
    world.press(reply)
    assert any("Шарлоттою" in row for row in world.google()["calendar"])


def test_seam6_server_errors_are_retried_within_the_deadline() -> None:
    world = World()
    world.model.then(server_error(), says("Привіт!"))
    assert world.say("Привіт").text == "Привіт!"


# --- cards: lists and the day plan are cards, not the model's text ----------------------------------------


def test_show_tasks_gives_the_tasks_card() -> None:
    world = World()
    world.task("Купити ліки")
    world.model.then(calls(call("show_tasks")), says("Ось ваші задачі."))
    reply = world.say("Які в мене задачі?")
    assert reply.card is not None and "Купити ліки" in reply.text


def test_show_schedule_gives_the_day_card() -> None:
    world = World()
    world.event("Перукар", "2026-12-05T15:00")
    world.model.then(calls(call("show_schedule", {"from": "2026-12-05", "to": "2026-12-05"})), says("Ось."))
    reply = world.say("Що в мене завтра?")
    assert reply.card is not None and "Перукар" in reply.text


def test_without_a_conversation_the_plan_still_works_by_press() -> None:
    world = World()
    world.model.then(calls(call("propose_changes", ADD_MEETING)), says("Записати?"))
    reply = world.say("Додай зустріч", conversation=None)
    world.press(reply)
    assert any("Шарлоттою" in row for row in world.google()["calendar"])


def test_conversation_document_lives_under_the_lead_collection() -> None:
    world = World()
    world.model.then(says("Привіт!"))
    world.say("Привіт")
    assert world.store.get(world.session.account_id, f"{lead.LEAD}/{CONVERSATION}") is not None


def test_I1_yes_without_reply_to_under_a_live_plan_writes_nothing_and_drops_it() -> None:
    world = World()
    reply = proposed(world, ADD_MEETING)
    world.model.then(says("Добре."))
    world.say("так")
    assert world.google()["calendar"] == []
    assert world.plan_state(plan_id_of(reply)) == "dropped"


def test_I3_a_plan_left_in_writing_after_its_event_was_written_says_it_is_there() -> None:
    world = World()
    reply = proposed(world, ADD_MEETING)
    world.press(reply)
    path = f"{lead.PLANS}/{plan_id_of(reply)}"
    doc = world.store.get(world.session.account_id, path) or {}
    doc.pop("ids", None)
    world.store.set(world.session.account_id, path, doc | {"state": "writing"})
    again = world.press(reply)
    assert "Шарлоттою" in again.text and "не записано" not in again.text
    assert len(world.google()["calendar"]) == 1


def test_the_plan_line_names_the_event_start_and_end_and_the_plan_carries_its_lines() -> None:
    world = World()
    changes = {
        "changes": [
            {
                "op": "calendar_add",
                "title": "Шарлотта",
                "start": "2026-12-06T11:00",
                "end": "2026-12-06T14:00",
            }
        ]
    }
    reply = proposed(world, changes)
    assert "11:00–14:00" in reply.text
    assert reply.plan is not None and reply.plan.items == [
        {"line": "Подія «Шарлотта» — неділя, 6 грудня, 11:00–14:00"}
    ]
    one_hour = proposed(world, ADD_MEETING)
    assert "11:00–12:00" in one_hour.text
