"""Contract tests of the invariants I1 and I3 of the slice row-press, through the whole app (I2 is in
`tests/test_row_press_redraw.py`, on `_redraw`).

Written by the slice tester from the sealed contract `.engine/slices/row-press.md`, without the code.
The inputs are chosen by hand from each «Domain»: every state of the pressed task (open, completed, gone, one
of several with its title), bodies out of the schema, a lawful press after a refused one, and lists of one to
four tasks of one title with and without dues.
"""

from datetime import date
from typing import Any

from tests.row_press_world import PRESS_FAILED, SHOWN, Google, PressApp, question_id, task

DOCTOR = "Лікар"


def doctors(*dues: date | None) -> Google:
    """Open tasks: «Купити мило» first, then one «Лікар» per due, ids d-1, d-2, … in list order."""
    return Google(
        open=[task("t-soap", "Купити мило")] + [task(f"d-{n}", DOCTOR, due) for n, due in enumerate(dues, 1)]
    )


def test_I1_a_row_press_never_changes_google_only_yes_on_its_question_does() -> None:
    nov24, nov27 = date(2026, 11, 24), date(2026, 11, 27)
    lawful: list[tuple[Google, str, str, str]] = [
        (doctors(nov24), "d-1", DOCTOR, "delete"),
        (doctors(None), "d-1", DOCTOR, "complete"),
        (doctors(nov24, nov27), "d-2", DOCTOR, "delete"),
        (doctors(None, None), "d-1", DOCTOR, "complete"),
        (doctors(nov24, nov24, None), "d-2", DOCTOR, "delete"),
    ]
    for google, task_id, title, press in lawful:
        app = PressApp(google)
        body = app.press(task_id, title, press, shown=SHOWN)
        assert google.writes == [], (task_id, press, google.writes)
        assert all(view.changes == [] for view in app.views)
        done = app.answer(question_id(body), "так", shown=SHOWN)
        operation = "delete_task" if press == "delete" else "complete_task"
        assert [(op, i) for op, i, _ in google.writes] == [(operation, task_id)], (done, google.writes)

    elsewhere = Google(
        open=[task("t-soap", "Купити мило")], elsewhere={"t-done": "completed", "t-gone": "gone"}
    )
    app = PressApp(elsewhere)
    for task_id in ("t-done", "t-gone"):
        for press in ("delete", "complete"):
            body = app.press(task_id, DOCTOR, press, shown=SHOWN)
            assert body.get("question") is None, body
    assert elsewhere.writes == []

    refused: list[dict[str, Any]] = [
        {"task_id": "..", "title": DOCTOR, "press": "delete"},
        {"task_id": ".", "title": DOCTOR, "press": "complete"},
        {"task_id": "", "title": DOCTOR, "press": "delete"},
        {"task_id": "d-1", "title": DOCTOR, "press": "edit"},
        {"task_id": "d-1", "title": ["Лікар"], "press": "delete"},
        {"task_id": "d-1" + "x" * 300, "title": DOCTOR, "press": "complete"},
    ]
    google = doctors(nov24)
    app = PressApp(google)
    for bad in refused:
        assert app.post("/api/task/press", bad)["text"] == PRESS_FAILED, bad
    assert google.writes == []
    body = app.press("d-1", DOCTOR, "delete", shown=SHOWN)
    assert google.writes == [], "a lawful press after refused ones wrote"
    app.answer(question_id(body), "ні", shown=SHOWN)
    assert google.writes == [], "«ні» on the press's question wrote"


def test_I3_the_question_and_the_write_after_a_press_are_of_the_rows_id_only() -> None:
    nov24, nov27, dec1 = date(2026, 11, 24), date(2026, 11, 27), date(2026, 12, 1)
    lists: list[tuple[date | None, ...]] = [
        (nov24,),
        (None,),
        (nov24, nov27),
        (None, None),
        (nov24, None),
        (nov24, nov27, dec1),
        (None, None, None),
        (nov24, nov24, nov24, nov24),
    ]
    for dues in lists:
        for n in range(1, len(dues) + 1):
            for press in ("delete", "complete"):
                google = doctors(*dues)
                app = PressApp(google)
                body = app.press(f"d-{n}", DOCTOR, press, shown=SHOWN)
                done = app.answer(question_id(body), "так", shown=SHOWN)
                operation = "delete_task" if press == "delete" else "complete_task"
                assert [(op, i) for op, i, _ in google.writes] == [(operation, f"d-{n}")], (
                    dues,
                    n,
                    press,
                    done,
                )
                assert google.ids() == ["t-soap"] + [f"d-{k}" for k in range(1, len(dues) + 1) if k != n]
                assert google.queries == [], "the target was looked for by its title"
