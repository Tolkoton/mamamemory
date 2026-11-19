"""Disputed contract tests of the slice task-names: each one fixes the reading taken of a question to the
contract `.engine/slices/task-names.md` and is sealed only after the slice planner answers it.

Written by the slice tester from the sealed contract, without the code.
"""

from mamamemory import matching
from tests.confirm_core_world import DOCTOR_FRI, DOCTOR_TUE, FakeWork, World, asked
from tests.task_names_world import Names, all_four


def test_q1_near_pairs_and_common_starts_only_with_the_words_of_the_title() -> None:
    # Q1: «слово назви» of `near` read as `words(title)`, as `matches` reads the title: a service word of the
    # title («таск») neither pairs with a query word nor gives it a common start.
    assert matching.near("тестові таскови", "Тестовий таск") is False
    assert matching.near("купити таскова", "Купити таск") is False


def test_q2_no_on_the_last_event_after_a_deleted_one_leaves_it_by_name() -> None:
    # Q2: `changed` and «Добре, «T» лишаю.» read as every proposal of `actions`, `calendar_delete` included.
    world = World(FakeWork(events=[DOCTOR_TUE, DOCTOR_FRI]))
    first = asked(world.propose("calendar_delete", "лікар"))
    after = world.must_answer(first, "так")
    assert after.text.startswith("Видалила «Лікар». Видалити подію «Лікар» (")
    last = world.must_answer(asked(after), "ні")
    assert last.text == "Добре, «Лікар» лишаю."
    assert world.google.writes == [("delete_event", "e-1")]


def test_q3_a_name_whose_only_guess_is_found_fully_by_another_name_is_not_in_not_found() -> None:
    # Q3: a name goes to «не знайдені» only when nothing is near it (the Seam's order); its guess, found fully
    # by another name, makes it no missing name — and the element no guess.
    names = Names(all_four())
    reply = names.ask("tasks_delete", "Finanzamt Umsatzsteuermittel", "Finanzamt", "Купити слона")
    assert names.proposed() == ["t-fin"]
    assert reply.text == "Не знайшла «Купити слона». Видалити задачу «Finanzamt Umsatzsteuer, Miete»?"
    assert names.run(reply, "ні") == ["Добре, нічого не змінюю. Не знайшла «Купити слона»."]
