"""Disputed contract tests of the slice confirm-edit: each fixes the reading of one question to the contract
(Q1-Q6), now answered by the slice planner (2026-11-15): Q2-Q6 with the reading taken, Q1 with the other
reading (the weekday inflected: genitive after «з», accusative after «на»), to which its test is rewritten.

Written by the slice tester from the sealed contract `.engine/slices/confirm-edit.md`, without the code.
"""

from tests.confirm_edit_world import (
    DOCTOR,
    DOCTOR_FRI,
    DOCTOR_TUE,
    NOTHING_CHANGED,
    EditWork,
    EditWorld,
    action,
    confirm,
    event,
    utc,
)

THU_TEN = "2026-11-12T10:00"
FRI_TEN = "2026-11-13T10:00"


def test_q1_the_move_question_names_the_old_day_in_the_genitive_and_the_new_in_the_accusative() -> None:
    # The planner's answer to Q1 (2026-11-15): after «з» the weekday is genitive («з вівторка …»), after «на»
    # accusative («на четвер …», «на пʼятницю …»).
    world = EditWorld(EditWork(events=[DOCTOR_TUE]))
    reply = world.edit_event("лікар", THU_TEN)
    confirm(reply)
    assert reply.text == "Перенести «Лікар» з вівторка 10 листопада, 14:00 на четвер 12 листопада, 10:00?"
    friday = EditWorld(EditWork(events=[DOCTOR_TUE]))
    reply = friday.edit_event("лікар", FRI_TEN)
    confirm(reply)
    assert reply.text == "Перенести «Лікар» з вівторка 10 листопада, 14:00 на пʼятницю 13 листопада, 10:00?"
    assert world.google.writes == [] and friday.google.writes == []


def test_q2_an_event_label_is_weekday_day_month_comma_time_in_lower_case() -> None:
    world = EditWorld(EditWork(events=[DOCTOR_TUE, DOCTOR_FRI]))
    reply = world.edit_event(DOCTOR, THU_TEN)
    assert reply.choices == ["вівторок 10 листопада, 14:00", "пʼятниця 13 листопада, 09:00"]


def test_q3_the_choose_question_names_the_found_title_not_the_said_one() -> None:
    world = EditWorld(EditWork(events=[DOCTOR_TUE, DOCTOR_FRI]))
    reply = world.edit_event("лікар", THU_TEN)
    action(reply)
    assert reply.text == "Котрий «Лікар»?"


def test_q4_the_weekday_with_a_typed_apostrophe_chooses_too() -> None:
    world = EditWorld(EditWork(events=[DOCTOR_TUE, DOCTOR_FRI]))
    chosen = world.say(action(world.edit_event(DOCTOR, THU_TEN)), "п'ятниця")
    confirm(chosen)
    assert "13 листопада" in chosen.text and "9:00" in chosen.text, chosen.text
    assert "10 листопада" not in chosen.text, chosen.text


def test_q5_the_time_said_as_on_the_label_chooses_the_one_at_that_time() -> None:
    world = EditWorld(EditWork(events=[DOCTOR_TUE, DOCTOR_FRI]))
    chosen = world.say(action(world.edit_event(DOCTOR, THU_TEN)), "14:00")
    confirm(chosen)
    assert "10 листопада" in chosen.text and "13 листопада" not in chosen.text, chosen.text


def test_q6_a_weekday_of_two_asks_again_and_counts_toward_the_limit() -> None:
    tue_late = event("e-4", DOCTOR, utc(2026, 11, 10, 15), utc(2026, 11, 10, 16))
    world = EditWorld(EditWork(events=[DOCTOR_TUE, tue_late, DOCTOR_FRI]))
    first = world.edit_event(DOCTOR, THU_TEN)
    question = action(first)
    for _ in range(2):
        again = world.say(question, "вівторок")
        assert again.text == first.text
        assert again.choices == first.choices
        question = action(again)
    assert world.say(question, "вівторок").text == NOTHING_CHANGED
    assert world.current() is None
    assert world.google.writes == []
