"""Contract tests of the slice redraw-all on a stale day or week card (Seam 6): yesterday's «На сьогодні»
(`now ≥ end`), «На завтра» whose day has come and «На наступний тиждень» whose Monday has come
(`now ≥ start`). Such a card is not read again: its `redraw` entry is `{card_id, drop, patch}` from the
request's own writes, and neither `list_agenda` nor `timezone` is called for it.

Written by the slice tester from the sealed contract `.engine/slices/redraw-all.md`, without the code.
`NOW` is Friday 20 November 2026, 10:00 Berlin (09:00Z). An entry's `drop` is read as a set of ids and an
absent `drop` or `patch` as empty: the contract fixes which ids are dropped and how each is patched.
"""

from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from mamamemory.planning import schedule
from tests.redraw_all_world import (
    BERLIN,
    NOW,
    STALE_NEXT_WEEK,
    STALE_TODAY,
    STALE_TOMORROW,
    TODAY,
    Calendar,
    Change,
    drawn,
    entry,
    redraw,
    shown,
    task,
    timed,
    utc,
)
from tests.row_press_world import config, new

DOCTOR_TASK = "t-doc"


def stale(found: list[dict[str, Any]], card_id: str) -> tuple[set[str], dict[str, Any]]:
    """The `drop` (as a set) and the `patch` of a stale card's entry: neither a card nor a failure."""
    one = entry(found, card_id)
    assert "card" not in one and "failed" not in one, one
    assert set(one) <= {"card_id", "drop", "patch"}, one
    return set(one.get("drop", [])), dict(one.get("patch", {}))


def moved(event_id: str, start: str, end: str) -> Change:
    return ("move_event", event_id, {"start": start, "end": end})


def run(
    source: dict[str, str], *changes: Change, now: datetime = NOW
) -> tuple[Calendar, list[dict[str, Any]]]:
    calendar = Calendar(tasks=(task(DOCTOR_TASK, "Лікар", date(2026, 11, 19)),)).wrote(*changes)
    return calendar, redraw(calendar, shown(source), now=now)


def unread(calendar: Calendar) -> None:
    """Neither the window nor the zone is read for a stale card («`timezone()` і `list_agenda` для неї не
    кличуться»); whether the tasks are read is question Q1 (`test_redraw_all_stale_disputed.py`)."""
    for name in ("list_agenda", "timezone"):
        assert calendar.count(name) == 0, (name, calendar.log)


# ------------------------------------------------------------------ tasks on a stale card


def test_seam6_a_task_deleted_from_yesterdays_today_card_is_dropped_without_a_read() -> None:
    calendar, found = run(STALE_TODAY, ("delete_task", DOCTOR_TASK, {"due": ""}))
    assert stale(found, "c1") == ({DOCTOR_TASK}, {})
    unread(calendar)


def test_seam6_a_completed_repeating_task_is_dropped_too() -> None:
    calendar, found = run(STALE_TODAY, ("complete_task", DOCTOR_TASK, {"due": "2026-11-19"}))
    assert stale(found, "c1") == ({DOCTOR_TASK}, {})
    unread(calendar)


def test_seam6_a_task_whose_due_moved_out_of_the_window_is_dropped_even_with_a_new_title() -> None:
    _, found = run(STALE_TODAY, ("patch_task", DOCTOR_TASK, {"due": "2026-11-27"}))
    assert stale(found, "c1") == ({DOCTOR_TASK}, {})
    _, found = run(STALE_TODAY, ("patch_task", DOCTOR_TASK, {"title": "Лікар Шмідт", "due": "2026-11-27"}))
    assert stale(found, "c1") == ({DOCTOR_TASK}, {})


def test_seam6_a_renamed_task_is_patched_with_its_title() -> None:
    calendar, found = run(STALE_TODAY, ("patch_task", DOCTOR_TASK, {"title": "Лікар Шмідт"}))
    assert stale(found, "c1") == (set(), {DOCTOR_TASK: {"title": "Лікар Шмідт"}})
    unread(calendar)


def test_seam6_a_task_whose_due_moved_within_the_window_without_a_new_title_has_no_record() -> None:
    other = ("delete_task", "t-other", {"due": ""})
    _, found = run(STALE_NEXT_WEEK, ("patch_task", DOCTOR_TASK, {"due": "2026-11-18"}), other)
    drop, patch = stale(found, "c1")
    assert DOCTOR_TASK not in drop and DOCTOR_TASK not in patch, (drop, patch)


def test_seam6_tomorrow_whose_day_came_and_next_week_whose_monday_came_are_stale_too() -> None:
    for source in (STALE_TOMORROW, STALE_NEXT_WEEK):
        calendar, found = run(source, ("delete_task", DOCTOR_TASK, {"due": ""}))
        assert stale(found, "c1") == ({DOCTOR_TASK}, {}), source
        unread(calendar)


# ------------------------------------------------------------------ events on a stale card


def test_seam6_on_a_stale_tomorrow_a_deleted_event_is_dropped_one_moved_in_its_day_gets_its_time() -> None:
    calendar, found = run(STALE_TOMORROW, ("delete_event", "ev-doc", {}))
    assert stale(found, "c1") == ({"ev-doc"}, {})
    unread(calendar)
    calendar, found = run(
        STALE_TOMORROW, moved("ev-doc", "2026-11-20T14:00:00+00:00", "2026-11-20T15:00:00+00:00")
    )
    assert stale(found, "c1") == (set(), {"ev-doc": {"time": "15:00"}})
    unread(calendar)


def test_seam6_on_a_stale_tomorrow_an_event_moved_past_local_midnight_is_dropped() -> None:
    _, found = run(STALE_TOMORROW, moved("ev-doc", "2026-11-20T23:30:00+00:00", "2026-11-21T00:30:00+00:00"))
    assert stale(found, "c1") == ({"ev-doc"}, {})
    _, found = run(STALE_TOMORROW, moved("ev-doc", "2026-11-22T14:00:00+00:00", "2026-11-22T15:00:00+00:00"))
    assert stale(found, "c1") == ({"ev-doc"}, {})


def test_seam6_on_a_stale_next_week_a_moved_event_is_always_dropped() -> None:
    tuesday_to_thursday = moved("ev-doc", "2026-11-19T14:00:00+00:00", "2026-11-19T15:00:00+00:00")
    _, found = run(STALE_NEXT_WEEK, tuesday_to_thursday)
    assert stale(found, "c1") == ({"ev-doc"}, {})
    within_its_day = moved("ev-doc", "2026-11-17T15:00:00+00:00", "2026-11-17T16:00:00+00:00")
    _, found = run(STALE_NEXT_WEEK, within_its_day)
    assert stale(found, "c1") == ({"ev-doc"}, {})


def test_seam6_a_card_redrawn_once_from_a_utc_now_is_patched_in_local_time_the_next_day() -> None:
    redrawn, _ = new(schedule, "agenda_card")(
        TODAY,
        now=NOW,
        tz=ZoneInfo(BERLIN),
        config=config(),
        events=[],
        tasks=[task("t-x", "Мило", date(2026, 11, 20))],
    )
    source = dict(new(redrawn, "source"))
    next_day = utc(11, 21, 9)
    _, found = run(
        source, moved("ev-doc", "2026-11-20T13:00:00+00:00", "2026-11-20T14:00:00+00:00"), now=next_day
    )
    assert stale(found, "c1") == (set(), {"ev-doc": {"time": "14:00"}})


# ------------------------------------------------------------------ out of the grouping, no failure


def test_seam6_a_stale_card_is_out_of_the_grouping_and_reads_nothing_beside_a_live_one() -> None:
    doctor = timed("ev-doc", "Лікар", utc(11, 20, 14), utc(11, 20, 15), date(2026, 11, 20))
    calendar = Calendar(doctor).wrote(("delete_task", DOCTOR_TASK, {"due": ""}))
    found = redraw(calendar, shown(STALE_TODAY, TODAY))
    assert stale(found, "c1") == ({DOCTOR_TASK}, {})
    assert drawn(found, "c2")[0][1] == [(None, [("15:00", "Лікар", "ev-doc")])]
    assert calendar.count("list_agenda") == 1, calendar.windows
    assert calendar.count("timezone") == 1, calendar.log


def test_seam6_a_stale_card_never_fails_since_it_reads_nothing() -> None:
    calendar = Calendar().wrote(("delete_task", DOCTOR_TASK, {"due": ""}))
    calendar.zone_error = RuntimeError("settings down")
    calendar.failing_ends.extend([utc(11, 19, 23), utc(11, 20, 23)])
    calendar.tasks_error = RuntimeError("tasks down")
    found = redraw(calendar, shown(STALE_TODAY, STALE_TOMORROW))
    assert stale(found, "c1") == ({DOCTOR_TASK}, {})
    assert stale(found, "c2") == ({DOCTOR_TASK}, {})
    unread(calendar)
