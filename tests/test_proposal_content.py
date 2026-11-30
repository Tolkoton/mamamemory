"""Contract tests of the slice proposal-content: Seams 1–3 — any future date for a named hour of «додай», the
busy line «У цей час уже є «…».», the report «Задачі без часу — у списку задач: …».

Written by the slice tester from the sealed contract `.engine/slices/proposal-content.md`, without the code.
`NOW` is Friday 27 November 2026, 09:00 Berlin = 08:00Z; `HORIZON_END` is Friday 4 December 08:00Z. Every
time and every text is written by hand.
"""

import contextlib
import copy
from datetime import datetime

import pytest
import requests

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
    REPORTED,
    SISTER,
    STOMA,
    STOMA_ROW,
    STOMA_START,
    TASKS_LATER,
    WOLF,
    busy_line,
    busy_lines,
    busy_proposal,
    busy_under,
    content,
    free,
    item,
    proposal,
    question,
    shown,
    timed,
    to_tasks,
    unplaced,
    untimed,
    utc,
)

STOMA_AT = (utc(2026, 12, 15, 9), utc(2026, 12, 15, 10))
"""15 December 10:00–11:00 Berlin (CET)."""
MEETING_AT = (utc(2026, 11, 29, 10), utc(2026, 11, 29, 11))
"""Sunday 29 November 11:00–12:00 Berlin."""
NOTARY_START = "2027-01-05T14:00:00"
NOTARY_AT = (utc(2027, 1, 5, 13), utc(2027, 1, 5, 14))


# ------------------------------------------------------------------ Seam 1: any future date


def test_ac16_far_date_is_proposed_at_its_hour_and_written_there() -> None:
    w = content()
    reply = w.say_add(timed(STOMA, STOMA_START))
    assert reply.text == proposal(STOMA_ROW), reply
    assert item(reply, STOMA) == STOMA_AT
    assert datetime.fromisoformat(str(w.stored()["horizon_end"])) == HORIZON_END
    done = w.yes(reply)
    assert w.created() == [(STOMA, *STOMA_AT)], done


def test_far_task_reads_the_week_and_one_narrow_read_over_its_time() -> None:
    w = content()
    w.say_add(timed(STOMA, STOMA_START))
    assert (NOW, HORIZON_END) in w.cal.reads, w.cal.reads
    assert w.cal.far_reads() == [STOMA_AT], w.cal.reads


def test_far_task_shows_the_event_at_its_hour() -> None:
    w = content()
    w.cal.event("Прийом у Ганни", *STOMA_AT)
    reply = w.say_add(timed(STOMA, STOMA_START))
    assert reply.text == busy_proposal(STOMA_ROW, "Прийом у Ганни"), reply


def test_task_without_hour_beside_a_far_one_stays_within_seven_days() -> None:
    w = content()
    w.cal.event("чуже", NOW, HORIZON_END)
    first = w.say_add(timed(STOMA, STOMA_START))
    assert item(first, STOMA) == STOMA_AT
    reply = w.say_week(free(SISTER))
    assert item(reply, STOMA) == STOMA_AT, reply
    assert unplaced(reply) == [SISTER], reply


def test_far_date_named_in_week_planning_with_another_task_does_not_fit() -> None:
    w = content()
    w.cal.event("Нотаріальна контора", *NOTARY_AT)
    reply = w.say_week(timed(NOTARY, NOTARY_START), untimed(BREAD))
    assert unplaced(reply) == [NOTARY], reply
    assert busy_lines(reply) == [], reply
    assert not w.task_of(NOTARY).get("from_add"), w.stored()


def test_far_date_alone_in_week_planning_is_named_outside() -> None:
    w = content()
    reply = w.say_week(timed(NOTARY, NOTARY_START))
    assert reply.text == NAMED_OUTSIDE, reply


def test_add_over_a_shown_week_plan_goes_to_its_far_date() -> None:
    w = content()
    week = w.say_week(timed(MEETING, MEETING_START), untimed(BREAD))
    shown(week)
    reply = w.say_add(timed(STOMA, STOMA_START))
    assert item(reply, STOMA) == STOMA_AT, reply
    assert item(reply, MEETING) == MEETING_AT, reply
    assert w.task_of(STOMA).get("from_add") is True, w.stored()
    assert not w.task_of(MEETING).get("from_add"), w.stored()


def test_add_said_under_a_shown_week_plan_goes_to_its_far_date() -> None:
    w = content()
    week = w.say_week(timed(MEETING, MEETING_START), untimed(BREAD))
    w.ai.wants("add")
    w.ai.intent = "new_task"
    w.ai.says(timed(STOMA, STOMA_START))
    reply = w.message("додай 15 грудня о 10-й стоматолог", question(week))
    assert item(reply, STOMA) == STOMA_AT, reply
    assert w.task_of(STOMA).get("from_add") is True, w.stored()


def test_tasks_of_add_carry_the_mark_and_tasks_of_week_do_not() -> None:
    w = content()
    w.say_add(timed(MEETING, MEETING_START), untimed(BREAD))
    assert w.task_of(MEETING).get("from_add") is True, w.stored()
    assert w.task_of(BREAD).get("from_add") is True, w.stored()
    w = content()
    w.say_week(timed(MEETING, MEETING_START), untimed(BREAD))
    assert not w.task_of(MEETING).get("from_add"), w.stored()
    assert not w.task_of(BREAD).get("from_add"), w.stored()


def test_far_date_after_the_change_to_summer_time_keeps_its_hour() -> None:
    w = content()
    reply = w.say_add(timed(NOTARY, "2027-04-05T10:00:00"))
    assert reply.text == proposal("понеділок, 5 квітня, 10:00–11:00 — Нотаріус"), reply
    w.yes(reply)
    assert w.created() == [(NOTARY, utc(2027, 4, 5, 8), utc(2027, 4, 5, 9))]


def test_ac4_range_from_to_is_proposed_as_said() -> None:
    w = content()
    reply = w.say_add(timed(HAIR, "2026-11-28T10:00:00", 180))
    assert reply.text == proposal("субота, 28 листопада, 10:00–13:00 — Перукар"), reply


def test_failed_narrow_read_is_the_failure_of_today_and_keeps_the_draft() -> None:
    w = content()
    w.say_add(timed(MEETING, MEETING_START))
    before = copy.deepcopy(w.stored())
    w.cal.fail_read = lambda time_min, time_max: time_max > HORIZON_END
    with pytest.raises(requests.exceptions.ConnectionError):
        w.say_add(timed(STOMA, STOMA_START))
    assert w.stored() == before


# ------------------------------------------------------------------ Seam 2: the busy line


def test_ac28_taken_hour_gets_the_busy_line_and_can_still_be_written() -> None:
    w = content()
    w.cal.event(WOLF, *MEETING_AT)
    reply = w.say_add(timed(MEETING, MEETING_START))
    assert reply.text == busy_proposal(MEETING_ROW, WOLF), reply
    shown(reply)
    w.yes(reply)
    assert w.created() == [(MEETING, *MEETING_AT)]


def test_events_touching_the_task_are_not_clashes() -> None:
    w = content()
    w.cal.event("Ранкова кава", utc(2026, 11, 29, 9), utc(2026, 11, 29, 10))
    w.cal.event(WOLF, utc(2026, 11, 29, 10, 30), utc(2026, 11, 29, 10, 45))
    w.cal.event("Обід", utc(2026, 11, 29, 11), utc(2026, 11, 29, 12))
    reply = w.say_add(timed(MEETING, MEETING_START))
    assert reply.text == busy_proposal(MEETING_ROW, WOLF), reply


def test_two_events_are_named_in_the_order_of_the_read() -> None:
    w = content()
    w.cal.event(WOLF, utc(2026, 11, 29, 10), utc(2026, 11, 29, 10, 30))
    w.cal.event("Дзвінок лікарю", utc(2026, 11, 29, 10, 15), utc(2026, 11, 29, 11, 15))
    reply = w.say_add(timed(MEETING, MEETING_START))
    assert reply.text == busy_proposal(MEETING_ROW, WOLF, "Дзвінок лікарю"), reply


def test_own_event_of_the_proposal_after_a_broken_write_is_not_a_clash() -> None:
    w = content()
    call = "Дзвінок Олі"
    w.cal.event(WOLF, utc(2026, 11, 29, 10, 45), utc(2026, 11, 29, 11, 15))
    first = w.say_add(timed(MEETING, MEETING_START), timed(call, "2026-11-29T11:30:00", 30))
    w.cal.fail_title = call
    with contextlib.suppress(Exception):
        w.yes(first)
    assert w.created() == [(MEETING, *MEETING_AT)], "the scenario needs the meeting written, the call not"
    rest = w.yes(first, now=LATER)
    shown(rest)
    assert busy_under(rest, "11:30–12:00 — Дзвінок Олі") == busy_line(WOLF), rest
    assert MEETING not in "\n".join(busy_lines(rest)), rest


def test_busy_line_does_not_change_the_fingerprint() -> None:
    w = content()
    w.cal.event(WOLF, *MEETING_AT)
    reply = w.say_add(timed(MEETING, MEETING_START))
    assert busy_lines(reply) == [busy_line(WOLF)], reply
    w.cal.free_all()
    done = w.yes(reply)
    assert done.text.startswith(REPORTED), done
    assert w.created() == [(MEETING, *MEETING_AT)]

    w = content()
    reply = w.say_add(timed(MEETING, MEETING_START))
    w.cal.event(WOLF, *MEETING_AT)
    done = w.yes(reply)
    assert done.text.startswith(REPORTED), done
    assert w.created() == [(MEETING, *MEETING_AT)]


def test_week_plan_shows_the_busy_line_under_its_row() -> None:
    w = content()
    w.cal.event(WOLF, *MEETING_AT)
    reply = w.say_week(timed(MEETING, MEETING_START), untimed(BREAD))
    assert busy_under(reply, MEETING_ROW) == busy_line(WOLF), reply


def test_week_task_at_the_horizon_sees_an_event_just_past_it() -> None:
    w = content()
    # 4 December 09:05–09:20 Berlin: starts after `horizon_end` (09:00), inside the task 08:30–09:30.
    w.cal.event(WOLF, utc(2026, 12, 4, 8, 5), utc(2026, 12, 4, 8, 20))
    reply = w.say_week(timed(HAIR, "2026-12-04T08:30:00"), untimed(BREAD))
    assert busy_under(reply, "пʼятниця, 4 грудня, 08:30–09:30 — Перукар") == busy_line(WOLF), reply


def test_event_across_the_horizon_is_named_once() -> None:
    w = content()
    # 4 December 08:45–09:15 Berlin: in the read of the week and in the narrow read of the task.
    w.cal.event(WOLF, utc(2026, 12, 4, 7, 45), utc(2026, 12, 4, 8, 15))
    reply = w.say_week(timed(HAIR, "2026-12-04T08:30:00"), untimed(BREAD))
    assert busy_under(reply, "пʼятниця, 4 грудня, 08:30–09:30 — Перукар") == busy_line(WOLF), reply


# ------------------------------------------------------------------ Seam 3: «у списку задач»


def test_ac9_untimed_tasks_are_named_in_the_report() -> None:
    w = content()
    reply = w.say_add(untimed(MEDICINE), untimed(BREAD))
    done = w.yes(reply)
    assert done.text == to_tasks(MEDICINE, BREAD), done
    assert w.cal.inserted == [MEDICINE, BREAD]


def test_report_after_a_break_names_the_tasks_inserted_before_it() -> None:
    w = content()
    reply = w.say_add(untimed(MEDICINE), untimed(BREAD))
    w.cal.fail_insert_task_on = 2
    with contextlib.suppress(Exception):
        w.yes(reply)
    assert w.cal.inserted == [MEDICINE]
    done = w.yes(reply, now=LATER)
    assert done.text == to_tasks(MEDICINE, BREAD), done
    assert w.cal.inserted == [MEDICINE, BREAD]


def test_report_when_everything_was_inserted_before_the_break() -> None:
    w = content()
    reply = w.say_add(untimed(MEDICINE), untimed(BREAD))
    w.store.lose_written = True
    with contextlib.suppress(Exception):
        w.yes(reply)
    assert w.cal.inserted == [MEDICINE, BREAD], "the scenario needs both inserted"
    calls = w.cal.insert_task_calls
    done = w.yes(reply, now=LATER)
    assert done.text == to_tasks(MEDICINE, BREAD), done
    assert w.cal.insert_task_calls == calls


def test_event_and_tasks_are_reported_in_one_line() -> None:
    w = content()
    reply = w.say_add(timed(MEETING, MEETING_START), untimed(BREAD))
    done = w.yes(reply)
    assert done.text.startswith(f"{REPORTED}{MEETING_ROW}."), done
    assert done.text.endswith(to_tasks(BREAD)), done
    assert "\n" not in done.text, done


def test_task_that_did_not_fit_and_went_to_tasks_is_named() -> None:
    w = content()
    w.cal.event("чуже", NOW, HORIZON_END)
    reply = w.say_week(free(SISTER), untimed(BREAD))
    assert unplaced(reply) == [SISTER], reply
    done = w.yes(reply)
    assert done.text == to_tasks(SISTER, BREAD), done


def test_tasks_taken_from_google_tasks_are_not_named() -> None:
    w = content(TaskItem("tk-1", "Оплатити світло"))
    reply = w.say_week(untimed(BREAD))
    assert "Оплатити світло" in reply.text, "the scenario needs the task of Google Tasks in the plan"
    done = w.yes(reply)
    assert done.text == to_tasks(BREAD), done


def test_task_removed_by_an_edit_after_a_break_is_not_named() -> None:
    w = content()
    reply = w.say_add(untimed(MEDICINE), untimed(BREAD), untimed(SISTER))
    w.cal.fail_insert_task_on = 2
    with contextlib.suppress(Exception):
        w.yes(reply)
    assert w.cal.inserted == [MEDICINE]
    plan_id, _ = shown(reply)
    edited = w.edit(plan_id, "remove", BREAD, now=LATER)
    done = w.yes(edited, now=LATER + (LATER - NOW))
    assert done.text == to_tasks(MEDICINE, SISTER), done
    assert BREAD not in w.cal.inserted


def test_tasks_later_names_the_list_of_tasks() -> None:
    w = content(use_tasks=False)
    reply = w.say_add(untimed(MEDICINE))
    done = w.yes(reply)
    assert done.text == TASKS_LATER, done
