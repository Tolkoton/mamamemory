"""Contract tests of the slice redraw-all on `http._redraw` with day and week cards whose day lasts: the card
the show would give now (Seam 1), the overlay of the request's own event writes (`event_changes`) and task
writes (`changes`) on what Google still lists, one read per window (Seam 2), the schema of an agenda
`source`, the signals, and J-2#AC-43 / AC-44 with a day or week card on the screen.

Written by the slice tester from the sealed contract `.engine/slices/redraw-all.md`, without the code.
`NOW` is Friday 20 November 2026, 10:00 Berlin (09:00Z). The stand-in calendar's `list_agenda` and
`list_open_tasks` answer what Google would still list; the writes of the request are set by hand
(`Calendar.wrote`). Every expected card and text is written by hand in the format of `show`.
"""

from datetime import date

from mamamemory.replies import Reply
from tests.redraw_all_world import (
    NOTHING,
    NOW_START,
    TASKS,
    TASKS_HEADING,
    TODAY,
    TOMORROW,
    WEEK,
    Calendar,
    agenda,
    all_day,
    call_redraw,
    drawn,
    entry,
    redraw,
    shown,
    task,
    timed,
    utc,
)
from tests.row_press_world import config, rows

DOCTOR = timed("ev-doc", "Лікар", utc(11, 20, 14), utc(11, 20, 15), date(2026, 11, 20))
FAIR = all_day("ev-fair", "Ярмарок", date(2026, 11, 21))
NOTARY = timed("ev-not", "Нотаріус", utc(11, 22, 9, 30), utc(11, 22, 10), date(2026, 11, 22))
SOAP = task("t-1", "Купити мило", date(2026, 11, 21))
BULBA = task("t-bulba", "Купити бульбу", date(2026, 11, 22))
GONE = ("delete_task", "t-gone", {"due": ""})
"""A deletion of a task that no card shows: the request changed something, nothing else."""

WEEK_END = "2026-11-23T00:00:00+01:00"
WEEK_NOW = agenda(NOW_START, WEEK_END, "На цей тиждень")
TODAY_NOW = agenda(NOW_START, "2026-11-21T00:00:00+01:00", "На сьогодні")
FRIDAY = "П'ятниця, 20 листопада"
SATURDAY = "Субота, 21 листопада"
SUNDAY = "Неділя, 22 листопада"


def week_calendar() -> Calendar:
    return Calendar(DOCTOR, FAIR, NOTARY, tasks=(SOAP, task("t-2", "Finanzamt", date(2026, 11, 25))))


# ------------------------------------------------------------------ Seam 1: the card of the show, now


def test_seam1_a_redrawn_week_card_is_the_card_and_text_of_the_show_from_now() -> None:
    found = redraw(week_calendar().wrote(GONE), shown(WEEK))
    card, text = drawn(found, "c1")
    assert card == (
        "На цей тиждень",
        [
            (FRIDAY, [("15:00", "Лікар", "ev-doc")]),
            (SATURDAY, [("весь день", "Ярмарок", "ev-fair")]),
            (SUNDAY, [("10:30", "Нотаріус", "ev-not")]),
            (TASKS_HEADING, [(None, "Купити мило", "t-1")]),
        ],
        WEEK_NOW,
    )
    assert text == (
        "На цей тиждень:\nП'ятниця, 20 листопада:\n• 15:00 Лікар\n"
        "Субота, 21 листопада:\n• весь день — Ярмарок\nНеділя, 22 листопада:\n• 10:30 Нотаріус\n"
        "Задачі без часу:\n• Купити мило"
    )


def test_seam1_a_task_this_request_deleted_that_google_still_lists_is_not_in_the_week_card() -> None:
    found = redraw(week_calendar().wrote(("delete_task", "t-1", {"due": ""})), shown(WEEK))
    card, text = drawn(found, "c1")
    assert all(row[1] != "Купити мило" for _, section_rows in card[1] for row in section_rows), card
    assert "Купити мило" not in text
    assert card[1][-1][0] == SUNDAY, "the tasks section stayed without its only task"


def test_seam1_an_event_this_request_deleted_that_calendar_still_lists_is_not_in_the_card() -> None:
    found = redraw(week_calendar().wrote(("delete_event", "ev-doc", {})), shown(WEEK))
    card, text = drawn(found, "c1")
    assert card[1][0] == (SATURDAY, [("весь день", "Ярмарок", "ev-fair")]), card
    assert "Лікар" not in text


def test_seam1_the_today_card_is_read_from_now_and_an_event_already_over_is_not_in_it() -> None:
    breakfast = timed("ev-b", "Сніданок", utc(11, 20, 8), utc(11, 20, 8, 30), date(2026, 11, 20))
    calendar = Calendar(breakfast, DOCTOR).wrote(GONE)
    found = redraw(calendar, shown(TODAY))
    card, text = drawn(found, "c1")
    assert card == ("На сьогодні", [(None, [("15:00", "Лікар", "ev-doc")])], TODAY_NOW)
    assert text == "На сьогодні:\n• 15:00 Лікар"


def test_seam1_an_empty_window_is_the_card_with_one_nothing_row_and_its_text() -> None:
    found = redraw(
        Calendar(DOCTOR, tasks=(task("t-2", "Finanzamt", date(2026, 11, 25)),)).wrote(GONE), shown(TOMORROW)
    )
    card, text = drawn(found, "c1")
    assert card == ("На завтра", [(None, [(None, NOTHING, None)])], TOMORROW)
    assert text == "На завтра в календарі нічого немає."


# ------------------------------------------------------------------ the overlay of the request's event writes


def test_an_event_this_request_moved_is_at_its_new_time_in_the_window() -> None:
    moved = (
        "move_event",
        "ev-doc",
        {"start": "2026-11-21T09:00:00+00:00", "end": "2026-11-21T10:00:00+00:00"},
    )
    found = redraw(week_calendar().wrote(moved), shown(WEEK))
    card, text = drawn(found, "c1")
    assert card[1][:2] == [
        (SATURDAY, [("весь день", "Ярмарок", "ev-fair"), ("10:00", "Лікар", "ev-doc")]),
        (SUNDAY, [("10:30", "Нотаріус", "ev-not")]),
    ], card
    assert "• 15:00 Лікар" not in text
    assert "Субота, 21 листопада:\n• весь день — Ярмарок\n• 10:00 Лікар" in text


def test_an_event_this_request_moved_out_of_the_window_is_not_in_the_card() -> None:
    moved = (
        "move_event",
        "ev-doc",
        {"start": "2026-12-01T09:00:00+00:00", "end": "2026-12-01T10:00:00+00:00"},
    )
    found = redraw(week_calendar().wrote(moved), shown(WEEK))
    card, text = drawn(found, "c1")
    assert card[1][0][0] == SATURDAY, card
    assert "Лікар" not in text


def test_an_event_this_request_inserted_that_calendar_lacks_is_in_the_card_once_and_only_in_its_window() -> (
    None
):
    inserted = (
        "insert_event",
        "ev-new",
        {"title": "Перукар", "start": "2026-11-22T08:00:00+00:00", "end": "2026-11-22T09:00:00+00:00"},
    )
    later = (
        "insert_event",
        "ev-far",
        {"title": "Стоматолог", "start": "2026-11-25T08:00:00+00:00", "end": "2026-11-25T09:00:00+00:00"},
    )
    found = redraw(week_calendar().wrote(inserted, later), shown(WEEK))
    card, text = drawn(found, "c1")
    assert (SUNDAY, [("09:00", "Перукар", "ev-new"), ("10:30", "Нотаріус", "ev-not")]) in card[1], card
    assert "Стоматолог" not in text

    caught_up = week_calendar()
    caught_up.events.append(timed("ev-new", "Перукар", utc(11, 22, 8), utc(11, 22, 9), date(2026, 11, 22)))
    found = redraw(caught_up.wrote(inserted), shown(WEEK))
    _, text = drawn(found, "c1")
    assert text.count("Перукар") == 1, text


def test_events_are_in_time_order_an_all_day_one_first_on_its_day_an_equal_start_reread_then_inserted() -> (
    None
):
    sister = timed("ev-sis", "Сестра", utc(11, 22, 9, 30), utc(11, 22, 11), date(2026, 11, 22))
    calendar = Calendar(DOCTOR, FAIR, NOTARY, sister)
    coffee = (
        "insert_event",
        "ev-cof",
        {"title": "Кава", "start": "2026-11-21T07:00:00+00:00", "end": "2026-11-21T07:30:00+00:00"},
    )
    same = (
        "insert_event",
        "ev-hair",
        {"title": "Перукар", "start": "2026-11-22T09:30:00+00:00", "end": "2026-11-22T10:30:00+00:00"},
    )
    found = redraw(calendar.wrote(coffee, same), shown(WEEK))
    card, _ = drawn(found, "c1")
    assert card[1] == [
        (FRIDAY, [("15:00", "Лікар", "ev-doc")]),
        (SATURDAY, [("весь день", "Ярмарок", "ev-fair"), ("08:00", "Кава", "ev-cof")]),
        (
            SUNDAY,
            [("10:30", "Нотаріус", "ev-not"), ("10:30", "Сестра", "ev-sis"), ("10:30", "Перукар", "ev-hair")],
        ),
    ], card


# ------------------------------------------------------------------ Seam 2: one read per window


SAME_WEEK = agenda("2026-11-18T12:00:00+01:00", WEEK_END, "На цей тиждень")
"""The same week, shown on Wednesday: its `max(start, now)` is the same as `WEEK`'s."""


def test_seam2_one_list_agenda_per_window_one_list_open_tasks_and_one_timezone_a_request() -> None:
    calendar = week_calendar().wrote(GONE)
    found = redraw(calendar, shown(WEEK, SAME_WEEK, TODAY, TASKS))
    assert sorted(e["card_id"] for e in found) == ["c1", "c2", "c3", "c4"]
    assert calendar.count("list_agenda") == 2, calendar.windows
    assert calendar.count("list_open_tasks") == 1, calendar.log
    assert calendar.count("timezone") == 1, calendar.log
    assert drawn(found, "c1") == drawn(found, "c2")
    assert drawn(found, "c3")[0] == ("На сьогодні", [(None, [("15:00", "Лікар", "ev-doc")])], TODAY_NOW)
    assert rows(entry(found, "c4")["card"]) == [
        ("Купити мило", "до 21 листопада", "t-1"),
        ("Finanzamt", "до 25 листопада", "t-2"),
    ]


def test_seam2_a_failed_read_of_one_window_fails_only_its_cards() -> None:
    calendar = week_calendar().wrote(GONE)
    calendar.failing_ends.append(utc(11, 22, 23))
    found = redraw(calendar, shown(WEEK, SAME_WEEK, TODAY, TASKS))
    assert entry(found, "c1") == {"card_id": "c1", "failed": True}
    assert entry(found, "c2") == {"card_id": "c2", "failed": True}
    assert drawn(found, "c3")[0] == ("На сьогодні", [(None, [("15:00", "Лікар", "ev-doc")])], TODAY_NOW)
    assert rows(entry(found, "c4")["card"])[0] == ("Купити мило", "до 21 листопада", "t-1")


def test_seam2_a_failed_read_of_tasks_fails_every_card_that_shows_them() -> None:
    calendar = week_calendar().wrote(GONE)
    calendar.tasks_error = RuntimeError("tasks down")
    found = redraw(calendar, shown(WEEK, TODAY, TASKS))
    assert sorted(found, key=lambda e: e["card_id"]) == [
        {"card_id": "c1", "failed": True},
        {"card_id": "c2", "failed": True},
        {"card_id": "c3", "failed": True},
    ]


def test_seam2_a_failed_timezone_fails_every_agenda_card_and_not_the_tasks_card() -> None:
    calendar = week_calendar().wrote(GONE)
    calendar.zone_error = RuntimeError("settings down")
    found = redraw(calendar, shown(WEEK, TODAY, TASKS))
    assert entry(found, "c1") == {"card_id": "c1", "failed": True}
    assert entry(found, "c2") == {"card_id": "c2", "failed": True}
    assert rows(entry(found, "c3")["card"])[0] == ("Купити мило", "до 21 листопада", "t-1")


def test_seam2_without_use_tasks_and_a_tasks_card_tasks_are_not_read() -> None:
    calendar = week_calendar().wrote(GONE)
    found = redraw(calendar, shown(WEEK), use_tasks=False)
    card, text = drawn(found, "c1")
    assert calendar.count("list_open_tasks") == 0, calendar.log
    assert [heading for heading, _ in card[1]] == [FRIDAY, SATURDAY, SUNDAY]
    assert "Задачі без часу" not in text


# ------------------------------------------------------------------ the schema of a source, the signals


def test_an_agenda_source_off_the_schema_is_left_out_without_a_read() -> None:
    bad = [
        agenda("2026-11-20T08:00:00", "2026-11-21T00:00:00+01:00", "На сьогодні"),
        agenda("2026-11-20T08:00:00+01:00", "2026-11-21", "На сьогодні"),
        agenda("завтра", "2026-11-22T00:00:00+01:00", "На завтра"),
        agenda("2026-11-21T00:00:00+01:00", "2026-11-21T00:00:00+01:00", "На завтра"),
        agenda("2026-11-22T00:00:00+01:00", "2026-11-21T00:00:00+01:00", "На завтра"),
        agenda("2026-11-21T00:00:00+01:00", "2026-11-22T00:00:00+01:00", "tomorrow"),
        agenda("2026-11-21T00:00:00+01:00", "2026-11-22T00:00:00+01:00", "На вчора"),
        {"kind": "agenda", "start": "2026-11-21T00:00:00+01:00", "end": "2026-11-22T00:00:00+01:00"},
    ]
    calendar = week_calendar().wrote(GONE)
    sources = [*bad, TASKS]
    found = redraw(calendar, shown(*sources))
    assert [e["card_id"] for e in found] == [f"c{len(sources)}"], found
    assert calendar.count("list_agenda") == 0, calendar.windows


def test_without_writes_and_without_stale_row_there_is_no_redraw_and_no_read() -> None:
    calendar = week_calendar()
    found = call_redraw(Reply("На цей тиждень: …"), shown(WEEK, TODAY), calendar, config())
    assert found is None
    assert calendar.log == []


def test_stale_row_alone_redraws_the_agenda_cards() -> None:
    found = redraw(week_calendar(), shown(WEEK), stale_row=True)
    assert drawn(found, "c1")[0][2] == WEEK_NOW


# ------------------------------------------------------------------ J-2#AC-43, AC-44


def test_ac43_ac44_a_task_deleted_by_voice_leaves_every_card_and_every_text_the_speak_button_reads() -> None:
    calendar = Calendar(DOCTOR, tasks=(SOAP, BULBA)).wrote(("delete_task", "t-1", {"due": ""}))
    found = redraw(calendar, shown(TASKS, WEEK))
    assert rows(entry(found, "c1")["card"]) == [("Купити бульбу", "до 22 листопада", "t-bulba")]
    assert "Купити мило" not in entry(found, "c1")["text"]
    card, text = drawn(found, "c2")
    assert card[1] == [
        (FRIDAY, [("15:00", "Лікар", "ev-doc")]),
        (TASKS_HEADING, [(None, "Купити бульбу", "t-bulba")]),
    ]
    assert (
        text == "На цей тиждень:\nП'ятниця, 20 листопада:\n• 15:00 Лікар\nЗадачі без часу:\n• Купити бульбу"
    )
