"""Bug 002 (`.engine/bugs/002-old-proposal-swallows-new.md`): a proposal or a «Коли…?» question left without
an answer for more than 10 minutes must not swallow the next «додай …» — J-5 S3 / S5 «мовчить 10 хвилин → S1»,
S6 «наступна справа — нова пропозиція, не дописується до старої». Within the 10 minutes the matter is still
added to the same proposal (J-5 S3 «і ще <справа>»).
"""

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest

from tests.add_simply_world import when
from tests.several_tasks_world import task
from tests.when_exits_world import BREAD, NOW, doctor_tomorrow, exits, notary

LATER = NOW + timedelta(minutes=11)
SOON = NOW + timedelta(minutes=5)


def _titles(draft: dict[str, Any] | None) -> list[str]:
    assert draft is not None, "expected a draft"
    return [str(t["title"]) for t in draft["tasks"]]


@pytest.mark.parametrize("first", [doctor_tomorrow, notary], ids=["shown-proposal", "when-question"])
def test_a_matter_said_after_ten_silent_minutes_starts_a_new_proposal(
    first: Callable[[], dict[str, Any]],
) -> None:
    w = exits()
    w.first(first())
    old = w.plan_id()
    w.first(task(BREAD, needs_time=False, duration_min=None), now=LATER)
    assert w.plan_id() != old
    assert _titles(w.draft()) == [BREAD]


def test_a_matter_said_within_the_ten_minutes_is_added_to_the_same_proposal() -> None:
    w = exits()
    w.first(doctor_tomorrow())
    old = w.plan_id()
    w.first(task(BREAD, needs_time=False, duration_min=None), now=SOON)
    assert w.plan_id() == old
    assert BREAD in _titles(w.draft())


def test_an_answer_within_ten_minutes_keeps_the_proposal_alive_for_the_next_matter() -> None:
    w = exits()
    question = w.first(notary()).question
    w.reply(
        "завтра о десятій",
        question,
        reads=when(day="2026-11-21", start_local="2026-11-21T10:00"),
        now=NOW + timedelta(minutes=8),
    )
    old = w.plan_id()
    w.first(task(BREAD, needs_time=False, duration_min=None), now=NOW + timedelta(minutes=15))
    assert w.plan_id() == old
    assert BREAD in _titles(w.draft())
