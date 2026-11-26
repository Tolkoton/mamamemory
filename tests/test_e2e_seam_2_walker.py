"""Contract tests of the slice e2e-seam-2 in the walker's emulator (Seam 4 and I2): the test data of
J-2 Q2 — the second «Перукар» the day after tomorrow 10:00–11:00 and the monthly «Finanzamt Umsatzsteuer,
Miete» due the first of next month — and the repeat: a DELETE or a PATCH `status: completed` of the open one
puts a new one of the same name a month later, with a new id; over one already done there is none.

Written by the slice tester from the sealed contract `.engine/slices/e2e-seam-2.md` («Seam (contract)»,
«Hardest seams», «Invariants») and the public signatures, without the code. The emulator is used as
`GoogleWork` uses it (`walker_mode_world.work`) and by raw requests where the contract names the request.
Every date is written by hand; Europe/Berlin is UTC+1 in winter, UTC+2 from 28 March 2027.
"""

from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime
from types import ModuleType
from typing import Any

import pytest

from mamamemory import walker
from mamamemory.access import Session
from mamamemory.integrations.google_work import TASKS_URL, GoogleWork, TaskItem
from tests.walker_mode_world import NOW, TOKEN, berlin_day, entry_loader, no_credentials, work

FIN = "Finanzamt Umsatzsteuer, Miete"
HAIRDRESSER = "Перукар"
SEEDED_TASKS = {"Купити ліки", "Подзвонити нотаріусу"}
GOOGLE_TASK_FIELDS = {
    "kind",
    "id",
    "etag",
    "title",
    "updated",
    "selfLink",
    "parent",
    "position",
    "notes",
    "status",
    "due",
    "completed",
    "deleted",
    "hidden",
    "links",
    "webViewLink",
    "assignmentInfo",
}
"""The fields of a task resource of the Google Tasks API, by hand: Google shows no repeat."""
DUE_AFTER = [
    date(2026, 12, 1),
    date(2027, 1, 1),
    date(2027, 2, 1),
    date(2027, 3, 1),
    date(2027, 4, 1),
    date(2027, 5, 1),
    date(2027, 6, 1),
    date(2027, 7, 1),
    date(2027, 8, 1),
    date(2027, 9, 1),
    date(2027, 10, 1),
    date(2027, 11, 1),
    date(2027, 12, 1),
    date(2028, 1, 1),
]
"""`DUE_AFTER[k]`: the term of the open Finanzamt seeded on 18 November 2026 after k actions on it."""


@pytest.fixture
def load_main(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., ModuleType]]:
    yield from entry_loader(monkeypatch)


def journey(now: datetime = NOW) -> Any:
    return walker.journey_data(walker.seeded(now))


def open_fin(google: GoogleWork) -> list[TaskItem]:
    return [t for t in google.list_open_tasks() if t.title == FIN]


def only_open_fin(google: GoogleWork) -> TaskItem:
    found = open_fin(google)
    assert len(found) == 1, found
    return found[0]


def all_tasks(memory: Any) -> list[dict[str, Any]]:
    """Every task the emulator answers when completed ones are asked for too."""
    resp = memory.request(
        "GET", TASKS_URL, params={"showCompleted": "true", "showHidden": "true"}, timeout=10
    )
    assert resp.status_code == 200, resp.status_code
    items: list[dict[str, Any]] = resp.json().get("items", [])
    return items


def hairdressers(google: GoogleWork, day: tuple[datetime, datetime]) -> list[tuple[datetime | None, Any]]:
    return [(i.start, i.end) for i in google.list_agenda(*day) if i.title == HAIRDRESSER]


def delete(memory: Any, task_id: str) -> None:
    resp = memory.request("DELETE", f"{TASKS_URL}/{task_id}", timeout=10)
    assert resp.status_code < 300, resp.status_code


def complete(memory: Any, task_id: str) -> None:
    resp = memory.request("PATCH", f"{TASKS_URL}/{task_id}", json={"status": "completed"}, timeout=10)
    assert resp.status_code < 300, resp.status_code


def utc(year: int, month: int, day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


# --- the test data ----------------------------------------------------------------------------------------


def test_seam4_journey_data_adds_the_second_hairdresser_the_day_after_tomorrow_10_to_11() -> None:
    # NOW is Wednesday 18 November 2026, 09:00 Berlin: the seeded one tomorrow at 15:00, ours the day after.
    google = work(journey())
    assert hairdressers(google, berlin_day(2026, 11, 19)) == [(utc(2026, 11, 19, 14), utc(2026, 11, 19, 15))]
    assert hairdressers(google, berlin_day(2026, 11, 20)) == [(utc(2026, 11, 20, 9), utc(2026, 11, 20, 10))]
    assert [i.title for i in google.list_agenda(*berlin_day(2026, 11, 18))] == ["Лікар"]

    # The day after tomorrow of the walker's day in Berlin: past midnight there, across a month, a year and
    # both changes of the clock (10:00 Berlin is 08:00 UTC in summer time).
    cases = [
        (utc(2026, 11, 18, 23, 30), berlin_day(2026, 11, 21), (utc(2026, 11, 21, 9), utc(2026, 11, 21, 10))),
        (utc(2026, 11, 29, 12), berlin_day(2026, 12, 1), (utc(2026, 12, 1, 9), utc(2026, 12, 1, 10))),
        (utc(2026, 12, 30, 12), berlin_day(2027, 1, 1), (utc(2027, 1, 1, 9), utc(2027, 1, 1, 10))),
        (utc(2027, 3, 26, 12), berlin_day(2027, 3, 28), (utc(2027, 3, 28, 8), utc(2027, 3, 28, 9))),
        (utc(2026, 10, 23, 12), berlin_day(2026, 10, 25), (utc(2026, 10, 25, 9), utc(2026, 10, 25, 10))),
    ]
    for now, day, expected in cases:
        assert hairdressers(work(journey(now), now), day) == [expected], (now, day)


def test_seam4_journey_data_adds_the_monthly_finanzamt_due_the_first_of_next_month() -> None:
    google = work(journey())
    assert sorted(t.title for t in google.list_open_tasks()) == sorted(SEEDED_TASKS | {FIN})
    assert only_open_fin(google).due == date(2026, 12, 1)

    # Next month of the walker's day in Berlin: from the first of a month, in December, past midnight there.
    cases = [
        (utc(2026, 11, 1, 9), date(2026, 12, 1)),
        (utc(2026, 12, 15, 9), date(2027, 1, 1)),
        (utc(2026, 12, 31, 22), date(2027, 1, 1)),
        (utc(2026, 11, 30, 23, 30), date(2027, 1, 1)),
        (utc(2027, 1, 31, 12), date(2027, 2, 1)),
    ]
    for now, due in cases:
        assert only_open_fin(work(journey(now), now)).due == due, now


def test_seam4_the_repeat_mark_is_not_in_the_answers_of_the_api() -> None:
    memory = journey()
    found = [t for t in all_tasks(memory) if t.get("title") == FIN]
    assert len(found) == 1, found
    assert set(found[0]) <= GOOGLE_TASK_FIELDS, sorted(set(found[0]) - GOOGLE_TASK_FIELDS)
    complete(memory, str(found[0]["id"]))
    for item in all_tasks(memory):
        assert set(item) <= GOOGLE_TASK_FIELDS, (item.get("title"), sorted(set(item) - GOOGLE_TASK_FIELDS))


# --- the repeat -------------------------------------------------------------------------------------------


def test_seam4_deleting_the_open_finanzamt_puts_exactly_one_a_month_later_with_a_new_id() -> None:
    memory = journey()
    google = work(memory)
    seeded_fin = only_open_fin(google)
    assert google.delete_task(seeded_fin.id) is True

    after = only_open_fin(google)
    assert after.due == date(2027, 1, 1)
    assert after.id != seeded_fin.id
    assert seeded_fin.id not in {str(t.get("id")) for t in all_tasks(memory)}
    assert sorted(t.title for t in google.list_open_tasks()) == sorted(SEEDED_TASKS | {FIN})


def test_seam4_marking_the_open_finanzamt_done_puts_exactly_one_a_month_later_and_keeps_the_done_one() -> (
    None
):
    memory = journey()
    google = work(memory)
    seeded_fin = only_open_fin(google)
    google.complete_task(seeded_fin.id)

    after = only_open_fin(google)
    assert after.due == date(2027, 1, 1)
    assert after.id != seeded_fin.id
    done = [t for t in all_tasks(memory) if t.get("id") == seeded_fin.id]
    assert len(done) == 1, done
    assert done[0].get("title") == FIN and done[0].get("status") == "completed", done
    assert sorted(t.title for t in google.list_open_tasks()) == sorted(SEEDED_TASKS | {FIN})


def test_seam4_twice_in_a_row_moves_the_term_another_month() -> None:
    for first, second in (
        ("delete", "delete"),
        ("complete", "complete"),
        ("delete", "complete"),
        ("complete", "delete"),
    ):
        memory = journey()
        google = work(memory)
        ids = []
        for act in (first, second):
            current = only_open_fin(google)
            ids.append(current.id)
            if act == "delete":
                assert google.delete_task(current.id) is True
            else:
                google.complete_task(current.id)
        last = only_open_fin(google)
        assert last.due == date(2027, 2, 1), (first, second, last)
        assert last.id not in ids, (first, second, ids, last)


def test_seam4_over_a_finanzamt_already_done_there_is_no_new_one() -> None:
    memory = journey()
    google = work(memory)
    seeded_fin = only_open_fin(google)
    complete(memory, seeded_fin.id)
    next_one = only_open_fin(google)
    assert next_one.due == date(2027, 1, 1)

    # PATCH `status: completed` of the one already done adds nothing.
    complete(memory, seeded_fin.id)
    assert only_open_fin(google) == next_one
    assert len([t for t in all_tasks(memory) if t.get("title") == FIN]) == 2

    # DELETE of the one already done takes it away and adds nothing.
    delete(memory, seeded_fin.id)
    assert only_open_fin(google) == next_one
    assert [t.get("id") for t in all_tasks(memory) if t.get("title") == FIN] == [next_one.id]


def test_seam4_an_ordinary_task_does_not_come_back() -> None:
    memory = journey()
    google = work(memory)
    medicine = next(t for t in google.list_open_tasks() if t.title == "Купити ліки")
    notary = next(t for t in google.list_open_tasks() if t.title == "Подзвонити нотаріусу")
    assert google.delete_task(medicine.id) is True
    google.complete_task(notary.id)
    assert [t.title for t in google.list_open_tasks()] == [FIN]
    assert only_open_fin(google).due == date(2026, 12, 1)
    assert sorted(str(t.get("title")) for t in all_tasks(memory)) == sorted([FIN, "Подзвонити нотаріусу"])


def test_seam4_seeded_without_journey_data_has_neither_finanzamt_nor_the_second_hairdresser() -> None:
    memory = walker.seeded(NOW)
    google = work(memory)
    assert {t.title for t in google.list_open_tasks()} == SEEDED_TASKS
    assert hairdressers(google, berlin_day(2026, 11, 20)) == []
    assert hairdressers(google, berlin_day(2026, 11, 19)) == [(utc(2026, 11, 19, 14), utc(2026, 11, 19, 15))]
    medicine = next(t for t in google.list_open_tasks() if t.title == "Купити ліки")
    assert google.delete_task(medicine.id) is True
    assert {t.title for t in google.list_open_tasks()} == {"Подзвонити нотаріусу"}


def test_seam4_main_seeds_the_walker_with_journey_data_and_again_on_a_new_berlin_day(
    load_main: Callable[..., ModuleType],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    main = load_main(WALKER_TOKEN=TOKEN)
    build = main.app.state.calendar
    walker_session = Session(account_id="walker", google_credentials=no_credentials)

    day1 = utc(2026, 11, 18, 8)
    monkeypatch.setattr(main, "_now", lambda: day1)
    first = build(walker_session, day1)
    assert sorted(t.title for t in first.list_open_tasks()) == sorted(SEEDED_TASKS | {FIN})
    assert only_open_fin(first).due == date(2026, 12, 1)
    assert hairdressers(first, berlin_day(2026, 11, 20)) == [(utc(2026, 11, 20, 9), utc(2026, 11, 20, 10))]
    assert first.delete_task(only_open_fin(first).id) is True

    later = utc(2026, 11, 18, 22, 30)
    monkeypatch.setattr(main, "_now", lambda: later)
    same_day = build(walker_session, later)
    assert only_open_fin(same_day).due == date(2027, 1, 1)

    day2 = utc(2026, 11, 18, 23, 30)
    monkeypatch.setattr(main, "_now", lambda: day2)
    second = build(walker_session, day2)
    assert sorted(t.title for t in second.list_open_tasks()) == sorted(SEEDED_TASKS | {FIN})
    assert only_open_fin(second).due == date(2026, 12, 1)
    assert hairdressers(second, berlin_day(2026, 11, 21)) == [(utc(2026, 11, 21, 9), utc(2026, 11, 21, 10))]


# --- I2 ---------------------------------------------------------------------------------------------------


def test_I2_after_any_deletes_and_completions_one_open_finanzamt_as_many_months_later_as_actions_on_it() -> (
    None
):
    """`D` deletes and `C` marks done the open one; `x` deletes and `X` marks done again the oldest one
    already done — those two make no new one and are not counted."""
    sequences = [
        "",
        "D",
        "C",
        "DD",
        "CC",
        "DC",
        "CD",
        "Cx",
        "CX",
        "CXx",
        "CxD",
        "CXC",
        "CCXxXx",
        "CxCXD",
        "DCDCDCDCDCDCD",
        "CCCCCCCCCCCCC",
        "CXCXCXCXCXCXCX",
    ]
    for sequence in sequences:
        memory = journey()
        google = work(memory)
        done: list[str] = []
        actions = 0
        for step, op in enumerate(sequence):
            if op in "DC":
                current = only_open_fin(google)
                if op == "D":
                    delete(memory, current.id)
                else:
                    complete(memory, current.id)
                    done.append(current.id)
                actions += 1
            elif op == "x":
                delete(memory, done.pop(0))
            else:
                complete(memory, done[0])
            found = open_fin(google)
            assert len(found) == 1, (sequence, step, found)
            assert found[0].due == DUE_AFTER[actions], (sequence, step, found[0].due)
        assert len(open_fin(google)) == 1, sequence
        assert only_open_fin(google).due == DUE_AFTER[sequence.count("D") + sequence.count("C")], sequence
