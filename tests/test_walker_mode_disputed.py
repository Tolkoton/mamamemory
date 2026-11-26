"""Disputed contract tests of the slice walker-mode: each rests on a question to the contract.

Written by the slice tester from the sealed contract `.engine/slices/walker-mode.md` and the public
signatures only. Sealed only after the slice planner answers the question each test names.
"""

from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from types import ModuleType

import pytest

from mamamemory.access import Session
from tests.walker_mode_world import TOKEN, berlin_day, entry_loader, no_credentials, seeded, work


@pytest.fixture
def load_main(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., ModuleType]]:
    yield from entry_loader(monkeypatch)


def test_q1_seeded_today_is_the_day_of_now_in_the_zone_not_in_utc() -> None:
    """Q1: 23:30 UTC on 2026-11-18 is 00:30 on 2026-11-19 in Berlin — «сьогодні» is the 19th.

    Superseded by walker-seed: «Лікар» at 23:00 Berlin (22:00 UTC) of that day.
    """
    now = datetime(2026, 11, 18, 23, 30, tzinfo=UTC)
    google = work(seeded(now), now)
    today = google.list_agenda(*berlin_day(2026, 11, 19))
    assert [(i.title, i.start, i.day) for i in today] == [
        ("Лікар", datetime(2026, 11, 19, 22, 0, tzinfo=UTC), date(2026, 11, 19))
    ]
    tomorrow = google.list_agenda(*berlin_day(2026, 11, 20))
    assert [(i.title, i.start) for i in tomorrow] == [("Перукар", datetime(2026, 11, 20, 14, 0, tzinfo=UTC))]
    assert google.list_agenda(*berlin_day(2026, 11, 18)) == []


def test_q2_main_reseeds_the_walker_emulator_when_a_new_day_starts_in_the_zone(
    load_main: Callable[..., ModuleType],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Q2: the day is read from the request's `started` and from `main._now` alike (both moved together).

    Superseded by e2e-seam-2: a new day reseeds `journey_data(seeded(started))` — the open tasks are the
    seeded two and «Finanzamt Umsatzsteuer, Miete», without the task added the day before.
    """
    main = load_main(WALKER_TOKEN=TOKEN)
    build = main.app.state.calendar
    walker_session = Session(account_id="walker", google_credentials=no_credentials)

    day1 = datetime(2026, 11, 18, 8, 0, tzinfo=UTC)
    monkeypatch.setattr(main, "_now", lambda: day1)
    first = build(walker_session, day1)
    first.insert_task("Перевірити пошту")
    assert [i.title for i in first.list_agenda(*berlin_day(2026, 11, 18))] == ["Лікар"]

    late_same_day = datetime(2026, 11, 18, 22, 30, tzinfo=UTC)
    monkeypatch.setattr(main, "_now", lambda: late_same_day)
    same = build(walker_session, late_same_day)
    assert "Перевірити пошту" in {t.title for t in same.list_open_tasks()}

    day2 = datetime(2026, 11, 18, 23, 30, tzinfo=UTC)
    monkeypatch.setattr(main, "_now", lambda: day2)
    second = build(walker_session, day2)
    assert sorted(t.title for t in second.list_open_tasks()) == sorted(
        ["Купити ліки", "Подзвонити нотаріусу", "Finanzamt Umsatzsteuer, Miete"]
    )
    shown = second.list_agenda(*berlin_day(2026, 11, 19))
    assert [(i.title, i.start) for i in shown] == [("Лікар", datetime(2026, 11, 19, 22, 0, tzinfo=UTC))]
