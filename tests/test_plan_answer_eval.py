"""Builder's tests of plan-edit-exits beyond the sealed contract tests: the eval kind `plan_answer` (Exit
criterion «Eval») and two findings of its first live run on the owner's trace 2026-11-27 (feedback 005) — a
move with a named end keeps the end, and the rows given to `parse_edit` carry their named times.
"""

from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from mamamemory import dataset, eval_run, planning

NOW = datetime(2026, 11, 27, 15, 40, tzinfo=UTC)


def _task(task_id: str, title: str, start: str) -> dict[str, object]:
    return {
        "task_id": task_id, "title": title, "needs_time": True, "duration_min": 60, "start_local": start,
        "constraints": {"day": start[:10]}, "order": 0, "source": "speech",
        "written": {"event_id": None, "tasks_id": None, "closed": False},
    }  # fmt: skip


DRAFT = {
    "plan_id": "p-1",
    "tasks": [
        _task("t1", "Зустріч з Шарлоттою", "2026-11-29T11:00:00"),
        _task("t2", "Поїздка", "2026-11-29T12:00:00"),
    ],
    "mode": "add",
    "state": "shown",
}


def _case(expect: dict[str, object]) -> dataset.Case:
    row = {
        "id": "c-1", "kind": "plan_answer", "phrase": "з 11:00 до 14:00",
        "input": {"draft": DRAFT, "zone": "Europe/Berlin", "now": NOW.isoformat()},
        "expect": expect, "source": "seed",
    }  # fmt: skip
    return dataset.parse(row, "test")


def test_the_seed_of_plan_answer_loads() -> None:
    cases = dataset.load([Path("evals/plan-answer.jsonl")])
    assert cases and all(c.kind == "plan_answer" for c in cases)


def test_a_plan_answer_expect_of_another_shape_is_refused() -> None:
    with pytest.raises(dataset.DatasetError):
        _case({"kind": "maybe"})
    with pytest.raises(dataset.DatasetError):
        _case({"kind": "edit", "other": 1})


def test_right_compares_what_mama_sees_after_the_edit() -> None:
    case = _case({"kind": "edit", "applied": {"t1": {"start": "2026-11-29T11:00", "minutes": 180}}})
    seen = {"t1": {"start": "2026-11-29T11:00", "minutes": 180}}
    assert eval_run.right(case, eval_run.Outcome({"kind": "edit", "op": "move", "applied": seen}, 0.1, None))
    assert not eval_run.right(
        case, eval_run.Outcome({"kind": "edit", "op": "end", "applied": {"t1": {"start": "2026-11-29T11:00",
                                                                                  "minutes": 60}}}, 0.1, None)
    )  # fmt: skip
    assert not eval_run.right(case, eval_run.Outcome({"kind": "unclear", "applied": None}, 0.1, None))


def test_a_move_with_a_named_end_keeps_the_end() -> None:
    answer = {
        "kind": "edit",
        "number": 1,
        "op": "move",
        "start_local": "2026-11-29T11:00:00",
        "end_local": "14:00",
    }
    tasks = planning._edited(DRAFT, answer)
    assert tasks is not None
    moved = next(t for t in tasks if t["task_id"] == "t1")
    assert (moved["start_local"], moved["duration_min"]) == ("2026-11-29T11:00:00", 180)


def test_the_rows_given_to_parse_edit_carry_their_named_times() -> None:
    prompt = planning._answer_prompt(DRAFT, "викинь 12-ту годину", NOW, ZoneInfo("Europe/Berlin"))
    assert "1. Зустріч з Шарлоттою — 2026-11-29 11:00–12:00" in prompt
    assert "2. Поїздка — 2026-11-29 12:00–13:00" in prompt


def test_a_move_with_an_end_not_after_the_new_start_is_a_miss() -> None:
    answer = {
        "kind": "edit",
        "number": 1,
        "op": "move",
        "start_local": "2026-11-29T11:00:00",
        "end_local": "10:00",
    }
    assert planning._edited(DRAFT, answer) is None


def test_keep_and_kind_in_judge_a_garbled_phrase_by_what_stays() -> None:
    case = _case({"kind_in": ["edit", "unclear"], "keep": ["t1", "t2"]})
    longer = {
        "t1": {"start": "2026-11-29T11:00", "minutes": 120},
        "t2": {"start": "2026-11-29T12:00", "minutes": 60},
    }
    assert eval_run.right(case, eval_run.Outcome({"kind": "unclear", "applied": None}, 0.1, None))
    assert eval_run.right(case, eval_run.Outcome({"kind": "edit", "applied": longer}, 0.1, None))
    removed = {"t1": "removed", "t2": {"start": "2026-11-29T12:00", "minutes": 60}}
    assert not eval_run.right(case, eval_run.Outcome({"kind": "edit", "applied": removed}, 0.1, None))
    assert not eval_run.right(case, eval_run.Outcome({"kind": "add", "applied": None}, 0.1, None))
