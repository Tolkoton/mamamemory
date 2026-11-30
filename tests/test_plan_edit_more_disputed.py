"""Disputed contract tests of the slice plan-edit-more: each takes one reading of a question to the contract
(Q1, Q2, Q3) and is sealed only after the slice planner answers it.

Written by the slice tester from the sealed contract `.engine/slices/plan-edit-more.md`, without the code.
`NOW` is Monday 9 November 2026, 10:07 Berlin (CET, UTC+1); the rows are on Thursday 12 November,
11:00 Berlin = 10:00Z.
"""

from typing import Any

from tests.plan_edit_exits_world import MEETING, exits, instant, items_of, utc
from tests.plan_edit_more_world import LUNCH, THURSDAY, TRIP, edit, timed


def timed_items(reply: Any) -> list[tuple[str, Any, Any]]:
    return [(t, instant(s), instant(e)) for t, s, e in items_of(reply)]


def test_q1_rename_takes_the_title_without_its_quotes_and_spaces() -> None:
    # Q1: «`title` — непорожній після обрізання пробілів і лапок `«»"'` — назва цієї задачі» can be read as a
    # check only (the title is kept as the model gave it) or as the name itself. Reading taken: the trimmed
    # title is the new name — «назви «Обід з Ганною»» gives the row «Обід з Ганною».
    for title in ("«Обід з Ганною»", "  Обід з Ганною ", '"Обід з Ганною"', "'Обід з Ганною'"):
        w = exits()
        shown = w.show(timed(MEETING, f"{THURSDAY}T11:00:00"))
        reply = w.say("назви «Обід з Ганною»", shown.question, parse=edit("rename", title=title))
        assert timed_items(reply) == [(LUNCH, utc(12, 10), utc(12, 11))], (title, reply)
        assert w.nothing_written(), title


def test_q2_merge_with_a_number_said_twice_beside_another_merges_the_two_rows() -> None:
    # Q2: «≥ 2 різних номери в межах» counts distinct numbers, but does not say whether a list with a repeat
    # is lawful. Reading taken: `[1, 1, 2]` names two different rows and merges them.
    w = exits()
    shown = w.show(timed(MEETING, f"{THURSDAY}T11:00:00"), timed(TRIP, f"{THURSDAY}T12:00:00"))
    reply = w.say("це одна зустріч", shown.question, parse=edit("merge", number=None, numbers=[1, 1, 2]))
    assert timed_items(reply) == [(f"{MEETING}, {TRIP}", utc(12, 10), utc(12, 12))], reply
    assert w.nothing_written()


def test_q3_merge_ignores_a_number_out_of_range_when_numbers_are_lawful() -> None:
    # Q3: «перевірка S1 «`number` — ціле в межах» лишається для всіх op, крім `merge` (він бере `numbers`,
    # `number` може бути `null`)». Reading taken: `merge` does not check `number` at all, so a `number` out of
    # range beside lawful `numbers` still merges; the other reading allows only `null` there.
    w = exits()
    shown = w.show(timed(MEETING, f"{THURSDAY}T11:00:00"), timed(TRIP, f"{THURSDAY}T12:00:00"))
    reply = w.say("це одна зустріч", shown.question, parse=edit("merge", number=9, numbers=[1, 2]))
    assert timed_items(reply) == [(f"{MEETING}, {TRIP}", utc(12, 10), utc(12, 12))], reply
    assert w.nothing_written()
