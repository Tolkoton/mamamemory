"""Feedback 011 (J-3 v3 S12, S14): every question about a new folder has a button way out, and «ні»
under «Створити справу «X»?» creates nothing in one press (owner 2026-12-04: «Кнопку ні треба
доробити.» … «має бути ще можливість не додавати справу.»).

`POST /api/case/answer {material_id, answer}` without the routing model:
- J-3 S12 «Створити справу «X»?» — «ні»: the material stays without a case, no case is made, no
  second question, and the question does not come back when the app is opened again;
- J-3 S14 «У яку справу покласти?» — «не треба»: the same.
"""

from typing import Any

import pytest

from mamamemory import cases
from tests.note_to_case_world import ask
from tests.test_note_to_case_http import NOTE, SCHMIDT, NotesApp, with_case


def answer(app: NotesApp, material_id: Any, word: Any) -> dict[str, Any]:
    resp = app.client.post("/api/case/answer", json={"material_id": material_id, "answer": word})
    assert resp.status_code == 200, resp.text
    out: dict[str, Any] = resp.json()
    return out


def asked_new_case() -> NotesApp:
    app = with_case()
    app.ai.new_case(SCHMIDT)
    first = app.message(NOTE, "msg-1")
    assert first["text"] == ask(SCHMIDT)
    app.ai.calls.clear()
    return app


def at_create(app: NotesApp) -> None:
    """J-3 S12: the question as the note left it."""


def at_which(app: NotesApp) -> None:
    """J-3 S14: «У яку справу покласти?» (the spoken «ні», sealed by case-questions)."""
    cases.decline_case(app.session, "msg-1", store=app.store)


@pytest.mark.parametrize(
    ("state", "word"),
    [
        pytest.param(at_create, "ні", id="J-3 S12 ні"),
        pytest.param(at_which, "не треба", id="J-3 S14 не треба"),
    ],
)
def test_the_button_leaves_the_material_without_a_case_in_one_press(state: Any, word: str) -> None:
    app = asked_new_case()
    state(app)
    before = [c.name for c in cases.catalogue(app.session, app.store)]
    out = answer(app, "msg-1", word)
    assert out["text"] == cases.LEFT_WITHOUT_CASE
    assert out.get("question") is None
    assert "route" not in app.ai.calls, app.ai.calls
    kept = [m for m in app.materials() if m.material_id == "msg-1"]
    assert len(kept) == 1 and kept[0].state == "unplaced"
    assert [c.name for c in cases.catalogue(app.session, app.store)] == before
    assert cases.open_questions(app.session, app.store) == []  # reopening the app asks nothing


def test_a_second_press_or_a_bad_body_is_not_actual_and_changes_nothing() -> None:
    app = asked_new_case()
    for material_id, word in [("msg-1", "так"), ("msg-1", None), (None, "ні"), ("a/b", "ні"), ("nope", "ні")]:
        assert answer(app, material_id, word)["text"] == cases.NOT_ACTUAL
    assert [m.state for m in app.materials() if m.material_id == "msg-1"] == ["pending"]
    answer(app, "msg-1", "ні")
    assert answer(app, "msg-1", "ні")["text"] == cases.NOT_ACTUAL
