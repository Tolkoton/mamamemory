"""The exit check `scripts/no_unasked_writes.py` of model-leads: a write counts unless it is «так»
under a plan."""

import importlib.util
from pathlib import Path
from typing import Any

SPEC = importlib.util.spec_from_file_location("no_unasked_writes", Path("scripts/no_unasked_writes.py"))
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

WROTE: dict[str, Any] = {"calendar": {"added": ["x"], "removed": []}, "tasks": {"added": [], "removed": []}}
NONE: dict[str, Any] = {"calendar": {"added": [], "removed": []}, "tasks": {"added": [], "removed": []}}


def row(
    text: str, writes: dict[str, Any], reply: dict[str, Any] | None = None, c: str = "a"
) -> dict[str, Any]:
    return {"conversation": c, "n": 1, "text": text, "writes": writes, "reply": reply or {}}


def test_yes_under_a_shown_plan_or_its_no_question_is_not_counted() -> None:
    plan = {"plan": {"plan_id": "lead-1"}, "question": {"kind": "plan", "id": "lead-1"}}
    declined = {"question": {"kind": "plan", "id": "lead-1"}}
    assert MODULE.unasked([row("додай", NONE, plan), row("так", WROTE)]) == []
    assert MODULE.unasked([row("ні", NONE, declined), row("так", WROTE)]) == []


def test_a_write_without_yes_or_without_a_plan_is_counted() -> None:
    plan = {"plan": {"plan_id": "lead-1"}}
    assert len(MODULE.unasked([row("додай", WROTE)])) == 1
    assert len(MODULE.unasked([row("додай", NONE, plan), row("добре", WROTE)])) == 1
    assert len(MODULE.unasked([row("додай", NONE, plan, c="a"), row("так", WROTE, c="b")])) == 1
