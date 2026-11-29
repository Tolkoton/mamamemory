"""Contract tests of the slice redraw-all on the one builder of a day or week card: `schedule.agenda_card`
(Seam 1, called directly), the `source` and `row_id` that `schedule.show` writes, `row_id` in the card's
JSON, and `schedule.overlaid` with `task_inserts`.

Written by the slice tester from the sealed contract `.engine/slices/redraw-all.md`, without the code.
`NOW` is Friday 20 November 2026, 10:00 Berlin (09:00Z). Every expected card and text is written by hand
in the format `show` gives (agenda-card): a day card's rows under a heading-less section, a week card's rows
under «<День тижня>, <дата>», tasks with a due in the window under «Задачі без часу».
"""

import dataclasses
from datetime import date, datetime
from typing import Any, cast
from zoneinfo import ZoneInfo

from mamamemory.http import app as http_app
from mamamemory.integrations.google_work import AgendaItem, GoogleWork, TaskItem
from mamamemory.planning import schedule
from mamamemory.replies import Card
from tests.redraw_all_world import (
    BERLIN,
    NEXT_WEEK,
    NOTHING,
    NOW,
    NOW_START,
    TASKS_HEADING,
    TOMORROW,
    WEEK,
    Calendar,
    Change,
    agenda,
    all_day,
    item,
    section,
    task,
    timed,
    utc,
    view,
    with_source,
)
from tests.row_press_world import config, new
from tests.test_one_task_planning import make_session

ZONE = ZoneInfo(BERLIN)
DOCTOR = timed("ev-doc", "Лікар", utc(11, 20, 14), utc(11, 20, 15), date(2026, 11, 20))
FAIR = all_day("ev-fair", "Ярмарок", date(2026, 11, 21))
NOTARY = timed("ev-not", "Нотаріус", utc(11, 22, 9, 30), utc(11, 22, 10), date(2026, 11, 22))
SOAP = task("t-1", "Купити мило", date(2026, 11, 21))
LATER = task("t-2", "Finanzamt", date(2026, 11, 25))
UNDATED = task("t-3", "Полити квіти")


def week_card() -> Card:
    """The week card of `DOCTOR`, `FAIR`, `NOTARY` and `SOAP` (made when called: `row_id` is the slice's)."""
    return Card(
        "На цей тиждень",
        [
            section("П'ятниця, 20 листопада", item("15:00", "Лікар", "ev-doc")),
            section("Субота, 21 листопада", item("весь день", "Ярмарок", "ev-fair")),
            section("Неділя, 22 листопада", item("10:30", "Нотаріус", "ev-not")),
            section(TASKS_HEADING, item(None, "Купити мило", "t-1")),
        ],
    )


WEEK_TEXT = (
    "На цей тиждень:\nП'ятниця, 20 листопада:\n• 15:00 Лікар\nСубота, 21 листопада:\n• весь день — Ярмарок\n"
    "Неділя, 22 листопада:\n• 10:30 Нотаріус\nЗадачі без часу:\n• Купити мило"
)
WEEK_NOW = agenda(NOW_START, "2026-11-23T00:00:00+01:00", "На цей тиждень")


def agenda_card(
    source: dict[str, str],
    *,
    now: datetime = NOW,
    tz: ZoneInfo = ZONE,
    events: list[AgendaItem],
    tasks: list[TaskItem],
    use_tasks: bool = True,
) -> tuple[Any, str]:
    cfg = dataclasses.replace(config(), use_tasks=use_tasks)
    made = new(schedule, "agenda_card")(source, now=now, tz=tz, config=cfg, events=events, tasks=tasks)
    card, text = made
    return card, str(text)


def week_events() -> list[AgendaItem]:
    return [DOCTOR.item(), FAIR.item(), NOTARY.item()]


# ------------------------------------------------------------------ Seam 1: the same card as the show


def test_seam1_agenda_card_of_the_week_is_the_card_and_text_show_gives_now_for_that_window() -> None:
    calendar = Calendar(DOCTOR, FAIR, NOTARY, tasks=(SOAP, LATER, UNDATED))
    shown = schedule.show(
        make_session(), "що в мене на тиждень?", calendar=cast(GoogleWork, calendar), now=NOW, config=config()
    )
    card, text = agenda_card(WEEK, events=week_events(), tasks=[SOAP, LATER, UNDATED])
    assert shown.card is not None
    assert view(card) == view(shown.card), "agenda_card and show built different cards"
    assert text == shown.text
    assert view(card) == view(with_source(week_card(), WEEK_NOW))
    assert text == WEEK_TEXT


def test_seam1_the_new_source_starts_at_max_of_start_and_now_in_the_calendars_offset() -> None:
    card, _ = agenda_card(WEEK, now=NOW, events=week_events(), tasks=[])
    assert new(card, "source") == WEEK_NOW, "a card shown before now starts at now, written in +01:00"
    later = agenda_card(NEXT_WEEK, now=NOW, events=[], tasks=[task("t-9", "Нотаріус", date(2026, 11, 24))])[0]
    assert new(later, "source") == NEXT_WEEK, "a card whose window has not come keeps its start"


def test_seam1_an_empty_window_is_a_card_with_one_nothing_row_and_the_text_show_gives_without_events() -> (
    None
):
    card, text = agenda_card(TOMORROW, events=[], tasks=[LATER, UNDATED])
    assert view(card) == ("На завтра", [(None, [(None, NOTHING, None)])], TOMORROW)
    assert text == "На завтра в календарі нічого немає."


def test_seam1_without_use_tasks_the_card_has_no_tasks() -> None:
    card, text = agenda_card(WEEK, events=[DOCTOR.item()], tasks=[SOAP], use_tasks=False)
    assert view(card) == (
        "На цей тиждень",
        [("П'ятниця, 20 листопада", [("15:00", "Лікар", "ev-doc")])],
        WEEK_NOW,
    )
    assert text == "На цей тиждень:\nП'ятниця, 20 листопада:\n• 15:00 Лікар"


def test_seam1_at_23_30z_the_today_card_has_no_task_of_the_previous_local_day() -> None:
    shown_after_midnight = agenda("2026-11-21T00:10:00+01:00", "2026-11-22T00:00:00+01:00", "На сьогодні")
    friday = task("t-fri", "П'ятнична справа", date(2026, 11, 20))
    saturday = task("t-sat", "Суботня справа", date(2026, 11, 21))
    card, text = agenda_card(
        shown_after_midnight, now=utc(11, 20, 23, 30), events=[], tasks=[friday, saturday]
    )
    assert view(card) == (
        "На сьогодні",
        [(None, [(None, NOTHING, None)]), (TASKS_HEADING, [(None, "Суботня справа", "t-sat")])],
        agenda("2026-11-21T00:30:00+01:00", "2026-11-22T00:00:00+01:00", "На сьогодні"),
    )
    assert text == "На сьогодні в календарі нічого немає.\nЗадачі без часу:\n• Суботня справа"


def test_seam1_the_zone_is_the_one_passed_not_the_offset_of_the_start_across_the_change_of_time() -> None:
    # The week of 19–25 October 2026: Berlin goes from +02:00 to +01:00 on Sunday 25 at 03:00.
    shown_monday = agenda("2026-10-19T09:00:00+02:00", "2026-10-26T00:00:00+01:00", "На цей тиждень")
    sunday = timed("ev-sun", "Обід у сестри", utc(10, 25, 12), utc(10, 25, 14), date(2026, 10, 25))
    card, text = agenda_card(shown_monday, now=utc(10, 21, 8), events=[sunday.item()], tasks=[])
    assert view(card) == (
        "На цей тиждень",
        [("Неділя, 25 жовтня", [("13:00", "Обід у сестри", "ev-sun")])],
        agenda("2026-10-21T10:00:00+02:00", "2026-10-26T00:00:00+01:00", "На цей тиждень"),
    )
    assert text == "На цей тиждень:\nНеділя, 25 жовтня:\n• 13:00 Обід у сестри"


# ------------------------------------------------------------------ what show writes


def test_show_writes_the_agenda_source_and_row_id_of_every_event_and_task_row_without_task_id() -> None:
    calendar = Calendar(DOCTOR, FAIR, NOTARY, tasks=(SOAP, LATER, UNDATED))
    shown = schedule.show(
        make_session(), "що в мене на тиждень?", calendar=cast(GoogleWork, calendar), now=NOW, config=config()
    )
    assert shown.card is not None
    assert view(shown.card) == view(with_source(week_card(), WEEK_NOW))
    assert all(i.task_id is None for s in shown.card.sections for i in s.items), (
        "a day or week row has task_id"
    )
    assert shown.text == WEEK_TEXT


def test_card_json_keeps_row_id_and_drops_a_row_id_none() -> None:
    card = Card("На завтра", [section(None, item("весь день", "Ярмарок", "ev-fair"), item(None, NOTHING))])
    data = new(http_app, "_card_json")(card)
    rows = data["sections"][0]["items"]
    assert rows[0].get("row_id") == "ev-fair", rows
    assert "row_id" not in rows[1], rows


# ------------------------------------------------------------------ schedule.overlaid


def test_overlaid_in_schedule_keeps_the_row_press_overlay() -> None:
    reread = [
        task("t-soap", "Купити мило"),
        task("t-fin", "Finanzamt", date(2026, 12, 1)),
        task("t-doc", "Лікар", date(2026, 11, 24)),
    ]
    changes = [
        ("delete_task", "t-soap", {"due": ""}),
        ("complete_task", "t-fin", {"due": "2026-11-01"}),
        ("patch_task", "t-doc", {"title": "Лікар Шмідт", "due": "2026-12-05"}),
    ]
    found = new(schedule, "overlaid")(reread, changes, [])
    assert found == [
        task("t-fin", "Finanzamt", date(2026, 12, 1)),
        task("t-doc", "Лікар Шмідт", date(2026, 12, 5)),
    ]


def test_overlaid_adds_an_inserted_task_the_reread_lacks_at_the_end_and_never_twice() -> None:
    reread = [task("t-1", "Полити квіти")]
    inserts = [("insert_task", "tk-new", {"title": "купити насіння"})]
    changes: list[Change] = [("insert_task", "tk-new", {})]
    found = new(schedule, "overlaid")(reread, changes, inserts)
    assert [(t.id, t.title) for t in found] == [("t-1", "Полити квіти"), ("tk-new", "купити насіння")]
    caught_up = [task("t-1", "Полити квіти"), task("tk-new", "купити насіння")]
    found = new(schedule, "overlaid")(caught_up, changes, inserts)
    assert [(t.id, t.title) for t in found] == [("t-1", "Полити квіти"), ("tk-new", "купити насіння")]
