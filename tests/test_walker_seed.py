"""Contract tests of slice walker-seed (`.engine/slices/walker-seed.md`): Seam 1 — the seeded «Лікар».

Written by the slice tester from the sealed contract and the public signatures only, without the code.
"""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from mamamemory import walker
from mamamemory.integrations.google_work import GoogleWork

BERLIN = ZoneInfo("Europe/Berlin")
NEW_YORK = ZoneInfo("America/New_York")
TASKS = {"Купити ліки", "Подзвонити нотаріусу"}


class Clock:
    def __init__(self, at: datetime) -> None:
        self.at = at

    def __call__(self) -> datetime:
        return self.at


def work(now: datetime, zone: str = "Europe/Berlin") -> GoogleWork:
    memory = walker.seeded(now, zone)
    return GoogleWork(memory, call_timeout_s=10, deadline=now + timedelta(days=1), now=Clock(now))


def rest_of_day(now: datetime, tz: ZoneInfo) -> tuple[datetime, datetime]:
    local = now.astimezone(tz)
    midnight = datetime(local.year, local.month, local.day, tzinfo=tz) + timedelta(days=1)
    return now, midnight


def shown(google: GoogleWork, start: datetime, end: datetime) -> list[tuple[str, object, object, date]]:
    return [(i.title, i.start, i.end, i.day) for i in google.list_agenda(start, end)]


def test_seam1_at_10_07_berlin_the_rest_of_today_shows_the_doctor_at_23_00_until_23_30() -> None:
    now = datetime(2026, 11, 18, 9, 7, tzinfo=UTC)
    assert shown(work(now), *rest_of_day(now, BERLIN)) == [
        (
            "Лікар",
            datetime(2026, 11, 18, 22, 0, tzinfo=UTC),
            datetime(2026, 11, 18, 22, 30, tzinfo=UTC),
            date(2026, 11, 18),
        )
    ]


def test_seam1_at_11_35_berlin_the_rest_of_today_shows_the_doctor_at_23_00_until_23_30() -> None:
    now = datetime(2026, 11, 18, 10, 35, tzinfo=UTC)
    assert shown(work(now), *rest_of_day(now, BERLIN)) == [
        (
            "Лікар",
            datetime(2026, 11, 18, 22, 0, tzinfo=UTC),
            datetime(2026, 11, 18, 22, 30, tzinfo=UTC),
            date(2026, 11, 18),
        )
    ]


def test_seam1_the_whole_berlin_day_has_only_the_23_00_doctor_not_the_old_10_00_one() -> None:
    now = datetime(2026, 11, 18, 9, 7, tzinfo=UTC)
    day = datetime(2026, 11, 18, tzinfo=BERLIN)
    assert shown(work(now), day, day + timedelta(days=1)) == [
        (
            "Лікар",
            datetime(2026, 11, 18, 22, 0, tzinfo=UTC),
            datetime(2026, 11, 18, 22, 30, tzinfo=UTC),
            date(2026, 11, 18),
        )
    ]


def test_seam1_the_hairdresser_stays_tomorrow_15_00_until_16_00_berlin() -> None:
    now = datetime(2026, 11, 18, 9, 7, tzinfo=UTC)
    day = datetime(2026, 11, 19, tzinfo=BERLIN)
    assert shown(work(now), day, day + timedelta(days=1)) == [
        (
            "Перукар",
            datetime(2026, 11, 19, 14, 0, tzinfo=UTC),
            datetime(2026, 11, 19, 15, 0, tzinfo=UTC),
            date(2026, 11, 19),
        )
    ]


def test_seam1_at_00_30_berlin_the_doctor_is_on_that_next_day_at_23_00() -> None:
    now = datetime(2026, 11, 18, 23, 30, tzinfo=UTC)
    assert shown(work(now), *rest_of_day(now, BERLIN)) == [
        (
            "Лікар",
            datetime(2026, 11, 19, 22, 0, tzinfo=UTC),
            datetime(2026, 11, 19, 22, 30, tzinfo=UTC),
            date(2026, 11, 19),
        )
    ]


def test_seam_the_doctor_is_at_23_00_in_the_given_zone_on_the_day_of_now_there() -> None:
    now = datetime(2026, 11, 18, 15, 0, tzinfo=UTC)  # 10:00 in New York (EST, UTC-5)
    assert shown(work(now, "America/New_York"), *rest_of_day(now, NEW_YORK)) == [
        (
            "Лікар",
            datetime(2026, 11, 19, 4, 0, tzinfo=UTC),
            datetime(2026, 11, 19, 4, 30, tzinfo=UTC),
            date(2026, 11, 18),
        )
    ]


def test_seam_the_two_open_tasks_stay_as_they_were() -> None:
    now = datetime(2026, 11, 18, 9, 7, tzinfo=UTC)
    tasks = work(now).list_open_tasks()
    assert len(tasks) == 2
    assert {t.title for t in tasks} == TASKS
