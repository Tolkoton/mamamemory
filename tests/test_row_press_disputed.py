"""Disputed tests of the slice row-press: each takes one reading of a question to the contract and is sealed
after the slice planner answers it.

Written by the slice tester from the sealed contract `.engine/slices/row-press.md`, without the code.

Q1 — «тіло не за схемою (`task_id` не непорожній рядок до 256 символів …, `title` не рядок до 1024)»: is a
`task_id` of exactly 256 characters, and a `title` of exactly 1024, inside the schema? Reading taken: «до N»
is inclusive — both are lawful bodies and reach Google (257 and 1025 are refused under either reading, in
the undisputed tests).

Q2 — «терміни задач цієї назви різні — "до <д> <місяця>" чи "без терміну"; однакові … — місце в списку»: with
three open tasks of one title whose dues are A, A and B, which `when` does each get? Reading taken: the
pressed task's own due is compared with the dues of the other tasks of its title — a due no other has gives
the due («до B»), a due shared with another gives the place among all open tasks of that title in list
order («перша в списку», «друга в списку»).
"""

from datetime import date

from mamamemory import actions
from mamamemory.integrations.store import InMemoryStore
from tests.row_press_world import (
    NOW,
    PRESS_FAILED,
    Google,
    PressApp,
    Work,
    new,
    question_id,
    session,
    task,
    work,
)

DOCTOR = "Лікар"


def test_q1_a_task_id_of_256_and_a_title_of_1024_characters_are_lawful() -> None:
    long_id = "a" * 256
    google = Google(open=[task(long_id, DOCTOR)])
    app = PressApp(google)
    body = app.press(long_id, DOCTOR, "delete")
    assert body["text"] == "Видалити задачу «Лікар»?", body
    question_id(body)

    title = "м" * 1024
    google = Google(open=[task("t-1", DOCTOR)], elsewhere={"t-9": "gone"})
    app = PressApp(google)
    assert app.press("t-9", title, "complete")["text"] == f"Вже немає «{title}».", "title of 1024 refused"
    assert app.press("t-1", title, "delete")["text"] != PRESS_FAILED


def test_q2_with_dues_a_a_b_the_unique_due_says_the_due_and_the_shared_ones_say_the_place() -> None:
    google = Google(
        open=[
            task("d-1", DOCTOR, date(2026, 11, 24)),
            task("d-2", DOCTOR, date(2026, 11, 24)),
            task("d-3", DOCTOR, date(2026, 11, 27)),
        ]
    )
    expected = {
        "d-1": "Видалити задачу «Лікар» (перша в списку)?",
        "d-2": "Видалити задачу «Лікар» (друга в списку)?",
        "d-3": "Видалити задачу «Лікар» (до 27 листопада)?",
    }
    for task_id, text in expected.items():
        asked = new(actions, "press")(
            session(), task_id, DOCTOR, "delete", store=InMemoryStore(), calendar=work(Work(google)), now=NOW
        )
        assert asked.text == text, task_id
