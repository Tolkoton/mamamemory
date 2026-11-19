"""Disputed contract tests of the slice confirm-core: each fixes the reading taken of one question to the
contract (Q1–Q3) and is sealed only after the slice planner's answer.

Written by the slice tester from the sealed contract `.engine/slices/confirm-core.md`, without the code.
"""

from datetime import UTC, datetime, timedelta

from tests.confirm_core_world import DOCTOR_FRI, DOCTOR_TUE, FakeWork, World, asked, task


def test_q1_event_question_names_the_weekday_and_the_time_in_the_calendar_zone() -> None:
    one = World(FakeWork(events=[DOCTOR_TUE]))
    assert one.propose("calendar_delete", "лікар").text == "Видалити подію «Лікар» (вівторок, 14:00)?"
    two = World(FakeWork(events=[DOCTOR_TUE, DOCTOR_FRI]))
    assert two.propose("calendar_delete", "лікар").text == "Видалити подію «Лікар» (вівторок, 14:00) (1 з 2)?"


def test_q2_calendar_delete_searches_365_days_from_the_start_of_today() -> None:
    world = World(FakeWork(events=[DOCTOR_TUE]))
    world.propose("calendar_delete", "лікар")
    _, time_min, time_max = world.google.event_queries[0]
    start = datetime(2026, 11, 8, 23, tzinfo=UTC)
    assert time_min == start
    assert time_max == start + timedelta(days=365)


def test_q3_punctuation_inside_the_phrase_is_dropped_too() -> None:
    for said in ("Так, видали!", "так, видали"):
        world = World(FakeWork(tasks=[task("t-1", "aSXSA")]))
        question = asked(world.propose("tasks_delete", "aSXSA"))
        reply = world.must_answer(question, said)
        assert reply.text == "Видалила «aSXSA».", said
        assert world.google.writes == [("delete_task", "t-1")], said
