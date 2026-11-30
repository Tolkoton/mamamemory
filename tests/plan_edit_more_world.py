"""Test helpers of the slice plan-edit-more: answers of `parse_edit` with the fields the slice adds to
`ANSWER_SCHEMA` (`title`, `numbers`, `titles`), proposals of one or several rows, and a proposal declined
with «ні».

Written by the slice tester from the sealed contract `.engine/slices/plan-edit-more.md`, without the code.
The world is the one of plan-edit-exits (`tests/plan_edit_exits_world.py`): `NOW` is Monday 9 November
2026, 10:07 Berlin (CET, UTC+1); the default proposal is one meeting on Thursday 12 November, 11:00–12:00
Berlin = 10:00Z–11:00Z. The names the slice adds (`planning.plan_yes`) are reached through `new(...)`, so
these files are read by the type-checker before the names exist.
"""

import copy
import json
from pathlib import Path
from typing import Any

from mamamemory import planning
from mamamemory.replies import Question, Reply
from tests.plan_edit_exits_world import DECLINED, Exits, exits, meeting, new
from tests.several_tasks_world import task

PHRASES = Path(__file__).with_name("plan_yes_phrases.json")
"""The one table of phrases of the words of consent, read by the server's test and the page's test."""

IDEAL: str = "ideal"
"""`Reply.state` of the reply to «ні» (Seam п. 4), typed `str`: `ReplyState` gets it with the slice."""
TRIP = "Поїздка у Фрайбург"
MEETING_TRIP = "Зустріч з Ганною, Фрайбург"
LUNCH = "Обід з Ганною"
WALK = "Прогулянка"
THURSDAY = "2026-11-12"
FRIDAY = "2026-11-13"
SATURDAY = "2026-11-14"
SUNDAY = "2026-11-15"


def answer(
    kind: str,
    *,
    number: int | None = None,
    op: str | None = None,
    day: str | None = None,
    start_local: str | None = None,
    end_local: str | None = None,
    duration_min: int | None = None,
    not_before_local: str | None = None,
    title: str | None = None,
    numbers: list[int] | None = None,
    titles: list[str] | None = None,
) -> dict[str, Any]:
    """One answer of `parse_edit` in the slice's `ANSWER_SCHEMA`: every field, `null` where not given."""
    return {
        "kind": kind,
        "number": number,
        "op": op,
        "day": day,
        "start_local": start_local,
        "end_local": end_local,
        "duration_min": duration_min,
        "not_before_local": not_before_local,
        "title": title,
        "numbers": numbers,
        "titles": titles,
    }


def edit(op: str, number: int | None = 1, **fields: Any) -> dict[str, Any]:
    return answer("edit", number=number, op=op, **fields)


UNCLEAR = answer("unclear")
ADD = answer("add")
NEW_COMMAND = answer("new_command")


def timed(title: str, start_local: str, minutes: int | None = 60) -> dict[str, Any]:
    """A row with a named start, as the model parses it."""
    return task(title, start_local=start_local, duration_min=minutes)


def untimed(title: str) -> dict[str, Any]:
    """A task without time («Без часу: …»)."""
    return task(title, needs_time=False, duration_min=None)


def plan_yes(text: str) -> bool:
    result: bool = new(planning, "plan_yes")(text)
    return result


def phrases() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = json.loads(PHRASES.read_text(encoding="utf-8"))
    return rows


def plan_question(reply: Reply) -> Question:
    """The question of a shown proposal."""
    assert reply.plan is not None and reply.question is not None, f"expected a proposal, got {reply!r}"
    return Question("plan", reply.plan.plan_id, reply.plan.fingerprint)


def declined(w: Exits, *tasks: dict[str, Any]) -> tuple[Reply, Reply]:
    """The proposal is shown, then «ні» is said under it: (the proposal, the reply to «ні»)."""
    shown = w.show(*(tasks or (meeting(),)))
    no = w.say("ні", shown.question)
    assert no.text == DECLINED, no
    return shown, no


def declined_world(*tasks: dict[str, Any]) -> tuple[Exits, Reply, Reply]:
    w = exits()
    shown, no = declined(w, *tasks)
    return w, shown, no


def rows_of(reply: Reply) -> int:
    """The number of rows of the proposal: timed, without time and not placed."""
    assert reply.plan is not None, f"expected a proposal, got {reply!r}"
    return len(reply.plan.items) + len(reply.plan.untimed) + len(reply.plan.unplaced)


def draft_of(w: Exits) -> dict[str, Any]:
    current = w.draft()
    assert current is not None, "expected a draft"
    return copy.deepcopy(current)


def edited(draft: dict[str, Any], parse: dict[str, Any]) -> list[dict[str, Any]] | None:
    """`planning._edited` on a copy of the draft."""
    return planning._edited(copy.deepcopy(draft), dict(parse))


def by_id(tasks: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {str(t["task_id"]): t for t in tasks}


def removed(t: dict[str, Any]) -> bool:
    constraints = t.get("constraints") or {}
    return bool(constraints.get("removed"))
