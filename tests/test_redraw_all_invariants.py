"""Contract tests of the slice redraw-all on its invariants I1, I3 and I4 (I2 is the page's:
`src/mamamemory/web/redraw_all_contract.test.js`).

Written by the slice tester from the sealed contract `.engine/slices/redraw-all.md`, without the code.
`NOW` is Friday 20 November 2026, 10:00 Berlin (09:00Z). The inputs are chosen by hand from each «Domain»:
both edges of a window (a week card in its last half hour, a today card in the first hour after local
midnight while UTC is still the day before), a card not yet come, a repeating task's next occurrence, a
move and a deletion of the same event in one request, writes Google lists already and ones it does not.
For I1 the card `show` gives is the one `show` gives over a calendar that lists what the overlay leaves.
"""

from datetime import date, datetime
from typing import Any, cast

from mamamemory.integrations.google_work import GoogleWork
from mamamemory.planning import schedule
from tests.redraw_all_world import (
    NEXT_WEEK,
    NOW,
    STALE_NEXT_WEEK,
    STALE_TODAY,
    STALE_TOMORROW,
    TASKS,
    TODAY,
    TOMORROW,
    WEEK,
    Calendar,
    Change,
    Ev,
    agenda,
    all_day,
    drawn,
    entry,
    redraw,
    shown,
    task,
    timed,
    utc,
    view,
)
from tests.row_press_world import config, rows
from tests.test_one_task_planning import make_session

ASKED = {
    "На сьогодні": "що в мене на сьогодні?",
    "На завтра": "що в мене на завтра?",
    "На цей тиждень": "що в мене на тиждень?",
    "На наступний тиждень": "що в мене на наступний тиждень?",
}


def show_now(source: dict[str, str], truth: Calendar, now: datetime) -> tuple[Any, str]:
    """The card and text `show` gives this request for the window of `source` over `truth`."""
    reply = schedule.show(
        make_session(), ASKED[source["title"]], calendar=cast(GoogleWork, truth), now=now, config=config()
    )
    assert reply.card is not None, reply.text
    return view(reply.card), reply.text


def row_ids(card: Any) -> list[str | None]:
    return [row[2] for _, section_rows in card[1] for row in section_rows]


def test_I1_a_redrawn_day_or_week_card_is_the_show_now_over_the_overlay_without_what_was_closed() -> None:
    doctor = timed("ev-doc", "Лікар", utc(11, 20, 14), utc(11, 20, 15), date(2026, 11, 20))
    fair = all_day("ev-fair", "Ярмарок", date(2026, 11, 21))
    notary = timed("ev-not", "Нотаріус", utc(11, 22, 9, 30), utc(11, 22, 10), date(2026, 11, 22))
    lunch = timed("ev-lun", "Обід", utc(11, 21, 11), utc(11, 21, 12), date(2026, 11, 21))
    lunch_later = timed("ev-lun", "Обід", utc(11, 21, 15), utc(11, 21, 16), date(2026, 11, 21))
    hair = timed("ev-hair", "Перукар", utc(11, 22, 8), utc(11, 22, 9), date(2026, 11, 22))
    soap = task("t-soap", "Купити мило", date(2026, 11, 21))
    flowers = task("t-fl", "Полити квіти", date(2026, 11, 22))

    cases: list[tuple[str, dict[str, str], datetime, Calendar, Calendar, set[str]]] = []

    # A week card shown on Monday, now Friday: a deleted task and a deleted event Google still lists, an
    # event moved within the window, an inserted event Calendar does not list yet.
    reread = Calendar(doctor, fair, lunch, notary, tasks=(soap, flowers)).wrote(
        ("delete_task", "t-soap", {"due": ""}),
        ("delete_event", "ev-doc", {}),
        ("move_event", "ev-lun", {"start": "2026-11-21T15:00:00+00:00", "end": "2026-11-21T16:00:00+00:00"}),
        (
            "insert_event",
            "ev-hair",
            {"title": "Перукар", "start": "2026-11-22T08:00:00+00:00", "end": "2026-11-22T09:00:00+00:00"},
        ),
    )
    truth = Calendar(fair, lunch_later, hair, notary, tasks=(flowers,))
    cases.append(("week, four writes", WEEK, NOW, reread, truth, {"t-soap", "ev-doc"}))

    # The same week in its last half hour (Sunday 23:30 Berlin): a task due that Sunday.
    reread = Calendar(notary, tasks=(soap, flowers)).wrote(("delete_task", "t-soap", {"due": ""}))
    truth = Calendar(notary, tasks=(flowers,))
    cases.append(("week, its last half hour", WEEK, utc(11, 22, 22, 30), reread, truth, {"t-soap"}))

    # A today card shown after local midnight, now 23:30Z (00:30 Saturday Berlin): Friday's task is not
    # Saturday's; an event moved and then deleted in the same request is gone.
    after_midnight = agenda("2026-11-21T00:10:00+01:00", "2026-11-22T00:00:00+01:00", "На сьогодні")
    friday_task = task("t-fri", "П'ятнична справа", date(2026, 11, 20))
    reread = Calendar(fair, lunch, tasks=(friday_task, soap, flowers)).wrote(
        ("move_event", "ev-lun", {"start": "2026-11-21T15:00:00+00:00", "end": "2026-11-21T16:00:00+00:00"}),
        ("delete_event", "ev-lun", {}),
        ("complete_task", "t-soap", {"due": "2026-11-21"}),
    )
    truth = Calendar(fair, tasks=(friday_task, flowers))
    cases.append(
        (
            "today after local midnight",
            after_midnight,
            utc(11, 20, 23, 30),
            reread,
            truth,
            {"ev-lun", "t-soap"},
        )
    )

    # «На завтра», not yet come: a repeating task completed in its occurrence of last week, whose next
    # occurrence (the same id, due Saturday) Google lists — it stays; a task Google lists with its old due
    # that this request moved into Saturday.
    weekly = task("t-wk", "Полити город", date(2026, 11, 21))
    moved_in = task("t-in", "Аптека", date(2026, 11, 26))
    reread = Calendar(fair, tasks=(weekly, moved_in)).wrote(
        ("complete_task", "t-wk", {"due": "2026-11-14"}), ("patch_task", "t-in", {"due": "2026-11-21"})
    )
    truth = Calendar(fair, tasks=(weekly, task("t-in", "Аптека", date(2026, 11, 21))))
    cases.append(("tomorrow, a next occurrence", TOMORROW, NOW, reread, truth, set()))

    # «На наступний тиждень», not yet come: an event inserted into it and a task deleted from it.
    dentist = timed("ev-den", "Стоматолог", utc(11, 24, 8), utc(11, 24, 9), date(2026, 11, 24))
    tuesday = task("t-tue", "Подзвонити сестрі", date(2026, 11, 24))
    thursday = task("t-thu", "Оплатити світло", date(2026, 11, 26))
    reread = Calendar(tasks=(tuesday, thursday)).wrote(
        (
            "insert_event",
            "ev-den",
            {"title": "Стоматолог", "start": "2026-11-24T08:00:00+00:00", "end": "2026-11-24T09:00:00+00:00"},
        ),
        ("delete_task", "t-thu", {"due": ""}),
    )
    truth = Calendar(dentist, tasks=(tuesday,))
    cases.append(("next week, an inserted event", NEXT_WEEK, NOW, reread, truth, {"t-thu"}))

    # The today card whose day lasts, the first window of the day already past its start.
    reread = Calendar(doctor, tasks=(task("t-doc", "Ліки", date(2026, 11, 20)),)).wrote(
        ("patch_task", "t-doc", {"title": "Ліки від тиску"})
    )
    truth = Calendar(doctor, tasks=(task("t-doc", "Ліки від тиску", date(2026, 11, 20)),))
    cases.append(("today, a renamed task", TODAY, NOW, reread, truth, set()))

    for name, source, now, calendar, truth_calendar, closed in cases:
        found = redraw(calendar, shown(source), now=now)
        card, text = drawn(found, "c1")
        expected_card, expected_text = show_now(source, truth_calendar, now)
        assert card == expected_card, name
        assert text == expected_text, name
        assert not closed & set(row_ids(card)), (name, card)


def stale(found: list[dict[str, Any]], card_id: str) -> tuple[set[str], dict[str, Any]]:
    one = entry(found, card_id)
    assert "card" not in one and "failed" not in one, one
    return set(one.get("drop", [])), dict(one.get("patch", {}))


def test_I3_no_agenda_card_stale_or_not_shows_what_this_request_closed_deleted_or_moved_out() -> None:
    events: list[Ev] = [
        timed("ev-del", "Перукар", utc(11, 20, 15), utc(11, 20, 16), date(2026, 11, 20)),
        timed("ev-out", "Ярмарок", utc(11, 21, 10), utc(11, 21, 11), date(2026, 11, 21)),
        timed("ev-same", "Обід", utc(11, 20, 14), utc(11, 20, 15), date(2026, 11, 20)),
        timed("ev-keep", "Нотаріус", utc(11, 22, 9, 30), utc(11, 22, 10), date(2026, 11, 22)),
    ]
    tasks = (
        task("t-a", "Купити мило", date(2026, 11, 20)),
        task("t-rep", "Finanzamt", date(2026, 11, 20)),
        task("t-move", "Аптека", date(2026, 11, 21)),
        task("t-keep", "Полити квіти", date(2026, 11, 21)),
    )
    writes: list[Change] = [
        ("delete_task", "t-a", {"due": ""}),
        ("complete_task", "t-rep", {"due": "2026-11-20"}),
        ("patch_task", "t-move", {"due": "2026-12-15"}),
        ("delete_event", "ev-del", {}),
        ("move_event", "ev-out", {"start": "2026-12-01T10:00:00+00:00", "end": "2026-12-01T11:00:00+00:00"}),
        ("move_event", "ev-same", {"start": "2026-11-20T16:00:00+00:00", "end": "2026-11-20T17:00:00+00:00"}),
    ]
    gone = {"t-a", "t-rep", "t-move", "ev-del", "ev-out"}
    sources = [STALE_TODAY, STALE_TOMORROW, STALE_NEXT_WEEK, TODAY, WEEK, TOMORROW]
    for order in (writes, list(reversed(writes))):
        found = redraw(Calendar(*events, tasks=tasks).wrote(*order), shown(*sources))

        for card_id in ("c1", "c2", "c3"):
            drop, patch = stale(found, card_id)
            assert gone <= drop, (card_id, drop)
            assert not gone & set(patch), (card_id, patch)
        # Yesterday's «На сьогодні»: the event moved into Friday is not on its day.
        assert "ev-same" in stale(found, "c1")[0]
        # «На завтра» whose day is today, Friday: the event moved within Friday is at its new time.
        assert stale(found, "c2")[1].get("ev-same") == {"time": "17:00"}
        assert "ev-same" not in stale(found, "c2")[0]
        # A stale week card: a moved event is dropped.
        assert "ev-same" in stale(found, "c3")[0]

        for card_id in ("c4", "c5", "c6"):
            card, text = drawn(found, card_id)
            assert not gone & set(row_ids(card)), (card_id, card)
            for title in ("Купити мило", "Finanzamt", "Аптека", "Перукар", "Ярмарок"):
                assert title not in text, (card_id, title, text)
        today_card, _ = drawn(found, "c4")
        assert ("17:00", "Обід", "ev-same") in [
            row for _, section_rows in today_card[1] for row in section_rows
        ]
        week_card, _ = drawn(found, "c5")
        assert ("П'ятниця, 20 листопада", [("17:00", "Обід", "ev-same")]) in week_card[1], week_card


def test_I4_a_redrawn_tasks_card_has_every_task_this_request_inserted_whatever_google_lists() -> None:
    seeds = ("insert_task", "tk-seeds", {"title": "купити насіння"})
    milk = ("insert_task", "tk-milk", {"title": "купити молоко"})
    cases: list[tuple[str, tuple[Any, ...], list[Change], list[str]]] = [
        ("Google lists nothing yet", (), [seeds], ["tk-seeds"]),
        (
            "Google lists the others only",
            (task("t-1", "Полити квіти"),),
            [seeds, milk],
            ["tk-seeds", "tk-milk"],
        ),
        (
            "Google caught up with one",
            (task("t-1", "Полити квіти"), task("tk-seeds", "купити насіння")),
            [seeds, milk],
            ["tk-seeds", "tk-milk"],
        ),
        (
            "an insert beside a deletion",
            (task("t-1", "Полити квіти"),),
            [("delete_task", "t-1", {"due": ""}), seeds],
            ["tk-seeds"],
        ),
        (
            "Google lists it under another title",
            (task("tk-seeds", "Купити насіння (Google)"),),
            [seeds],
            ["tk-seeds"],
        ),
    ]
    for name, reread, writes, inserted in cases:
        for sources in ([TASKS], [TASKS, WEEK], [TASKS, TASKS]):
            found = redraw(Calendar(tasks=reread).wrote(*writes), shown(*sources))
            for card_id in [f"c{n}" for n, s in enumerate(sources, start=1) if s == TASKS]:
                ids = [row[2] for row in rows(entry(found, card_id)["card"])]
                for task_id in inserted:
                    assert ids.count(task_id) == 1, (name, card_id, ids)
