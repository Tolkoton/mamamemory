"""Invariant tests of the slice proposal-content: I1–I3 of the sealed contract, each over inputs chosen by
hand from its «Domain» — both edges, an event touching the task, a repeat, two lawful inputs combined, a
lawful step after a refused one, a write broken in the middle.

Written by the slice tester from the sealed contract `.engine/slices/proposal-content.md`, without the code.
`NOW` is Friday 27 November 2026, 09:00 Berlin = 08:00Z; `HORIZON_END` is Friday 4 December 08:00Z. Berlin is
UTC+1 until 28 March 2027, UTC+2 after it. Every time and every text is written by hand.
"""

import contextlib
from collections.abc import Callable
from datetime import datetime
from typing import Any

from mamamemory.integrations.google_work import TaskItem
from tests.proposal_content_world import (
    BREAD,
    HAIR,
    HORIZON_END,
    LATER,
    MEDICINE,
    MEETING,
    MEETING_ROW,
    MEETING_START,
    NAMED_OUTSIDE,
    NOTARY,
    NOW,
    SISTER,
    STOMA,
    STOMA_ROW,
    STOMA_START,
    WOLF,
    Content,
    busy_line,
    busy_lines,
    busy_under,
    content,
    free,
    item,
    question,
    shown,
    timed,
    to_tasks,
    unplaced,
    untimed,
    utc,
)

Rows = dict[str, str | None]
"""row of the proposal -> the busy line expected right under it (None: no line)."""


def _holds(reply: Any, rows: Rows, where: str) -> None:
    for row, expected in rows.items():
        assert busy_under(reply, row) == expected, (where, row, reply.text)
    assert len(busy_lines(reply)) == sum(1 for v in rows.values() if v is not None), (where, reply.text)


def test_I1_the_busy_line_stands_exactly_under_tasks_whose_named_time_a_foreign_timed_event_crosses() -> None:
    sunday = (utc(2026, 11, 29, 10), utc(2026, 11, 29, 11))
    cases: list[tuple[str, Callable[[Content], Any], Rows]] = []

    def touching(w: Content) -> Any:
        w.cal.event("Ранкова кава", utc(2026, 11, 29, 9), sunday[0])
        w.cal.event("Обід", sunday[1], utc(2026, 11, 29, 12))
        return w.say_add(timed(MEETING, MEETING_START))

    cases.append(("touching on both sides", touching, {MEETING_ROW: None}))

    def minimal(w: Content) -> Any:
        w.cal.event("Перша", utc(2026, 11, 29, 9), utc(2026, 11, 29, 10, 1))
        w.cal.event("Остання", utc(2026, 11, 29, 10, 59), utc(2026, 11, 29, 12))
        return w.say_add(timed(MEETING, MEETING_START))

    cases.append(("one minute in at each edge", minimal, {MEETING_ROW: busy_line("Перша", "Остання")}))

    def covering(w: Content) -> Any:
        w.cal.event(WOLF, utc(2026, 11, 29, 9, 30), utc(2026, 11, 29, 11, 30))
        return w.say_add(timed(MEETING, MEETING_START))

    cases.append(("an event covering the task", covering, {MEETING_ROW: busy_line(WOLF)}))

    def same_hour(w: Content) -> Any:
        return w.say_add(timed(MEETING, MEETING_START), timed("Дзвінок Олі", MEETING_START))

    cases.append(
        (
            "two tasks of the proposal on one hour",
            same_hour,
            {"неділя, 29 листопада, 11:00–12:00 — Зустріч з Ганною, Дзвінок Олі": None},
        )
    )

    def second_only(w: Content) -> Any:
        w.cal.event(WOLF, utc(2026, 11, 29, 14), utc(2026, 11, 29, 15))
        return w.say_add(timed(MEETING, MEETING_START), timed("Дзвінок Олі", "2026-11-29T15:30:00", 30))

    cases.append(
        (
            "the event over the second task only",
            second_only,
            {MEETING_ROW: None, "неділя, 29 листопада, 15:30–16:00 — Дзвінок Олі": busy_line(WOLF)},
        )
    )

    def without_hour(w: Content) -> Any:
        w.cal.event(WOLF, NOW, utc(2026, 11, 27, 9))
        return w.say_week(free(SISTER), untimed(BREAD), timed(MEETING, MEETING_START))

    cases.append(("tasks without a named hour", without_hour, {MEETING_ROW: None}))

    def far(w: Content) -> Any:
        w.cal.event("Прийом у Ганни", utc(2026, 12, 15, 9, 30), utc(2026, 12, 15, 9, 45))
        return w.say_add(timed(STOMA, STOMA_START))

    cases.append(("a far task of «додай»", far, {STOMA_ROW: busy_line("Прийом у Ганни")}))

    def across(w: Content) -> Any:
        w.cal.event(WOLF, utc(2026, 12, 4, 7, 45), utc(2026, 12, 4, 8, 15))
        w.cal.event("Пізніше", utc(2026, 12, 4, 8, 20), utc(2026, 12, 4, 8, 40))
        return w.say_week(timed(HAIR, "2026-12-04T08:30:00"), untimed(BREAD))

    cases.append(
        (
            "a week task across the horizon",
            across,
            {"пʼятниця, 4 грудня, 08:30–09:30 — Перукар": busy_line(WOLF, "Пізніше")},
        )
    )

    def repeated(w: Content) -> Any:
        w.cal.event(WOLF, *sunday)
        first = w.say_add(timed(MEETING, MEETING_START))
        _holds(first, {MEETING_ROW: busy_line(WOLF)}, "the first show")
        return w.message("повтори", question(first), now=LATER)

    cases.append(("the proposal shown again", repeated, {MEETING_ROW: busy_line(WOLF)}))

    def week_after_add(w: Content) -> Any:
        w.cal.event(WOLF, *sunday)
        w.say_add(timed(STOMA, STOMA_START))
        return w.say_week(timed(MEETING, MEETING_START), untimed(BREAD))

    cases.append(("«додай» become a week", week_after_add, {MEETING_ROW: busy_line(WOLF), STOMA_ROW: None}))

    for where, make, rows in cases:
        w = content()
        _holds(make(w), rows, where)

    # A named task that did not fit has no line, though the narrow read finds an event over its time.
    w = content()
    w.cal.event("Нотаріальна контора", utc(2027, 1, 5, 13), utc(2027, 1, 5, 14))
    reply = w.say_week(timed(NOTARY, "2027-01-05T14:00:00"), untimed(BREAD))
    assert unplaced(reply) == [NOTARY], reply
    assert busy_lines(reply) == [], reply

    # After a broken write the event of the proposal's own written task is not foreign.
    w = content()
    call = "Дзвінок Олі"
    w.cal.event(WOLF, utc(2026, 11, 29, 10, 45), utc(2026, 11, 29, 11, 15))
    first = w.say_add(timed(MEETING, MEETING_START), timed(call, "2026-11-29T11:30:00", 30))
    _holds(
        first,
        {MEETING_ROW: busy_line(WOLF), "неділя, 29 листопада, 11:30–12:00 — Дзвінок Олі": busy_line(WOLF)},
        "before the write",
    )
    w.cal.fail_title = call
    with contextlib.suppress(Exception):
        w.yes(first)
    rest = w.yes(first, now=LATER)
    shown(rest)
    _holds(rest, {"неділя, 29 листопада, 11:30–12:00 — Дзвінок Олі": busy_line(WOLF)}, "the rest")


def test_I2_a_named_hour_of_add_is_shown_at_that_hour_however_far() -> None:
    # (start_local, row, start in UTC, end in UTC) — written by hand.
    dates: list[tuple[str, str, datetime, datetime]] = [
        (
            "2026-11-27T09:00:00",
            "пʼятниця, 27 листопада, 09:00–10:00",
            utc(2026, 11, 27, 8),
            utc(2026, 11, 27, 9),
        ),
        (
            "2026-11-28T10:00:00",
            "субота, 28 листопада, 10:00–11:00",
            utc(2026, 11, 28, 9),
            utc(2026, 11, 28, 10),
        ),
        (
            "2026-12-04T08:30:00",
            "пʼятниця, 4 грудня, 08:30–09:30",
            utc(2026, 12, 4, 7, 30),
            utc(2026, 12, 4, 8, 30),
        ),
        ("2026-12-04T09:00:00", "пʼятниця, 4 грудня, 09:00–10:00", utc(2026, 12, 4, 8), utc(2026, 12, 4, 9)),
        ("2026-12-05T10:00:00", "субота, 5 грудня, 10:00–11:00", utc(2026, 12, 5, 9), utc(2026, 12, 5, 10)),
        (STOMA_START, "вівторок, 15 грудня, 10:00–11:00", utc(2026, 12, 15, 9), utc(2026, 12, 15, 10)),
        ("2027-01-05T14:00:00", "вівторок, 5 січня, 14:00–15:00", utc(2027, 1, 5, 13), utc(2027, 1, 5, 14)),
        ("2027-04-05T10:00:00", "понеділок, 5 квітня, 10:00–11:00", utc(2027, 4, 5, 8), utc(2027, 4, 5, 9)),
        (
            "2027-11-26T10:00:00",
            "пʼятниця, 26 листопада, 10:00–11:00",
            utc(2027, 11, 26, 9),
            utc(2027, 11, 26, 10),
        ),
    ]
    for start_local, row, start, end in dates:
        # Alone in a draft of «додай».
        w = content()
        reply = w.say_add(timed(NOTARY, start_local))
        assert reply.text == f"Пропоную: {row} — {NOTARY}. Записати?", (start_local, reply)
        assert item(reply, NOTARY) == (start, end), start_local
        # The draft of «додай» became a week, with a task without an hour that does not fit this week.
        w = content()
        w.cal.event("чуже", NOW, HORIZON_END)
        w.say_add(timed(NOTARY, start_local))
        week = w.say_week(free(SISTER))
        assert item(week, NOTARY) == (start, end), start_local
        assert unplaced(week) == [SISTER], (start_local, week)
        # «додай» over a shown week plan.
        w = content()
        w.say_week(timed(MEETING, MEETING_START), untimed(BREAD))
        added = w.say_add(timed(NOTARY, start_local))
        assert item(added, NOTARY) == (start, end), start_local
        # «додай» after week planning refused the same date (a date past the week, alone: NAMED_OUTSIDE).
        if start > HORIZON_END:
            w = content()
            assert w.say_week(timed(NOTARY, start_local)).text == NAMED_OUTSIDE, start_local
            again = w.say_add(timed(NOTARY, start_local))
            assert item(again, NOTARY) == (start, end), start_local

    # Two far tasks of «додай» in one proposal, and the write puts both where they were shown.
    w = content()
    both = w.say_add(timed(STOMA, STOMA_START), timed(NOTARY, "2027-01-05T14:00:00"))
    assert item(both, STOMA) == (utc(2026, 12, 15, 9), utc(2026, 12, 15, 10)), both
    assert item(both, NOTARY) == (utc(2027, 1, 5, 13), utc(2027, 1, 5, 14)), both
    w.yes(both)
    assert sorted(w.created()) == sorted(
        [
            (STOMA, utc(2026, 12, 15, 9), utc(2026, 12, 15, 10)),
            (NOTARY, utc(2027, 1, 5, 13), utc(2027, 1, 5, 14)),
        ]
    )

    # «додай» said under a shown week plan (the phrase `answer_plan` passes on as `add`).
    w = content()
    week = w.say_week(timed(MEETING, MEETING_START), untimed(BREAD))
    w.ai.wants("add")
    w.ai.intent = "new_task"
    w.ai.says(timed(NOTARY, "2027-01-05T14:00:00"))
    said = w.message("додай 5 січня о 14-й нотаріус", question(week))
    assert item(said, NOTARY) == (utc(2027, 1, 5, 13), utc(2027, 1, 5, 14)), said


def test_I3_the_report_names_exactly_the_spoken_tasks_of_the_proposal_now_in_tasks() -> None:
    def text_of(reply: Any) -> str:
        assert "у Tasks" not in reply.text, reply
        return str(reply.text)

    # Only tasks without time.
    w = content()
    done = w.yes(w.say_add(untimed(MEDICINE), untimed(BREAD)))
    assert text_of(done) == to_tasks(MEDICINE, BREAD)

    # A break after the first insertion; then after the second of three; each repeat completes.
    w = content()
    reply = w.say_add(untimed(MEDICINE), untimed(BREAD), untimed(SISTER))
    w.cal.fail_insert_task_on = 2
    with contextlib.suppress(Exception):
        w.yes(reply)
    w.cal.fail_insert_task_on = w.cal.insert_task_calls + 2
    with contextlib.suppress(Exception):
        w.yes(reply, now=LATER)
    assert w.cal.inserted == [MEDICINE, BREAD], "the scenario needs two breaks"
    done = w.yes(reply, now=LATER + (LATER - NOW))
    assert text_of(done) == to_tasks(MEDICINE, BREAD, SISTER)
    assert w.cal.inserted == [MEDICINE, BREAD, SISTER]

    # Everything inserted before the break: the repeat inserts nothing and names all.
    w = content()
    reply = w.say_add(untimed(MEDICINE), untimed(BREAD))
    w.store.lose_written = True
    with contextlib.suppress(Exception):
        w.yes(reply)
    assert w.cal.inserted == [MEDICINE, BREAD], "the scenario needs both inserted"
    done = w.yes(reply, now=LATER)
    assert text_of(done) == to_tasks(MEDICINE, BREAD)
    assert w.cal.inserted == [MEDICINE, BREAD]

    # With an event: the event is not among the names.
    w = content()
    done = w.yes(w.say_add(timed(MEETING, MEETING_START), untimed(BREAD)))
    assert text_of(done).endswith(to_tasks(BREAD)), done

    # A task that did not fit, a task of Google Tasks in the plan, a spoken untimed task.
    w = content(TaskItem("tk-1", "Оплатити світло"))
    w.cal.event("чуже", NOW, HORIZON_END)
    reply = w.say_week(free(SISTER), untimed(BREAD))
    assert "Оплатити світло" in reply.text, "the scenario needs the task of Google Tasks in the plan"
    done = w.yes(reply)
    assert text_of(done) == to_tasks(SISTER, BREAD)

    # Removed by an edit before any write, and removed after a broken write.
    w = content()
    reply = w.say_add(untimed(MEDICINE), untimed(BREAD))
    plan_id, _ = shown(reply)
    edited = w.edit(plan_id, "remove", MEDICINE)
    done = w.yes(edited)
    assert text_of(done) == to_tasks(BREAD)
    w = content()
    reply = w.say_add(untimed(MEDICINE), untimed(BREAD), untimed(SISTER))
    w.cal.fail_insert_task_on = 2
    with contextlib.suppress(Exception):
        w.yes(reply)
    plan_id, _ = shown(reply)
    edited = w.edit(plan_id, "remove", SISTER, now=LATER)
    done = w.yes(edited, now=LATER + (LATER - NOW))
    assert text_of(done) == to_tasks(MEDICINE, BREAD)
    assert SISTER not in w.cal.inserted
