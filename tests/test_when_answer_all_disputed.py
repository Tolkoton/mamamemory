"""Disputed contract tests of the slice when-answer-all: each takes one reading of a line of
`.engine/slices/when-answer-all.md` that can be read two ways, and names its question (Q1, Q2 of the hand-in).

Written by the slice tester from the sealed contract, without the code. Sealed after the slice planner's
answer. `NOW` is Friday 20 November 2026, 12:35:41 Berlin (11:35:41Z, CET, UTC+1); Saturday 21 November
12:00 Berlin = 11:00Z. Every time below is written by hand in UTC.
"""

from zoneinfo import ZoneInfo

from mamamemory import planning
from tests.add_simply_world import utc
from tests.several_tasks_world import task
from tests.when_answer_all_world import (
    LUZ,
    MAIL,
    NOW,
    OWNERS_ANSWER,
    REPORT,
    SATURDAY,
    SUNDAY,
    TODAY,
    answer,
    answer_all,
    asking,
    plan_of,
    row,
    three_today,
)


def test_Q1_a_repeated_row_of_others_is_skipped_and_the_first_row_of_that_task_stands() -> None:
    """Q1: «інші `task_id`, повтори й `others`, якого немає чи який не масив, — пропущено» — of two rows with
    the same `task_id`, the first is the task's answer and the later one is skipped."""
    w = answer_all()
    reply = w.add(
        task(LUZ, duration_min=None),
        task(REPORT, duration_min=None),
        task(MAIL, duration_min=None),
        text="задачі",
        now=NOW,
    )
    question = asking(reply, w, LUZ)
    shown = w.answer_at(
        question.id,
        answer(
            day=SATURDAY,
            start_local="2026-11-21T10:00",
            others=[
                row(
                    w.task_id(REPORT),
                    day=SATURDAY,
                    start_local="2026-11-21T12:00",
                    end_local="2026-11-21T12:30",
                ),
                row(
                    w.task_id(REPORT),
                    day=SUNDAY,
                    start_local="2026-11-22T14:00",
                    end_local="2026-11-22T15:00",
                ),
                row(w.task_id(MAIL), day=SUNDAY, start_local="2026-11-22T09:00"),
            ],
        ),
    )
    assert plan_of(shown) == {
        LUZ: (utc(21, 9), utc(21, 10)),
        REPORT: (utc(21, 11), utc(21, 11, 30)),
        MAIL: (utc(22, 8), utc(22, 9)),
    }


def test_Q2_the_prompt_carries_the_text_now_the_zone_and_the_known_day_as_the_when_prompt_does() -> None:
    """Q2: «усе, що несе `_when_prompt` («зараз» у зоні календаря, дні тижня, назва запитаної задачі,
    «День уже відомий: …»)» — read as add-simply's Q1 read `_when_prompt`: the answer's text, «зараз» as the
    local time of the calendar's zone (12:35), the zone by its IANA name, the known day as its ISO date or
    «20 листопада», and the words «День уже відомий» when the asked task's day is known."""
    w = answer_all()
    three_today(w)
    draft = w.draft()
    assert draft is not None, "expected a draft"
    missing = planning._missing_when(draft)
    assert sorted(str(t["title"]) for t in missing) == sorted([LUZ, REPORT, MAIL]), missing
    asked = next(t for t in missing if t["title"] == LUZ)
    prompt = planning._when_all_prompt(OWNERS_ANSWER, asked, missing, NOW, ZoneInfo("Europe/Berlin"))
    assert OWNERS_ANSWER in prompt, prompt
    assert LUZ in prompt, prompt
    assert "Europe/Berlin" in prompt, prompt
    assert "12:35" in prompt, prompt
    assert TODAY in prompt or "20 листопада" in prompt, prompt
    assert "День уже відомий" in prompt, prompt
