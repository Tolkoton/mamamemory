"""Disputed contract tests of the slice action-ui (server side): each depends on a question to the contract
and is sealed only after the slice planner's answer.

Written by the slice tester from the sealed contract `.engine/slices/action-ui.md`, without the code.
"""

from datetime import timedelta

import pytest

from tests.action_ui_world import Abandoned, AbandoningStore, RivalWork, answer_at
from tests.confirm_core_world import NOT_ACTUAL, NOW, World, asked, task


# Q2: «чи старший за `BUSY_STALE_S = 120` с» — a busy exactly 120 s old is not older than 120 s:
# it still holds.
def test_q2_a_busy_exactly_120_s_old_still_holds() -> None:
    store = AbandoningStore()
    world = World(RivalWork(tasks=[task("t-1", "aSXSA")]), store=store)
    question = asked(world.propose("tasks_delete", "aSXSA"))
    store.abandon()
    with pytest.raises(Abandoned):
        answer_at(world, question, "так", NOW)

    held = answer_at(world, question, "так", NOW + timedelta(seconds=120))
    assert held is not None and held.text == NOT_ACTUAL
    assert world.google.writes == []
