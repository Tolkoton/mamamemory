"""Contract tests of the slice redraw-all in `integrations.google_work`: `GoogleWork.event_changes` — one
entry with its fields per successful event write — and `GoogleWork.task_inserts` — one entry with the title
per successful `insert_task`.

Written by the slice tester from the sealed contract `.engine/slices/redraw-all.md`, without the code. A real
`AuthorizedSession` carries the calls over the stand-in transport of `tests.test_google_writes`. A time of an
entry is read back with `datetime.fromisoformat`: the contract fixes «ISO з поясом переданого `datetime`»,
that is the instant and the offset that were passed, not one way of spelling them.
"""

from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from tests.row_press_world import new
from tests.test_google_writes import GONE_404, answer, event, google

BERLIN_OFFSET = timezone(timedelta(hours=1))


def one(status: int, body: dict[str, Any] | None = None) -> tuple[Any, Any]:
    work, transport = google(answer(status, body))
    return work, transport


def same_moment(value: str, passed: datetime) -> None:
    """`value` is ISO with an offset, the instant and the offset of `passed`."""
    read = datetime.fromisoformat(value)
    assert read.tzinfo is not None, value
    assert read == passed, (value, passed)
    assert read.utcoffset() == passed.utcoffset(), (value, passed)


def test_insert_event_records_its_id_title_start_and_end_as_passed_not_googles_answer() -> None:
    start = datetime(2026, 11, 20, 15, 0, tzinfo=BERLIN_OFFSET)
    end = datetime(2026, 11, 20, 16, 0, tzinfo=BERLIN_OFFSET)
    googles = event(
        "ev-new", "Лікар (Google)", {"dateTime": "2026-11-20T14:00:00Z"}, {"dateTime": "2026-11-20T15:00:00Z"}
    )
    work, transport = one(200, googles)
    work.insert_event("ev-new", "Лікар", start, end)
    found = new(work, "event_changes")
    assert len(found) == 1, found
    operation, event_id, fields = found[0]
    assert (operation, event_id) == ("insert_event", "ev-new")
    assert set(fields) == {"title", "start", "end"}, fields
    assert fields["title"] == "Лікар"
    same_moment(fields["start"], start)
    same_moment(fields["end"], end)
    assert len(transport.sent) == 1, "a new call of Google for the entry"


def test_insert_event_409_already_there_records_the_same_fields() -> None:
    start = datetime(2026, 11, 20, 14, 0, tzinfo=UTC)
    end = datetime(2026, 11, 20, 14, 30, tzinfo=UTC)
    work, transport = one(
        409, {"error": {"code": 409, "message": "The requested identifier already exists."}}
    )
    work.insert_event("ev-new", "Лікар", start, end)
    found = new(work, "event_changes")
    assert len(found) == 1, found
    operation, event_id, fields = found[0]
    assert (operation, event_id) == ("insert_event", "ev-new")
    assert fields["title"] == "Лікар"
    same_moment(fields["start"], start)
    same_moment(fields["end"], end)
    assert len(transport.sent) == 1


def test_move_event_records_the_new_start_and_end_as_passed_and_a_404_records_nothing() -> None:
    start = datetime(2026, 11, 20, 14, 0, tzinfo=UTC)
    end = datetime(2026, 11, 20, 15, 0, tzinfo=UTC)
    moved = event(
        "ev-2", "Лікар", {"dateTime": "2026-11-20T10:00:00+01:00"}, {"dateTime": "2026-11-20T11:00:00+01:00"}
    )
    work, transport = one(200, moved)
    assert work.move_event("ev-2", start, end) is True
    found = new(work, "event_changes")
    assert len(found) == 1, found
    operation, event_id, fields = found[0]
    assert (operation, event_id) == ("move_event", "ev-2")
    assert set(fields) == {"start", "end"}, fields
    same_moment(fields["start"], start)
    same_moment(fields["end"], end)
    assert len(transport.sent) == 1

    work, _ = one(*GONE_404)
    assert work.move_event("ev-gone", start, end) is False
    assert new(work, "event_changes") == []


def test_delete_event_records_its_id_with_no_fields_and_a_404_records_nothing() -> None:
    work, _ = one(204)
    assert work.delete_event("ev-1") is True
    assert new(work, "event_changes") == [("delete_event", "ev-1", {})]
    work, _ = one(*GONE_404)
    assert work.delete_event("ev-gone") is False
    assert new(work, "event_changes") == []


def test_event_changes_are_apart_from_changes_and_task_inserts_start_empty() -> None:
    work, _ = one(204)
    assert new(work, "event_changes") == []
    assert new(work, "task_inserts") == []
    assert work.delete_event("ev-1") is True
    assert new(work, "changes") == [("delete_event", "ev-1", {})]
    assert new(work, "task_inserts") == []


def test_insert_task_records_its_id_and_the_title_as_passed() -> None:
    work, _ = one(
        200,
        {"kind": "tasks#task", "id": "tk-new", "title": "Купити насіння (Google)", "status": "needsAction"},
    )
    assert work.insert_task("купити насіння") == "tk-new"
    assert new(work, "task_inserts") == [("insert_task", "tk-new", {"title": "купити насіння"})]
    assert new(work, "changes") == [("insert_task", "tk-new", {})]
    assert new(work, "event_changes") == []
