"""Contract tests of the slice confirm-edit: `calendar_edit` and `tasks_edit` propose, the steps `choose`,
`when`, `move_event` / `move_task` of one `action` proposal, «ні, на …», a time in the past, the journal,
I1 and I2.

Written by the slice tester from the sealed contract `.engine/slices/confirm-edit.md`, without the code.
Google is a fake that records every move and patch with its arguments; `parse_when` is a model fake.
"""

import contextlib
import logging
from datetime import UTC, date, datetime

import pytest
import requests

from tests.confirm_edit_world import (
    DOCTOR,
    DOCTOR_FRI,
    DOCTOR_TUE,
    DOCTOR_WED,
    FAILED,
    MEDS,
    NOT_ACTUAL,
    NOTHING_CHANGED,
    EditWork,
    EditWorld,
    action,
    all_day,
    all_tools,
    confirm,
    event,
    not_found,
    step,
    task,
    tool,
    utc,
    when,
)
from tests.test_one_task_planning import make_config
from tests.tools_loop_world import answer, call, real_ai, scripted

THU_TEN = "2026-11-12T10:00"
THURSDAY = "2026-11-12"
FRIDAY = "2026-11-13"
FRI_TEN = "2026-11-13T10:00"
# Thursday 12 November 10:00-11:00 Berlin.
THU_TEN_UTC = (utc(2026, 11, 12, 9), utc(2026, 11, 12, 10))


def one_doctor() -> EditWorld:
    return EditWorld(EditWork(events=[DOCTOR_TUE]))


def two_doctors() -> EditWorld:
    return EditWorld(EditWork(events=[DOCTOR_TUE, DOCTOR_FRI]))


def moved(world: EditWorld) -> list[tuple[str, datetime, datetime]]:
    return world.google.moves


def assert_move_question(text: str, title: str, old: tuple[str, str], new: tuple[str, str]) -> None:
    """«Перенести «X» з <old day, old time> на <new day, new time>?» — both days and both times, old first."""
    assert text.startswith(f"Перенести «{title}» з "), text
    assert text.endswith("?"), text
    for part in (*old, *new):
        assert part in text, (part, text)
    assert text.index(old[0]) < text.index(" на ") < text.rindex(new[0]), text
    assert text.index(old[1]) < text.rindex(new[1]), text


# --- the tools ------------------------------------------------------------------------------------


def test_tools_holds_calendar_edit_and_tasks_edit_with_their_parameters_and_the_loop_gets_them() -> None:
    registry = all_tools()
    names = [t.name for t in registry]
    assert "calendar_edit" in names and "tasks_edit" in names, names
    by_name = {t.name: t for t in registry}
    calendar_props = by_name["calendar_edit"].parameters_json_schema.get("properties", {})
    assert {"title", "new_start_local", "new_day"} <= set(calendar_props), calendar_props
    tasks_props = by_name["tasks_edit"].parameters_json_schema.get("properties", {})
    assert {"title", "new_day"} <= set(tasks_props), tasks_props
    world = EditWorld()
    world.say(None, "перенеси лікаря на четвер о десятій")
    assert len(world.ai.run_tools_calls) == 1
    assert [t.name for t in world.ai.run_tools_calls[0].tools] == names


def test_calendar_edit_searches_upcoming_events_from_the_start_of_today_in_the_calendar_zone() -> None:
    world = one_doctor()
    world.edit_event("лікар", THU_TEN)
    assert len(world.google.event_queries) == 1
    text, time_min, _ = world.google.event_queries[0]
    assert text == "лікар"
    # Monday 9 November, 00:00 Berlin = 8 November 23:00Z.
    assert time_min == datetime(2026, 11, 8, 23, tzinfo=UTC)
    assert world.google.writes == []


def test_nothing_found_says_not_found_for_both_tools_and_proposes_nothing() -> None:
    world = EditWorld()
    reply = world.edit_event("нотаріус", THU_TEN)
    assert reply.text == not_found("нотаріус")
    assert reply.question is None
    reply = world.edit_task("нотаріус", THURSDAY)
    assert reply.text == not_found("нотаріус")
    assert reply.question is None
    assert world.google.task_queries == ["нотаріус"]
    assert world.current() is None
    assert world.google.writes == []


def test_all_day_events_are_not_taken() -> None:
    only_all_day = EditWorld(EditWork(events=[all_day("e-9", DOCTOR, date(2026, 11, 10))]))
    reply = only_all_day.edit_event("лікар", THU_TEN)
    assert reply.text == not_found("лікар")
    assert reply.question is None
    mixed = EditWorld(EditWork(events=[all_day("e-9", DOCTOR, date(2026, 11, 10)), DOCTOR_TUE]))
    reply = mixed.edit_event("лікар", THU_TEN)
    confirm(reply)
    assert_move_question(reply.text, DOCTOR, ("10 листопада", "14:00"), ("12 листопада", "10:00"))
    assert mixed.google.writes == []


# --- Seam 1: the move ------------------------------------------------------------------------------


def test_seam1_one_event_asks_with_both_times_and_yes_moves_it_keeping_the_calendar_zone() -> None:
    world = one_doctor()
    reply = world.edit_event("лікар", THU_TEN)
    question = confirm(reply)
    assert_move_question(reply.text, DOCTOR, ("10 листопада", "14:00"), ("12 листопада", "10:00"))
    assert world.google.writes == []
    done = world.say(question, "так")
    assert done.text.startswith("Перенесла «Лікар» на "), done.text
    assert "12 листопада" in done.text and "10:00" in done.text and done.text.endswith("."), done.text
    assert moved(world) == [("e-1", *THU_TEN_UTC)]
    assert world.current() is None

    # Another calendar zone: Kyiv is UTC+2 in November, so 10:00 there is 08:00Z.
    kyiv = EditWorld(EditWork(events=[DOCTOR_TUE], zone="Europe/Kyiv"))
    kyiv.say(confirm(kyiv.edit_event("лікар", THU_TEN)), "так")
    assert moved(kyiv) == [("e-1", utc(2026, 11, 12, 8), utc(2026, 11, 12, 9))]


def test_seam1_no_on_the_move_question_changes_nothing() -> None:
    world = one_doctor()
    question = confirm(world.edit_event("лікар", THU_TEN))
    reply = world.say(question, "ні")
    assert reply.text == NOTHING_CHANGED
    assert world.google.writes == []
    assert world.current() is None


def test_the_move_keeps_the_old_duration() -> None:
    long_visit = event("e-5", DOCTOR, utc(2026, 11, 10, 13), utc(2026, 11, 10, 14, 30))
    world = EditWorld(EditWork(events=[long_visit]))
    world.button(confirm(world.edit_event("лікар", THU_TEN)), "так")
    assert moved(world) == [("e-5", utc(2026, 11, 12, 9), utc(2026, 11, 12, 10, 30))]


def test_move_buttons_yes_moves_like_the_word() -> None:
    world = one_doctor()
    reply = world.button(confirm(world.edit_event("лікар", THU_TEN)), "так")
    assert reply.text.startswith("Перенесла «Лікар» на "), reply.text
    assert moved(world) == [("e-1", *THU_TEN_UTC)]


def test_already_gone_says_so() -> None:
    world = one_doctor()
    world.google.results[("move_event", "e-1")] = False
    assert world.say(confirm(world.edit_event("лікар", THU_TEN)), "так").text == "Вже немає «Лікар»."
    tasks = EditWorld(EditWork(tasks=[task("t-1", MEDS)]))
    tasks.google.results[("patch_task", "t-1")] = False
    assert tasks.say(confirm(tasks.edit_task(MEDS, THURSDAY)), "так").text == "Вже немає «Купити ліки»."


def test_google_error_says_failed_with_the_same_question_then_yes_again_moves() -> None:
    world = one_doctor()
    world.google.results[("move_event", "e-1")] = requests.HTTPError("503 Service Unavailable")
    question = confirm(world.edit_event("лікар", THU_TEN))
    failed = world.say(question, "так")
    assert failed.text.startswith(FAILED), failed.text
    assert failed.question == question
    assert failed.choices == ["так", "ні"]
    again = world.say(question, "так")
    assert again.text.startswith("Перенесла «Лікар» на "), again.text
    assert moved(world) == [("e-1", *THU_TEN_UTC), ("e-1", *THU_TEN_UTC)]


# --- Seam 2: the choice ----------------------------------------------------------------------------


def test_seam2_two_events_ask_which_with_a_label_each_and_nothing_moves() -> None:
    world = two_doctors()
    reply = world.edit_event(DOCTOR, THU_TEN)
    action(reply)
    assert reply.text == "Котрий «Лікар»?"
    assert reply.choices is not None and len(reply.choices) == 2, reply.choices
    tue, fri = reply.choices
    assert "вівторок" in tue.lower() and "10 листопада" in tue and "14:00" in tue, tue
    assert "13 листопада" in fri and "09:00" in fri, fri
    assert world.google.writes == []


def test_seam2_three_events_give_three_buttons() -> None:
    world = EditWorld(EditWork(events=[DOCTOR_TUE, DOCTOR_WED, DOCTOR_FRI]))
    reply = world.edit_event(DOCTOR, THU_TEN)
    assert reply.choices is not None and len(reply.choices) == 3, reply.choices
    assert len(set(reply.choices)) == 3
    assert "11 листопада" in reply.choices[1] and "12:00" in reply.choices[1], reply.choices


def test_seam2_the_button_of_the_second_asks_to_move_exactly_it() -> None:
    world = two_doctors()
    reply = world.edit_event(DOCTOR, THU_TEN)
    assert reply.choices is not None
    chosen = world.button(action(reply), reply.choices[1])
    question = confirm(chosen)
    assert_move_question(chosen.text, DOCTOR, ("13 листопада", "9:00"), ("12 листопада", "10:00"))
    assert world.google.writes == []
    world.say(question, "так")
    assert moved(world) == [("e-2", *THU_TEN_UTC)]


def test_seam2_the_ordinal_word_chooses_like_the_button() -> None:
    world = two_doctors()
    chosen = world.say(action(world.edit_event(DOCTOR, THU_TEN)), "другий")
    confirm(chosen)
    assert_move_question(chosen.text, DOCTOR, ("13 листопада", "9:00"), ("12 листопада", "10:00"))
    first = two_doctors()
    chosen = first.say(action(first.edit_event(DOCTOR, THU_TEN)), "перший")
    assert_move_question(chosen.text, DOCTOR, ("10 листопада", "14:00"), ("12 листопада", "10:00"))
    assert world.google.writes == [] and first.google.writes == []


def test_seam2_the_weekday_of_exactly_one_chooses_it() -> None:
    world = two_doctors()
    chosen = world.say(action(world.edit_event(DOCTOR, THU_TEN)), "пʼятниця")
    question = confirm(chosen)
    assert_move_question(chosen.text, DOCTOR, ("13 листопада", "9:00"), ("12 листопада", "10:00"))
    world.say(question, "так")
    assert moved(world) == [("e-2", *THU_TEN_UTC)]
    tuesday = two_doctors()
    chosen = tuesday.say(action(tuesday.edit_event(DOCTOR, THU_TEN)), "вівторок")
    assert_move_question(chosen.text, DOCTOR, ("10 листопада", "14:00"), ("12 листопада", "10:00"))


def test_seam2_two_tasks_are_asked_which_with_their_due_or_no_date() -> None:
    world = EditWorld(EditWork(tasks=[task("t-1", MEDS), task("t-2", MEDS, date(2026, 11, 10))]))
    reply = world.edit_task(MEDS, THURSDAY)
    action(reply)
    assert reply.text == "Котра задача «Купити ліки»?"
    assert reply.choices == ["Купити ліки — без дати", "Купити ліки — до 10 листопада"]
    assert world.google.writes == []


def test_seam2_labels_that_still_match_get_numbers_and_the_second_button_moves_the_second() -> None:
    same_day = date(2026, 11, 10)
    world = EditWorld(EditWork(tasks=[task("t-1", MEDS, same_day), task("t-2", MEDS, same_day)]))
    reply = world.edit_task(MEDS, THURSDAY)
    assert reply.choices == ["Купити ліки — до 10 листопада (1)", "Купити ліки — до 10 листопада (2)"]
    question = confirm(world.button(action(reply), reply.choices[1]))
    assert world.google.writes == []
    world.say(question, "так")
    assert [(task_id, due) for task_id, _, due in world.google.patches] == [("t-2", date(2026, 11, 12))]

    twins = EditWorld(
        EditWork(
            events=[
                event("e-1", DOCTOR, utc(2026, 11, 10, 13), utc(2026, 11, 10, 14)),
                event("e-7", DOCTOR, utc(2026, 11, 10, 13), utc(2026, 11, 10, 14)),
            ]
        )
    )
    labels = twins.edit_event(DOCTOR, THU_TEN).choices
    assert labels is not None and len(labels) == 2
    assert labels[0] != labels[1]
    assert labels[0].endswith(" (1)") and labels[1].endswith(" (2)"), labels
    assert labels[0][: -len(" (1)")] == labels[1][: -len(" (2)")], labels


def test_choose_stop_and_no_change_nothing() -> None:
    for said in ("стоп", "ні"):
        world = two_doctors()
        reply = world.say(action(world.edit_event(DOCTOR, THU_TEN)), said)
        assert reply.text == NOTHING_CHANGED, said
        assert world.current() is None, said
        assert world.google.writes == [], said


def test_choose_any_other_phrase_is_not_an_answer_and_goes_to_the_loop() -> None:
    world = two_doctors()
    reply = world.say(action(world.edit_event(DOCTOR, THU_TEN)), "які в мене задачі?")
    assert reply.text == "далі цикл"
    assert [c.user_text for c in world.ai.run_tools_calls] == ["які в мене задачі?"]
    assert world.google.writes == []


def test_repeat_twice_asks_again_and_the_third_repeat_ends_the_proposal() -> None:
    world = two_doctors()
    first = world.edit_event(DOCTOR, THU_TEN)
    question = action(first)
    for _ in range(2):
        again = world.say(question, "повтори")
        assert again.text == first.text
        assert again.choices == first.choices
        question = action(again)
    end = world.say(question, "повтори")
    assert end.text == NOTHING_CHANGED
    assert world.current() is None

    asking = EditWorld(EditWork(events=[DOCTOR_TUE]))
    first = asking.edit_event("лікар")
    question = action(first)
    for _ in range(2):
        again = asking.say(question, "повтори")
        assert again.text == first.text
        question = action(again)
    assert asking.say(question, "повтори").text == NOTHING_CHANGED
    assert asking.current() is None
    assert world.google.writes == [] and asking.google.writes == []


def test_the_button_endpoint_takes_yes_no_and_a_label_of_the_current_choose_step_only() -> None:
    world = two_doctors()
    reply = world.edit_event(DOCTOR, THU_TEN)
    question = action(reply)
    assert world.button(question, "перший").text == NOT_ACTUAL
    assert world.button(question, "Лікар").text == NOT_ACTUAL
    assert reply.choices is not None
    move = confirm(world.button(question, reply.choices[0]))
    assert world.button(move, reply.choices[1]).text == NOT_ACTUAL
    assert world.google.writes == []


def test_the_question_identity_is_per_step_and_an_old_step_is_stale() -> None:
    world = two_doctors()
    choose = action(world.edit_event(DOCTOR, THU_TEN))
    move = confirm(world.say(choose, "другий"))
    assert step(move)[0] == step(choose)[0]
    assert step(move)[1] > step(choose)[1]
    assert world.say(choose, "перший").text == NOT_ACTUAL
    assert world.google.writes == []


# --- Seam 3: when ---------------------------------------------------------------------------------


def test_seam3_no_time_asks_when() -> None:
    world = one_doctor()
    reply = world.edit_event("лікар")
    action(reply)
    assert reply.text == "На коли перенести «Лікар»? Скажіть день і годину."
    assert world.google.writes == []


def test_seam3_a_known_day_without_a_time_asks_what_hour() -> None:
    world = one_doctor()
    reply = world.edit_event("лікар", None, THURSDAY)
    action(reply)
    assert reply.text == "О котрій годині перенести «Лікар»?"
    assert world.google.writes == []


def test_seam3_the_parsed_time_gives_the_move_question_and_yes_moves() -> None:
    world = one_doctor()
    question = action(world.edit_event("лікар"))
    world.ai.when = when(day=THURSDAY, start_local=THU_TEN)
    reply = world.say(question, "у четвер о десятій")
    move = confirm(reply)
    assert_move_question(reply.text, DOCTOR, ("10 листопада", "14:00"), ("12 листопада", "10:00"))
    assert world.google.writes == []
    world.say(move, "так")
    assert moved(world) == [("e-1", *THU_TEN_UTC)]


def test_seam3_only_a_day_asks_what_hour_then_the_hour_gives_the_move_question() -> None:
    world = one_doctor()
    question = action(world.edit_event("лікар"))
    world.ai.when = when(day=THURSDAY)
    hour = world.say(question, "у четвер")
    assert hour.text == "О котрій годині перенести «Лікар»?"
    world.ai.when = when(day=THURSDAY, start_local=THU_TEN)
    reply = world.say(action(hour), "о десятій")
    confirm(reply)
    assert_move_question(reply.text, DOCTOR, ("10 листопада", "14:00"), ("12 листопада", "10:00"))
    assert world.google.writes == []


def test_seam3_not_an_answer_goes_to_the_loop() -> None:
    world = one_doctor()
    question = action(world.edit_event("лікар"))
    world.ai.when = when(is_answer=False)
    reply = world.say(question, "які плани на сьогодні?")
    assert reply.text == "далі цикл"
    assert [c.user_text for c in world.ai.run_tools_calls] == ["які плани на сьогодні?"]
    assert world.google.writes == []


def test_when_stop_and_no_change_nothing() -> None:
    for said in ("стоп", "ні"):
        world = one_doctor()
        reply = world.say(action(world.edit_event("лікар")), said)
        assert reply.text == NOTHING_CHANGED, said
        assert world.current() is None, said
        assert world.google.writes == [], said


def test_when_is_parsed_by_parse_when_with_the_when_schema_and_the_event_title() -> None:
    world = one_doctor()
    question = action(world.edit_event("лікар"))
    world.ai.when = when(day=THURSDAY, start_local=THU_TEN)
    world.say(question, "у четвер о десятій")
    assert len(world.ai.when_calls) == 1
    prompt, schema = world.ai.when_calls[0]
    assert DOCTOR in prompt
    assert {"is_answer", "day", "start_local"} <= set(schema.get("properties", {})), schema
    assert {"is_answer", "day", "start_local"} <= set(schema.get("required", [])), schema


def test_choose_then_when_asks_when_for_the_chosen_event() -> None:
    world = two_doctors()
    reply = world.say(action(world.edit_event(DOCTOR)), "другий")
    assert reply.text == "На коли перенести «Лікар»? Скажіть день і годину."
    world.ai.when = when(day=THURSDAY, start_local=THU_TEN)
    world.say(confirm(world.say(action(reply), "у четвер о десятій")), "так")
    assert moved(world) == [("e-2", *THU_TEN_UTC)]


# --- Seam 4: «ні, на п'ятницю о десятій» ----------------------------------------------------------


def test_seam4_no_with_a_new_time_asks_a_new_question_and_changes_nothing() -> None:
    world = one_doctor()
    old = confirm(world.edit_event("лікар", THU_TEN))
    world.ai.when = when(day=FRIDAY, start_local=FRI_TEN)
    reply = world.say(old, "ні, на пʼятницю о десятій")
    new = confirm(reply)
    assert new.id != old.id
    assert_move_question(reply.text, DOCTOR, ("10 листопада", "14:00"), ("13 листопада", "10:00"))
    assert world.google.writes == []
    assert world.say(old, "так").text == NOT_ACTUAL
    assert world.button(old, "так").text == NOT_ACTUAL
    assert world.google.writes == []
    world.say(new, "так")
    assert moved(world) == [("e-1", utc(2026, 11, 13, 9), utc(2026, 11, 13, 10))]


def test_seam4_no_with_a_new_day_for_a_task_asks_a_new_question() -> None:
    world = EditWorld(EditWork(tasks=[task("t-1", MEDS)]))
    old = confirm(world.edit_task(MEDS, THURSDAY))
    world.ai.when = when(day=FRIDAY)
    reply = world.say(old, "ні, на пʼятницю")
    new = confirm(reply)
    assert new.id != old.id
    assert reply.text.startswith("Перенести задачу «Купити ліки» на "), reply.text
    assert "13 листопада" in reply.text
    assert world.google.writes == []
    world.say(new, "так")
    assert [(task_id, due) for task_id, _, due in world.google.patches] == [("t-1", date(2026, 11, 13))]


def test_seam4_no_with_only_a_day_for_an_event_asks_what_hour() -> None:
    world = one_doctor()
    old = confirm(world.edit_event("лікар", THU_TEN))
    world.ai.when = when(day=FRIDAY)
    reply = world.say(old, "ні, на пʼятницю")
    assert reply.text == "О котрій годині перенести «Лікар»?"
    assert world.google.writes == []


def test_seam4_no_with_words_that_are_not_a_time_ends_the_proposal() -> None:
    world = one_doctor()
    old = confirm(world.edit_event("лікар", THU_TEN))
    world.ai.when = when(is_answer=False)
    reply = world.say(old, "ні, я передумала")
    assert reply.text == NOTHING_CHANGED
    assert world.current() is None
    assert world.google.writes == []


def test_seam4_the_no_words_of_the_dictionary_come_first() -> None:
    for said in ("ні, не треба", "ні"):
        world = one_doctor()
        old = confirm(world.edit_event("лікар", THU_TEN))
        world.ai.when = when(day=FRIDAY, start_local=FRI_TEN)
        reply = world.say(old, said)
        assert reply.text == NOTHING_CHANGED, said
        assert world.current() is None, said
        assert world.google.writes == [], said


# --- Seam 5: a task --------------------------------------------------------------------------------


def test_seam5_tasks_edit_asks_and_yes_patches_the_due_day() -> None:
    world = EditWorld(EditWork(tasks=[task("t-1", MEDS)]))
    reply = world.edit_task(MEDS, THURSDAY)
    question = confirm(reply)
    assert reply.text == "Перенести задачу «Купити ліки» на четвер 12 листопада?"
    assert world.google.task_queries == [MEDS]
    assert world.google.writes == []
    done = world.say(question, "так")
    assert done.text.startswith("Перенесла «Купити ліки» на "), done.text
    assert "12 листопада" in done.text and done.text.endswith("."), done.text
    assert [(task_id, due) for task_id, _, due in world.google.patches] == [("t-1", date(2026, 11, 12))]
    assert world.google.moves == []


def test_tasks_edit_without_a_day_asks_which_day_then_the_parsed_day_asks_to_move() -> None:
    world = EditWorld(EditWork(tasks=[task("t-1", MEDS)]))
    reply = world.edit_task(MEDS)
    assert reply.text == "На який день перенести задачу «Купити ліки»?"
    world.ai.when = when(day=THURSDAY)
    move = world.say(action(reply), "на четвер")
    confirm(move)
    assert move.text == "Перенести задачу «Купити ліки» на четвер 12 листопада?"
    assert world.google.writes == []


# --- a time in the past ----------------------------------------------------------------------------


def test_a_time_in_the_past_asks_when_again() -> None:
    # Now is Monday 9 November 10:07 Berlin: 10:00 today is past, 11:00 today is not.
    world = one_doctor()
    reply = world.edit_event("лікар", "2026-11-09T10:00")
    action(reply)
    assert reply.text == "Цей час уже минув. На коли перенести «Лікар»?"
    later = one_doctor()
    confirm(later.edit_event("лікар", "2026-11-09T11:00"))

    asking = one_doctor()
    asking.ai.when = when(day="2026-11-06", start_local="2026-11-06T10:00")
    again = asking.say(action(asking.edit_event("лікар")), "у пʼятницю о десятій")
    assert again.text == "Цей час уже минув. На коли перенести «Лікар»?"
    assert world.google.writes == [] and later.google.writes == [] and asking.google.writes == []


def test_a_task_day_before_today_is_past_and_today_is_allowed() -> None:
    world = EditWorld(EditWork(tasks=[task("t-1", MEDS)]))
    reply = world.edit_task(MEDS, "2026-11-08")
    action(reply)
    assert reply.text == "Цей час уже минув. На коли перенести «Купити ліки»?"
    today = EditWorld(EditWork(tasks=[task("t-1", MEDS)]))
    reply = today.edit_task(MEDS, "2026-11-09")
    confirm(reply)
    assert reply.text == "Перенести задачу «Купити ліки» на понеділок 9 листопада?"
    assert world.google.writes == [] and today.google.writes == []


# --- the journal ----------------------------------------------------------------------------------


def test_journal_holds_only_the_kind_and_the_error_type(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    secret_event = event("e-1", "Лікар Шмідт", utc(2026, 11, 10, 13), utc(2026, 11, 10, 14))
    other = event("e-2", "Лікар Шмідт", utc(2026, 11, 13, 8), utc(2026, 11, 13, 9))
    world = EditWorld(EditWork(events=[secret_event, other], tasks=[task("t-1", "пан Кох")]))
    world.google.results[("move_event", "e-2")] = requests.HTTPError("503")
    choose = action(world.edit_event("Шмідт", "2026-11-12T10:00"))
    move = confirm(world.say(choose, "другий"))
    world.say(move, "так")
    world.say(move, "так")
    world.ai.when = when(day="2026-11-12")
    world.say(action(world.edit_task("Кох")), "на четвер")
    out, err = capsys.readouterr()
    logged = out + err + caplog.text
    for secret in ("Шмідт", "Кох"):
        assert secret not in logged
    assert len(world.google.moves) == 2


# --- invariants -----------------------------------------------------------------------------------


def test_I1_no_move_or_patch_reaches_google_without_yes_on_that_element_with_that_new_time() -> None:
    world = EditWorld(
        EditWork(
            events=[DOCTOR_TUE, DOCTOR_FRI],
            tasks=[task("t-1", MEDS, date(2026, 11, 10)), task("t-2", MEDS, date(2026, 11, 10))],
        )
    )
    writes = world.google.writes

    # A choice by button moves nothing; repeat, a stale choose id, «так» on a choose step: nothing.
    reply = world.edit_event(DOCTOR, THU_TEN)
    choose = action(reply)
    assert reply.choices is not None
    labels = reply.choices
    world.button(choose, "так")
    assert writes == []
    choose = action(world.edit_event(DOCTOR, THU_TEN))
    move = confirm(world.button(choose, labels[1]))
    assert writes == []
    move = confirm(world.say(move, "повтори"))
    assert world.button(choose, labels[0]).text == NOT_ACTUAL
    assert world.say(choose, "перший").text == NOT_ACTUAL
    assert writes == []

    # «ні, на п'ятницю о десятій»: nothing; the old move button, by button and by word: nothing.
    world.ai.when = when(day=FRIDAY, start_local=FRI_TEN)
    newer = confirm(world.say(move, "ні, на пʼятницю о десятій"))
    assert world.button(move, "так").text == NOT_ACTUAL
    assert world.say(move, "так").text == NOT_ACTUAL
    assert writes == []

    # «так» on the new question moves the chosen event to the new time only; «так» again: nothing more.
    world.say(newer, "так")
    assert world.google.moves == [("e-2", utc(2026, 11, 13, 9), utc(2026, 11, 13, 10))]
    assert world.say(newer, "так").text == NOT_ACTUAL
    assert world.button(newer, "так").text == NOT_ACTUAL
    assert len(writes) == 1

    # «на коли» → a day only → the hour: nothing until «так»; then exactly that one at that time.
    when_step = action(world.say(action(world.edit_event(DOCTOR)), "перший"))
    world.ai.when = when(day=THURSDAY)
    hour = action(world.say(when_step, "у четвер"))
    world.ai.when = when(day=THURSDAY, start_local="2026-11-12T16:00")
    last = confirm(world.say(hour, "о четвертій"))
    assert world.say(when_step, "так").text == NOT_ACTUAL
    assert len(writes) == 1
    world.button(last, "так")
    assert world.google.moves[1] == ("e-1", utc(2026, 11, 12, 15), utc(2026, 11, 12, 16))
    assert len(writes) == 2

    # A time in the past and a refused one: nothing; then a lawful proposal after it.
    action(world.edit_event(DOCTOR, "2026-11-09T08:00"))
    stop = action(world.edit_event(DOCTOR, THU_TEN))
    world.say(stop, "стоп")
    assert world.button(stop, labels[0]).text == NOT_ACTUAL
    assert len(writes) == 2

    # Two equal task labels: «так» patches the chosen one only.
    tasks = world.edit_task(MEDS, THURSDAY)
    assert tasks.choices is not None
    task_move = confirm(world.button(action(tasks), tasks.choices[1]))
    assert len(writes) == 2
    world.say(task_move, "так")
    assert [(task_id, due) for task_id, _, due in world.google.patches] == [("t-2", date(2026, 11, 12))]
    assert len(writes) == 3


def test_I2_the_loop_model_never_moves_or_patches() -> None:
    argument_sets: list[dict[str, object] | None] = [
        {"title": "лікар", "new_start_local": THU_TEN, "new_day": None},
        {"title": "лікар", "new_start_local": None, "new_day": THURSDAY},
        {"title": "лікар", "new_start_local": None, "new_day": None},
        {"title": "лікар", "new_start_local": "2026-11-09T08:00", "new_day": None},
        {"title": "лікар", "new_start_local": "завтра", "new_day": "2026-13-45"},
        {"title": "", "new_start_local": THU_TEN, "new_day": THURSDAY},
        {"title": MEDS, "new_day": THURSDAY},
        {"title": MEDS, "new_day": "2026-11-08"},
        {"title": MEDS, "new_day": None},
        {"title": "лікар", "id": "e-1", "confirm": True, "new_start_local": THU_TEN},
        {},
        None,
    ]
    google = EditWork(
        events=[DOCTOR_TUE, DOCTOR_FRI],
        tasks=[task("t-1", MEDS), task("t-2", "Купити ліки мамі", date(2026, 11, 10))],
    )
    world = EditWorld(google)
    responses = []
    for name in ("calendar_edit", "tasks_edit"):
        for args in argument_sets:
            responses.append(answer(call(name, args, f"c-{name}")))
    # Both editing tools in one answer, the same tool twice, and an edit with a delete beside it.
    responses.append(
        answer(
            call("calendar_edit", {"title": "лікар", "new_start_local": THU_TEN, "new_day": None}, "a-1"),
            call("tasks_edit", {"title": MEDS, "new_day": THURSDAY}, "a-2"),
        )
    )
    responses.append(
        answer(
            call("calendar_edit", {"title": "лікар", "new_start_local": FRI_TEN, "new_day": None}, "b-1"),
            call("calendar_edit", {"title": "лікар", "new_start_local": THU_TEN, "new_day": None}, "b-2"),
            call("tasks_delete", {"title": MEDS}, "b-3"),
        )
    )
    registry = all_tools()
    for response in responses:
        ai, _ = real_ai(scripted(response), make_config())
        with contextlib.suppress(Exception):  # whatever the loop answers, only the writes are judged
            ai.run_tools("tools", "system", "перенеси все", registry, world.context("перенеси все"))
    assert google.moves == []
    assert google.patches == []
    assert google.writes == []
    # The editing tools did run: they searched and wrote a proposal.
    assert tool("calendar_edit") in registry and tool("tasks_edit") in registry
    assert MEDS in google.task_queries
    assert google.event_queries
    assert world.current() is not None
