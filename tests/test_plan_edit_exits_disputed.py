"""Disputed contract tests of the slice plan-edit-exits: each takes one reading of a question to the contract
(Q1, Q2) and is sealed only after the slice planner answers it.

Written by the slice tester from the sealed contract `.engine/slices/plan-edit-exits.md`, without the code.
`NOW` is Monday 9 November 2026, 10:07 Berlin; the proposal is one meeting on Thursday 12 November,
11:00–12:00 Berlin.
"""

from tests.plan_edit_exits_world import (
    NEW_COMMAND,
    NOT_UNDERSTOOD_EDIT,
    cannot_change,
    exits,
    lasting,
)

MEETING_ROW = "четвер, 12 листопада, 11:00–12:00 — Зустріч з Ганною"


def test_q1_new_command_resets_the_misses_seen_under_the_old_question() -> None:
    # Q1: `new_command` sets `misses = 0`, but its reply carries no plan question, so the reset is seen only
    # when a phrase still comes under the old proposal's `reply_to`. Reading taken: `answer_plan` has no
    # branch of its own for a draft with `passed_at` (Q6 rejected «на відхиленій — `None`»), so an unclear
    # phrase there is again the first miss.
    w = exits()
    shown = w.show()
    assert w.say("викинь оте", shown.question).text == NOT_UNDERSTOOD_EDIT
    w.say("що в мене завтра?", shown.question, parse=NEW_COMMAND, intent="other")
    first = w.say("ну те саме", shown.question)
    assert first.text == NOT_UNDERSTOOD_EDIT, first
    assert w.nothing_written()


def test_q2_duration_not_above_zero_is_a_miss() -> None:
    # Q2: «`duration` — хвилини > 0» names the domain, while the list of edits that do not apply names only
    # «нема номера, кінець не пізніше початку». Reading taken: 0 or fewer minutes does not apply and counts
    # as `unclear`.
    w = exits()
    shown = w.show()
    first = w.say("на нуль хвилин", shown.question, parse=lasting(0))
    assert first.text == NOT_UNDERSTOOD_EDIT, first
    assert first.plan == shown.plan, first
    second = w.say("на мінус пів години", shown.question, parse=lasting(-30))
    assert second.text == cannot_change(MEETING_ROW), second
    assert w.nothing_written()
