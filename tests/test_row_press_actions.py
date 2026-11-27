"""Contract tests of the slice row-press in `actions`: `press` proposes for the task of the row's `id` without
the model and without a write (Seam 1), tells a task that is gone or done elsewhere (Seam 2's answers in
`press`), names the pressed task among others of the same title (Seam 4); «так» after a press runs the
existing path with `due`, and «так» on a task gone in between marks the reply `stale_row`.

Written by the slice tester from the sealed contract `.engine/slices/row-press.md`, without the code.
`NOW` is Friday 20 November 2026, 10:00 Berlin; every text below is written by hand from the contract.
"""

from datetime import date
from typing import Any

from mamamemory import actions
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Question, Reply
from tests.row_press_world import NOW, YES_NO, Google, Work, new, session, task, work

DOCTOR = "Лікар"


def press(google: Google, task_id: str, title: str, kind: str, store: InMemoryStore | None = None) -> Any:
    """`actions.press` over one view of `google`; returns (reply, view, store)."""
    view = Work(google)
    used = store if store is not None else InMemoryStore()
    answered = new(actions, "press")(
        session(), task_id, title, kind, store=used, calendar=work(view), now=NOW
    )
    return answered, view, used


def asked(reply: Reply) -> Question:
    assert reply.question is not None, reply
    assert reply.question.kind == "action", reply.question
    assert reply.choices == YES_NO, reply
    return reply.question


def yes(google: Google, store: InMemoryStore, question: Question) -> tuple[Reply | None, Work]:
    view = Work(google)
    answered = actions.answer(session(), question.id, "так", store=store, calendar=work(view), now=NOW)
    return answered, view


# ------------------------------------------------------------------ an open task


def test_press_on_an_open_task_asks_the_question_of_its_kind() -> None:
    google = Google(open=[task("t-1", "Купити мило"), task("t-2", "Лікар", date(2026, 11, 24))])
    reply, _, _ = press(google, "t-1", "Купити мило", "delete")
    asked(reply)
    assert reply.text == "Видалити задачу «Купити мило»?"
    reply, _, _ = press(google, "t-2", DOCTOR, "complete")
    asked(reply)
    assert reply.text == "Позначити «Лікар» виконаною?"


def test_press_takes_the_title_from_google_not_from_the_body() -> None:
    google = Google(open=[task("t-1", "Купити мило")])
    reply, _, _ = press(google, "t-1", "мило старе", "delete")
    assert reply.text == "Видалити задачу «Купити мило»?"


def test_seam1_press_writes_nothing_and_yes_writes_the_one_task() -> None:
    google = Google(open=[task("t-1", "Купити мило")])
    reply, view, store = press(google, "t-1", "Купити мило", "delete")
    question = asked(reply)
    assert google.writes == []
    assert new(view, "changes") == []
    answered, _ = yes(google, store, question)
    assert answered is not None and answered.text == "Видалила «Купити мило»."
    assert google.writes == [("delete_task", "t-1", {"due": ""})]


def test_press_looks_among_the_open_tasks_and_calls_get_task_only_when_not_found() -> None:
    google = Google(open=[task("t-1", "Купити мило")])
    press(google, "t-1", "Купити мило", "delete")
    assert "list_open_tasks" in google.reads
    assert not [r for r in google.reads if r.startswith("get_task:")], google.reads
    google = Google(open=[task("t-1", "Купити мило")], elsewhere={"t-9": "gone"})
    press(google, "t-9", "Лікар", "delete")
    assert "get_task:t-9" in google.reads, google.reads
    assert google.reads.index("list_open_tasks") < google.reads.index("get_task:t-9"), google.reads


def test_press_does_not_look_for_the_task_by_its_title() -> None:
    google = Google(open=[task("t-1", DOCTOR), task("t-2", DOCTOR)])
    press(google, "t-2", DOCTOR, "delete")
    press(google, "t-1", DOCTOR, "complete")
    assert google.queries == []


# ------------------------------------------------------------------ gone, done elsewhere


def test_press_on_a_task_gone_says_so_with_the_title_of_the_body_and_marks_stale_row() -> None:
    google = Google(open=[task("t-1", "Купити мило")], elsewhere={"t-9": "gone"})
    for kind in ("delete", "complete"):
        reply, view, _ = press(google, "t-9", "Лікар Шмідт", kind)
        assert reply.text == "Вже немає «Лікар Шмідт».", kind
        assert reply.question is None
        assert new(reply, "stale_row") is True
        assert google.writes == []
        assert new(view, "changes") == []


def test_press_on_a_task_completed_elsewhere_says_so_and_marks_stale_row() -> None:
    google = Google(elsewhere={"t-9": "completed"})
    for kind in ("delete", "complete"):
        reply, _, _ = press(google, "t-9", "Лікар", kind)
        assert reply.text == "Вже виконано «Лікар».", kind
        assert reply.question is None
        assert new(reply, "stale_row") is True
        assert google.writes == []


def test_press_on_an_open_task_is_not_stale_row() -> None:
    google = Google(open=[task("t-1", "Купити мило")])
    reply, _, _ = press(google, "t-1", "Купити мило", "delete")
    assert new(reply, "stale_row") is False


def test_press_on_gone_or_completed_takes_away_the_live_question() -> None:
    for state in ("gone", "completed"):
        google = Google(open=[task("t-1", "Купити мило")], elsewhere={"t-9": state})
        store = InMemoryStore()
        first, _, _ = press(google, "t-1", "Купити мило", "delete", store)
        asked(first)
        assert store.get(session().account_id, actions.ACTION_PATH) is not None
        press(google, "t-9", "Лікар", "delete", store)
        assert store.get(session().account_id, actions.ACTION_PATH) is None, state


def test_press_on_an_open_task_replaces_the_live_question() -> None:
    google = Google(open=[task("t-1", "Купити мило"), task("t-2", "Лікар")])
    store = InMemoryStore()
    first, _, _ = press(google, "t-1", "Купити мило", "delete", store)
    second, _, _ = press(google, "t-2", DOCTOR, "delete", store)
    old = actions.answer(session(), asked(first).id, "так", store=store, calendar=work(Work(google)), now=NOW)
    assert old is not None and old.text == actions.NOT_ACTUAL
    assert google.writes == []
    answered, _ = yes(google, store, asked(second))
    assert answered is not None and answered.text == "Видалила «Лікар»."
    assert google.writes == [("delete_task", "t-2", {"due": ""})]


def test_press_when_get_task_gives_a_task_asks_about_it() -> None:
    google = Google(elsewhere={"t-9": task("t-9", "Лікар", None)})
    reply, _, store = press(google, "t-9", "лікар", "complete")
    question = asked(reply)
    assert reply.text == "Позначити «Лікар» виконаною?"
    assert google.writes == []
    google.open = [task("t-9", "Лікар")]
    yes(google, store, question)
    assert google.writes == [("complete_task", "t-9", {"due": ""})]


# ------------------------------------------------------------------ Seam 4: the same title


def test_seam4_two_with_different_dues_ask_with_the_due_and_yes_takes_that_id() -> None:
    google = Google(open=[task("t-1", DOCTOR, date(2026, 11, 24)), task("t-2", DOCTOR, date(2026, 11, 27))])
    reply, _, store = press(google, "t-2", DOCTOR, "delete")
    assert reply.text == "Видалити задачу «Лікар» (до 27 листопада)?"
    yes(google, store, asked(reply))
    assert google.writes == [("delete_task", "t-2", {"due": "2026-11-27"})]
    assert google.ids() == ["t-1"]


def test_seam4_complete_question_carries_the_due_before_the_word_done() -> None:
    google = Google(open=[task("t-1", DOCTOR, date(2026, 11, 24)), task("t-2", DOCTOR, date(2026, 11, 27))])
    reply, _, _ = press(google, "t-1", DOCTOR, "complete")
    assert reply.text == "Позначити «Лікар» (до 24 листопада) виконаною?"


def test_seam4_one_dated_one_without_due_says_without_due() -> None:
    google = Google(open=[task("t-1", DOCTOR, date(2026, 11, 24)), task("t-2", DOCTOR)])
    reply, _, _ = press(google, "t-2", DOCTOR, "delete")
    assert reply.text == "Видалити задачу «Лікар» (без терміну)?"
    reply, _, _ = press(google, "t-1", DOCTOR, "delete")
    assert reply.text == "Видалити задачу «Лікар» (до 24 листопада)?"


def test_seam4_two_without_due_say_the_place_in_the_list() -> None:
    google = Google(open=[task("t-1", DOCTOR), task("t-x", "Купити мило"), task("t-2", DOCTOR)])
    reply, _, store = press(google, "t-2", DOCTOR, "delete")
    assert reply.text == "Видалити задачу «Лікар» (друга в списку)?"
    reply, _, _ = press(google, "t-1", DOCTOR, "complete")
    assert reply.text == "Позначити «Лікар» (перша в списку) виконаною?"


def test_seam4_the_same_due_says_the_place_and_counts_third_and_fourth() -> None:
    same = date(2026, 11, 24)
    google = Google(
        open=[
            task("t-1", DOCTOR, same),
            task("t-2", DOCTOR, same),
            task("t-3", DOCTOR, same),
            task("t-4", DOCTOR, same),
        ]
    )
    reply, _, _ = press(google, "t-3", DOCTOR, "delete")
    assert reply.text == "Видалити задачу «Лікар» (третя в списку)?"
    reply, _, _ = press(google, "t-4", DOCTOR, "delete")
    assert reply.text == "Видалити задачу «Лікар» (4-а в списку)?"


def test_one_task_of_its_title_has_no_when() -> None:
    google = Google(open=[task("t-1", DOCTOR, date(2026, 11, 24)), task("t-2", "Купити мило")])
    reply, _, _ = press(google, "t-1", DOCTOR, "delete")
    assert reply.text == "Видалити задачу «Лікар»?"


# ------------------------------------------------------------------ «так» after a press


def test_yes_on_complete_passes_the_due_and_tells_the_gone_task() -> None:
    google = Google(open=[task("t-1", DOCTOR, date(2026, 11, 24))])
    reply, _, store = press(google, "t-1", DOCTOR, "complete")
    question = asked(reply)
    google.results[("complete_task", "t-1")] = False
    answered, _ = yes(google, store, question)
    assert answered is not None
    assert answered.text == "Вже немає «Лікар».", answered.text
    assert google.writes == [("complete_task", "t-1", {"due": "2026-11-24"})]
    assert new(answered, "stale_row") is True


def test_yes_on_delete_of_a_task_gone_in_between_marks_stale_row() -> None:
    google = Google(open=[task("t-1", "Купити мило")])
    reply, _, store = press(google, "t-1", "Купити мило", "delete")
    question = asked(reply)
    google.open = []
    answered, _ = yes(google, store, question)
    assert answered is not None
    assert answered.text == "Вже немає «Купити мило»."
    assert new(answered, "stale_row") is True


def test_yes_that_writes_is_not_stale_row() -> None:
    google = Google(open=[task("t-1", "Купити мило")])
    reply, _, store = press(google, "t-1", "Купити мило", "delete")
    answered, view = yes(google, store, asked(reply))
    assert answered is not None and answered.text == "Видалила «Купити мило»."
    assert new(answered, "stale_row") is False
    assert new(view, "changes") == [("delete_task", "t-1", {"due": ""})]
