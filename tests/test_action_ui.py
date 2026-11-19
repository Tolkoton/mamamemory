"""Contract tests of the slice action-ui on the server side: the capture of a proposal by `actions.answer`
(Seam 1), the conditional final write, I1 and I2.

Written by the slice tester from the sealed contract `.engine/slices/action-ui.md` («Seam (contract)»,
«Hardest seams», «Invariants», «Exit criterion»), without the code. Concurrency is simulated the way Seam 1
names: a rival answer to the same `action_id` runs while the first answer's Google write is in flight.
"""

from datetime import timedelta

import pytest
import requests

from mamamemory.replies import Question, Reply
from tests.action_ui_world import Abandoned, AbandoningStore, RivalWork, answer_at, say
from tests.confirm_core_world import (
    DOCTOR_TUE,
    FAILED,
    NOT_ACTUAL,
    NOTHING_CHANGED,
    NOW,
    World,
    asked,
    element,
    task,
)
from tests.confirm_edit_world import EditWorld, confirm
from tests.test_confirm_edit import THU_TEN, THU_TEN_UTC

ASXSA = "aSXSA"
MEDS = "Купити ліки"


def one_task(title: str = ASXSA) -> World:
    return World(RivalWork(tasks=[task("t-1", title)]))


def three_tests() -> World:
    return World(RivalWork(tasks=[task("t-1", "тест 1"), task("t-2", "тест 2"), task("t-3", "тест 3")]))


def rival_of(world: World, key: tuple[str, str], question: Question, *said: str) -> list[Reply]:
    """While Google writes `key`, each of `said` answers `question` (by `actions.answer`); their replies."""
    assert isinstance(world.google, RivalWork)
    replies: list[Reply] = []

    def run() -> None:
        for text in said:
            replies.append(world.must_answer(question, text))

    world.google.during[key] = run
    return replies


def texts(replies: list[Reply]) -> list[str]:
    return [reply.text for reply in replies]


# --- Seam 1: concurrent answers ---------------------------------------------------------------------


def test_seam1_a_second_yes_during_the_first_is_not_actual_and_google_runs_once() -> None:
    world = one_task()
    question = asked(world.propose("tasks_delete", ASXSA))
    rivals = rival_of(world, ("delete_task", "t-1"), question, "так")
    reply = world.must_answer(question, "так")
    assert texts(rivals) == [NOT_ACTUAL]
    assert reply.text == "Видалила «aSXSA»."
    assert world.google.writes == [("delete_task", "t-1")]
    assert world.must_answer(question, "так").text == NOT_ACTUAL
    assert world.google.writes == [("delete_task", "t-1")]


def test_seam1_no_during_yes_on_one_element_is_not_actual_and_the_yes_report_is_true() -> None:
    world = one_task()
    question = asked(world.propose("tasks_delete", ASXSA))
    rivals = rival_of(world, ("delete_task", "t-1"), question, "ні")
    reply = world.must_answer(question, "так")
    assert texts(rivals) == [NOT_ACTUAL]
    assert reply.text == "Видалила «aSXSA»."
    assert world.google.writes == [("delete_task", "t-1")]


def test_seam1_no_during_yes_on_three_asks_element_two_neither_skipped_nor_run() -> None:
    world = three_tests()
    first = asked(world.propose("tasks_delete", "тест"))
    proposal, _ = element(first)
    rivals = rival_of(world, ("delete_task", "t-1"), first, "ні")
    reply = world.must_answer(first, "так")
    assert texts(rivals) == [NOT_ACTUAL]
    assert reply.text == "Видалила «тест 1». Видалити «тест 2» (2 з 3)?"
    second = asked(reply)
    assert second.id == f"{proposal}:1"
    assert world.google.writes == [("delete_task", "t-1")]
    after = world.must_answer(second, "так")
    assert after.text == "Видалила «тест 2». Видалити «тест 3» (3 з 3)?"
    assert world.google.writes == [("delete_task", "t-1"), ("delete_task", "t-2")]


def test_seam1_a_google_failure_releases_busy_and_the_next_yes_runs() -> None:
    world = one_task()
    question = asked(world.propose("tasks_delete", ASXSA))
    world.google.results[("delete_task", "t-1")] = requests.HTTPError("503 Service Unavailable")
    rivals = rival_of(world, ("delete_task", "t-1"), question, "так")
    failed = world.must_answer(question, "так")
    assert texts(rivals) == [NOT_ACTUAL]
    assert failed.text.startswith(FAILED), failed.text
    assert failed.question == question
    again = world.must_answer(question, "так")
    assert again.text == "Видалила «aSXSA»."
    assert world.google.writes == [("delete_task", "t-1"), ("delete_task", "t-1")]


def test_seam1_yes_on_0_then_yes_on_1_both_run_busy_does_not_carry_over() -> None:
    world = three_tests()
    first = asked(world.propose("tasks_delete", "тест"))
    rivals_0 = rival_of(world, ("delete_task", "t-1"), first, "так")
    second = asked(world.must_answer(first, "так"))
    assert texts(rivals_0) == [NOT_ACTUAL]
    rivals_1 = rival_of(world, ("delete_task", "t-2"), second, "так")
    after = world.must_answer(second, "так")
    assert texts(rivals_1) == [NOT_ACTUAL]
    assert after.text == "Видалила «тест 2». Видалити «тест 3» (3 з 3)?"
    assert world.google.writes == [("delete_task", "t-1"), ("delete_task", "t-2")]


def test_seam1_the_same_for_a_move_a_button_and_a_word_during_yes_are_not_actual() -> None:
    world = EditWorld(RivalWork(events=[DOCTOR_TUE]))
    question = confirm(world.edit_event("лікар", THU_TEN))
    rivals: list[Reply] = []

    def run() -> None:
        rivals.append(world.button(question, "так"))
        rivals.append(world.say(question, "ні"))

    assert isinstance(world.google, RivalWork)
    world.google.during[("move_event", "e-1")] = run
    reply = world.say(question, "так")
    assert texts(rivals) == [NOT_ACTUAL, NOT_ACTUAL]
    assert reply.text.startswith("Перенесла «Лікар» на "), reply.text
    assert world.google.moves == [("e-1", *THU_TEN_UTC)]


def test_seam1_a_busy_older_than_120_s_does_not_block() -> None:
    store = AbandoningStore()
    world = World(RivalWork(tasks=[task("t-1", ASXSA)]), store=store)
    question = asked(world.propose("tasks_delete", ASXSA))
    store.abandon()
    with pytest.raises(Abandoned):
        answer_at(world, question, "так", NOW)
    assert world.google.writes == []

    held = answer_at(world, question, "так", NOW + timedelta(seconds=60))
    assert held is not None and held.text == NOT_ACTUAL
    assert world.google.writes == []

    taken = answer_at(world, question, "так", NOW + timedelta(seconds=121))
    assert taken is not None and taken.text == "Видалила «aSXSA»."
    assert world.google.writes == [("delete_task", "t-1")]


def test_seam1_the_final_write_does_not_overwrite_a_new_proposal() -> None:
    world = World(RivalWork(tasks=[task("t-1", ASXSA)], events=[DOCTOR_TUE]))
    old = asked(world.propose("tasks_delete", ASXSA))
    made: list[Question] = []

    def new_proposal() -> None:
        made.append(asked(world.propose("calendar_delete", "лікар")))

    assert isinstance(world.google, RivalWork)
    world.google.during[("delete_task", "t-1")] = new_proposal
    world.answer(old, "так")
    assert world.google.writes == [("delete_task", "t-1")]
    reply = world.must_answer(made[0], "так")
    assert reply.text == "Видалила «Лікар»."
    assert world.google.writes == [("delete_task", "t-1"), ("delete_event", "e-1")]


# --- Invariants ---------------------------------------------------------------------------------------


def test_I1_google_runs_at_most_once_per_action_id_whatever_yes_arrive() -> None:
    # Delete, Google fails: during the failing «так» a «так» (as the button sends it), a word «так» and a «ні»
    # are refused; then «ні», and later «так» by button and by word reach nothing — one call in all.
    failing = one_task()
    question = asked(failing.propose("tasks_delete", ASXSA))
    failing.google.results[("delete_task", "t-1")] = requests.HTTPError("503 Service Unavailable")
    rivals: list[Reply] = []

    def run() -> None:
        rivals.append(failing.must_answer(question, "так"))
        rivals.append(say(failing, question, "так"))
        rivals.append(failing.must_answer(question, "ні"))

    assert isinstance(failing.google, RivalWork)
    failing.google.during[("delete_task", "t-1")] = run
    assert failing.must_answer(question, "так").text.startswith(FAILED)
    assert texts(rivals) == [NOT_ACTUAL, NOT_ACTUAL, NOT_ACTUAL]
    assert failing.must_answer(question, "ні").text == NOTHING_CHANGED
    assert failing.must_answer(question, "так").text == NOT_ACTUAL
    assert say(failing, question, "так").text == NOT_ACTUAL
    assert failing.google.writes == [("delete_task", "t-1")]

    # Delete, Google answers: two «так» while a word «так» runs, two more after it.
    world = one_task()
    deleting = asked(world.propose("tasks_delete", ASXSA))
    during = rival_of(world, ("delete_task", "t-1"), deleting, "так", "так")
    assert say(world, deleting, "так").text == "Видалила «aSXSA»."
    assert texts(during) == [NOT_ACTUAL, NOT_ACTUAL]
    assert world.must_answer(deleting, "так").text == NOT_ACTUAL
    assert say(world, deleting, "так").text == NOT_ACTUAL
    assert world.google.writes == [("delete_task", "t-1")]

    # Complete: two «так» at once.
    completing = one_task(MEDS)
    marked = asked(completing.propose("tasks_complete", MEDS))
    twice = rival_of(completing, ("complete_task", "t-1"), marked, "так")
    assert completing.must_answer(marked, "так").text == "Позначила «Купити ліки» виконаною."
    assert texts(twice) == [NOT_ACTUAL]
    assert completing.google.writes == [("complete_task", "t-1")]

    # Move: a word «так», then the button «так» twice while it runs, then once more after.
    moving = EditWorld(RivalWork(events=[DOCTOR_TUE]))
    move = confirm(moving.edit_event("лікар", THU_TEN))
    buttons: list[Reply] = []

    def press() -> None:
        buttons.append(moving.button(move, "так"))
        buttons.append(moving.button(move, "так"))

    assert isinstance(moving.google, RivalWork)
    moving.google.during[("move_event", "e-1")] = press
    assert moving.say(move, "так").text.startswith("Перенесла «Лікар» на ")
    assert texts(buttons) == [NOT_ACTUAL, NOT_ACTUAL]
    assert moving.button(move, "так").text == NOT_ACTUAL
    assert moving.google.moves == [("e-1", *THU_TEN_UTC)]


def test_I2_no_element_skipped_without_a_question_and_no_report_contradicts_google() -> None:
    # Three to delete. Element 1: «так», while it runs «ні», «повтори» and another phrase — all refused,
    # and the «так» report is true; element 2 is asked.
    world = three_tests()
    first = asked(world.propose("tasks_delete", "тест"))
    proposal, _ = element(first)
    rivals = rival_of(world, ("delete_task", "t-1"), first, "ні", "повтори", "купи хліб")
    reply = world.must_answer(first, "так")
    assert texts(rivals) == [NOT_ACTUAL, NOT_ACTUAL, NOT_ACTUAL]
    assert reply.text == "Видалила «тест 1». Видалити «тест 2» (2 з 3)?"
    second = asked(reply)
    assert second.id == f"{proposal}:1"

    # Element 2: «ні» — nothing deleted, element 3 is asked.
    skipped = world.must_answer(second, "ні")
    assert skipped.text.endswith("Видалити «тест 3» (3 з 3)?"), skipped.text
    third = asked(skipped)
    assert third.id == f"{proposal}:2"
    assert world.google.writes == [("delete_task", "t-1")]

    # Element 3: «так» fails in Google while a «ні» arrives — refused; the failure is reported with the same
    # question; then «ні» keeps «тест 3» — and indeed nothing more was deleted. «тест 1» was deleted
    # earlier in this proposal, so the last answer does not say nothing changed (task-names: «Добре, «T»
    # лишаю.»).
    world.google.results[("delete_task", "t-3")] = requests.HTTPError("503 Service Unavailable")
    late = rival_of(world, ("delete_task", "t-3"), third, "ні")
    failed = world.must_answer(third, "так")
    assert texts(late) == [NOT_ACTUAL]
    assert failed.text.startswith(FAILED), failed.text
    assert failed.question == third
    assert world.must_answer(third, "ні").text == "Добре, «тест 3» лишаю."
    assert world.google.writes == [("delete_task", "t-1"), ("delete_task", "t-3")]

    # A move: «ні, на пʼятницю» and «повтори» while «так» runs — refused; the event is moved once.
    moving = EditWorld(RivalWork(events=[DOCTOR_TUE]))
    move = confirm(moving.edit_event("лікар", THU_TEN))
    others: list[Reply] = []

    def run() -> None:
        others.append(moving.say(move, "ні, на пʼятницю"))
        others.append(moving.say(move, "повтори"))

    assert isinstance(moving.google, RivalWork)
    moving.google.during[("move_event", "e-1")] = run
    moved = moving.say(move, "так")
    assert texts(others) == [NOT_ACTUAL, NOT_ACTUAL]
    assert moved.text.startswith("Перенесла «Лікар» на "), moved.text
    assert moving.google.moves == [("e-1", *THU_TEN_UTC)]
