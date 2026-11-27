"""Contract tests of the slice row-press on the writes of `planning` and `actions` with `due` (Seam 3a): the
plan closes a Tasks task it put on time with the due of that task, and «так» on deleting a dated task passes
its due.

Written by the slice tester from the sealed contract `.engine/slices/row-press.md`, without the code.
The plan is the google-tasks world's (`tests.google_tasks_world`: two spoken tasks and the open Tasks task
«оплатити світло» chosen «на час»); its fake's `complete_task` is wrapped on the instance to record the `due`
each call passes.
"""

import contextlib
from datetime import date
from typing import Any

from mamamemory import actions
from mamamemory.integrations.google_work import TaskItem
from mamamemory.integrations.store import InMemoryStore
from tests.google_tasks_world import BILLS, WithTasks, with_tasks
from tests.row_press_world import NOW, Google, Work, new, session, task, work
from tests.several_tasks_world import MEDICINE, NOTARY
from tests.several_tasks_world import task as spoken
from tests.test_google_tasks_planning import LATER, bills_timed


def recording(w: WithTasks) -> list[tuple[str, Any]]:
    """Every `complete_task` of the plan's fake: (task id, the `due` passed, or `None` when none was)."""
    seen: list[tuple[str, Any]] = []
    original = w.tc.complete_task

    def complete_task(task_id: str, **named: Any) -> bool:
        seen.append((task_id, named.get("due")))
        original(task_id)
        return True

    vars(w.tc)["complete_task"] = complete_task
    return seen


def plan_with(bills: TaskItem) -> WithTasks:
    return with_tasks(spoken(NOTARY), spoken(MEDICINE), open_tasks=(bills,))


def test_seam3a_yes_under_the_plan_closes_the_origin_with_its_due() -> None:
    w = plan_with(TaskItem("tk-1", BILLS, date(2026, 11, 1)))
    seen = recording(w)
    plan_id, fingerprint = bills_timed(w)
    assert w.find(BILLS).get("origin_due") == "2026-11-01"
    w.confirm(plan_id, fingerprint)
    assert seen == [("tk-1", "2026-11-01")]


def test_seam3a_an_origin_without_due_is_closed_with_an_empty_due() -> None:
    w = plan_with(TaskItem("tk-1", BILLS))
    seen = recording(w)
    plan_id, fingerprint = bills_timed(w)
    w.confirm(plan_id, fingerprint)
    assert seen == [("tk-1", "")]


def test_seam3a_the_closing_finished_later_passes_the_due_too() -> None:
    w = plan_with(TaskItem("tk-1", BILLS, date(2026, 11, 1)))
    seen = recording(w)
    plan_id, fingerprint = bills_timed(w)
    w.tc.fail_complete = True
    with contextlib.suppress(Exception):
        w.confirm(plan_id, fingerprint)
    w.opened(now=LATER)
    assert seen and all(due == "2026-11-01" for _, due in seen), seen
    assert w.tc.completed == ["tk-1"]


def test_seam3a_yes_on_deleting_a_dated_task_passes_its_due() -> None:
    google = Google(open=[task("t-1", "Лікар", date(2026, 11, 24))])
    store = InMemoryStore()
    asked = new(actions, "press")(
        session(), "t-1", "Лікар", "delete", store=store, calendar=work(Work(google)), now=NOW
    )
    assert asked.question is not None
    view = Work(google)
    actions.answer(session(), asked.question.id, "так", store=store, calendar=work(view), now=NOW)
    assert google.writes == [("delete_task", "t-1", {"due": "2026-11-24"})]
    assert view.changes == [("delete_task", "t-1", {"due": "2026-11-24"})]
