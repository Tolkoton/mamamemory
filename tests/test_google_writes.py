"""Contract tests of the writes and searches of `integrations.google_work` on a stand-in transport
(slice google-writes, Seam 1-3 and I1).

Written by the slice tester from the sealed contract `.engine/slices/google-writes.md`, without the code.
A real `AuthorizedSession` carries the calls; the S3 adapter answers them on both Google hosts and records
method, URL, parameters and body. The stand-in Calendar tells the zone three ways that agree (the timezone
setting, the list's `timeZone`, the offset of each `dateTime`).
"""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
import requests
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.credentials import Credentials

from mamamemory.integrations.google_work import AgendaItem, DeadlinePassed, GoogleWork, TaskItem
from tests.test_one_task_google_work import (
    CALL_TIMEOUT_S,
    T0,
    Answer,
    Clock,
    Transport,
    body_of,
    path,
    query,
)

TASKS_PATH = "/tasks/v1/lists/@default/tasks"
EVENTS_PATH = "/calendar/v3/calendars/primary/events"
BERLIN = "Europe/Berlin"
TIME_MIN = datetime(2026, 11, 15, 23, 0, tzinfo=UTC)
TIME_MAX = datetime(2026, 11, 22, 23, 0, tzinfo=UTC)
GONE_404: Answer = (404, {"error": {"code": 404, "message": "Not Found"}})
GONE_410: Answer = (410, {"error": {"code": 410, "message": "Resource has been deleted"}})
BROKEN_500: Answer = (500, {"error": {"code": 500, "message": "Backend Error"}})


def google(
    route: Callable[[requests.PreparedRequest], Answer], clock: Clock | None = None
) -> tuple[GoogleWork, Transport]:
    transport = Transport(route)
    session = AuthorizedSession(Credentials("at-test"))
    session.mount("https://tasks.googleapis.com/", transport)
    session.mount("https://www.googleapis.com/", transport)
    work = GoogleWork(
        session, call_timeout_s=CALL_TIMEOUT_S, deadline=T0 + timedelta(seconds=60), now=clock or Clock(T0)
    )
    return work, transport


def answer(status: int, body: dict[str, Any] | None = None) -> Callable[[requests.PreparedRequest], Answer]:
    return lambda request: (status, body or {})


def task(task_id: str, title: str) -> dict[str, str]:
    return {"kind": "tasks#task", "id": task_id, "title": title, "status": "needsAction"}


def tasks_list(*items: dict[str, str]) -> Callable[[requests.PreparedRequest], Answer]:
    return lambda request: (200, {"kind": "tasks#tasks", "items": list(items)})


def event(
    event_id: str, summary: str, start: dict[str, str], end: dict[str, str], **extra: Any
) -> dict[str, Any]:
    return {"id": event_id, "status": "confirmed", "summary": summary, "start": start, "end": end, **extra}


def at(local: str) -> dict[str, str]:
    return {"dateTime": local}


def calendar(pages: list[list[dict[str, Any]]]) -> tuple[GoogleWork, Transport]:
    """Berlin; the events list answers `pages` one after another, chained by `nextPageToken`."""

    def route(request: requests.PreparedRequest) -> Answer:
        if path(request).endswith("/settings/timezone"):
            return 200, {"kind": "calendar#setting", "id": "timezone", "value": BERLIN}
        number = int(query(request).get("pageToken", ["0"])[0])
        page: dict[str, Any] = {"timeZone": BERLIN, "items": pages[number]}
        if number + 1 < len(pages):
            page["nextPageToken"] = str(number + 1)
        return 200, page

    return google(route)


def event_requests(transport: Transport) -> list[requests.PreparedRequest]:
    return [r for r in transport.sent if path(r) == EVENTS_PATH]


def utc(value: str) -> datetime:
    moment = datetime.fromisoformat(value)
    assert moment.utcoffset() == timedelta(0), f"{value!r} is not in UTC"
    return moment


# ------------------------------------------------------------------ delete_task


def test_seam1_delete_task_sends_delete_to_the_task_and_204_is_true() -> None:
    work, transport = google(answer(204))
    assert work.delete_task("tk-7") is True
    assert [r.method for r in transport.sent] == ["DELETE"]
    assert path(transport.sent[0]) == f"{TASKS_PATH}/tk-7"


def test_seam2_delete_task_404_is_false() -> None:
    work, transport = google(answer(*GONE_404))
    assert work.delete_task("tk-gone") is False
    assert [r.method for r in transport.sent] == ["DELETE"]


# ------------------------------------------------------------------ patch_task


def test_seam1_patch_task_due_sends_only_due_at_midnight_z_and_is_true() -> None:
    work, transport = google(answer(200, task("tk-7", "оплатити світло")))
    assert work.patch_task("tk-7", due=date(2026, 11, 20)) is True
    assert [r.method for r in transport.sent] == ["PATCH"]
    request = transport.sent[0]
    assert path(request) == f"{TASKS_PATH}/tk-7"
    assert body_of(request) == {"due": "2026-11-20T00:00:00.000Z"}


def test_patch_task_sends_only_the_fields_named() -> None:
    work, transport = google(answer(200, task("tk-7", "оплатити газ")))
    assert work.patch_task("tk-7", title="оплатити газ") is True
    assert body_of(transport.sent[0]) == {"title": "оплатити газ"}
    work, transport = google(answer(200, task("tk-7", "оплатити газ")))
    assert work.patch_task("tk-7", title="оплатити газ", due=date(2026, 12, 1)) is True
    assert body_of(transport.sent[0]) == {"title": "оплатити газ", "due": "2026-12-01T00:00:00.000Z"}
    assert [r.method for r in transport.sent] == ["PATCH"]


def test_patch_task_without_any_field_is_value_error() -> None:
    work, _ = google(answer(200, task("tk-7", "оплатити світло")))
    with pytest.raises(ValueError):
        work.patch_task("tk-7")


def test_seam2_patch_task_404_is_false() -> None:
    work, transport = google(answer(*GONE_404))
    assert work.patch_task("tk-gone", title="оплатити газ") is False
    assert [r.method for r in transport.sent] == ["PATCH"]


# ------------------------------------------------------------------ move_event


def test_seam1_move_event_patches_start_and_end_in_utc_without_updates_and_is_true() -> None:
    berlin = ZoneInfo(BERLIN)
    start = datetime(2026, 11, 20, 10, 0, tzinfo=berlin)  # 09:00 UTC
    end = datetime(2026, 11, 20, 11, 30, tzinfo=berlin)  # 10:30 UTC
    work, transport = google(
        answer(200, event("ev-1", "Лікар", at("2026-11-20T10:00:00+01:00"), at("2026-11-20T11:30:00+01:00")))
    )
    assert work.move_event("ev-1", start, end) is True
    assert [r.method for r in transport.sent] == ["PATCH"]
    request = transport.sent[0]
    assert path(request) == f"{EVENTS_PATH}/ev-1"
    assert query(request).get("sendUpdates") == ["none"]
    body = body_of(request)
    assert set(body) == {"start", "end"}
    assert utc(body["start"]["dateTime"]) == datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
    assert utc(body["end"]["dateTime"]) == datetime(2026, 11, 20, 10, 30, tzinfo=UTC)


def test_seam2_move_event_404_and_410_are_false() -> None:
    start = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
    end = datetime(2026, 11, 20, 10, 0, tzinfo=UTC)
    for gone in (GONE_404, GONE_410):
        work, transport = google(answer(*gone))
        assert work.move_event("ev-gone", start, end) is False, gone[0]
        assert [r.method for r in transport.sent] == ["PATCH"]


# ------------------------------------------------------------------ delete_event


def test_seam1_delete_event_sends_delete_without_updates_and_is_true() -> None:
    work, transport = google(answer(204))
    assert work.delete_event("ev-1") is True
    assert [r.method for r in transport.sent] == ["DELETE"]
    request = transport.sent[0]
    assert path(request) == f"{EVENTS_PATH}/ev-1"
    assert query(request).get("sendUpdates") == ["none"]


def test_seam2_delete_event_404_and_410_are_false() -> None:
    for gone in (GONE_404, GONE_410):
        work, transport = google(answer(*gone))
        assert work.delete_event("ev-gone") is False, gone[0]
        assert [r.method for r in transport.sent] == ["DELETE"]


# ------------------------------------------------------------------ errors and the deadline


def test_seam2_other_http_errors_raise() -> None:
    start = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
    end = datetime(2026, 11, 20, 10, 0, tzinfo=UTC)
    calls: list[Callable[[GoogleWork], object]] = [
        lambda w: w.delete_task("tk-7"),
        lambda w: w.patch_task("tk-7", title="оплатити газ"),
        lambda w: w.move_event("ev-1", start, end),
        lambda w: w.delete_event("ev-1"),
        lambda w: w.find_events("лікар", TIME_MIN, TIME_MAX),
    ]
    for call in calls:
        work, transport = google(answer(*BROKEN_500))
        with pytest.raises(requests.exceptions.HTTPError):
            call(work)
        assert transport.sent, "the call reached Google"


def test_seam2_deadline_passed_raises_before_any_request() -> None:
    late = Clock(T0 + timedelta(seconds=120))  # past the deadline T0 + 60 s
    start = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
    end = datetime(2026, 11, 20, 10, 0, tzinfo=UTC)
    calls: list[Callable[[GoogleWork], object]] = [
        lambda w: w.find_tasks("світло"),
        lambda w: w.find_events("лікар", TIME_MIN, TIME_MAX),
        lambda w: w.delete_task("tk-7"),
        lambda w: w.patch_task("tk-7", due=date(2026, 11, 20)),
        lambda w: w.move_event("ev-1", start, end),
        lambda w: w.delete_event("ev-1"),
    ]
    for call in calls:
        work, transport = google(answer(200, {"items": []}), late)
        with pytest.raises(DeadlinePassed):
            call(work)
        assert transport.sent == [], "no call is sent once the deadline has passed"


# ------------------------------------------------------------------ find_events


def test_seam1_find_events_sends_no_q_single_events_by_start_and_reads_every_page() -> None:
    # superseded by match-words: no `q` is sent; the window is read whole and filtered by `matching.matches`
    work, transport = calendar(
        [
            [event("ev-1", "Лікар", at("2026-11-16T10:00:00+01:00"), at("2026-11-16T10:30:00+01:00"))],
            [
                event(
                    "ev-3", "Випити ліки", at("2026-11-17T08:00:00+01:00"), at("2026-11-17T08:05:00+01:00")
                ),
                event(
                    "ev-2", "Лікар зубний", at("2026-11-18T09:00:00+01:00"), at("2026-11-18T10:00:00+01:00")
                ),
            ],
        ]
    )
    found = work.find_events("лікар", TIME_MIN, TIME_MAX)
    assert [(f.id, f.title, f.start, f.end) for f in found] == [
        (
            "ev-1",
            "Лікар",
            datetime(2026, 11, 16, 9, 0, tzinfo=UTC),
            datetime(2026, 11, 16, 9, 30, tzinfo=UTC),
        ),
        (
            "ev-2",
            "Лікар зубний",
            datetime(2026, 11, 18, 8, 0, tzinfo=UTC),
            datetime(2026, 11, 18, 9, 0, tzinfo=UTC),
        ),
    ]
    sent = event_requests(transport)
    assert len(sent) == 2
    assert [query(r).get("pageToken") for r in sent] == [None, ["1"]]
    for request in sent:
        assert request.method == "GET"
        q = query(request)
        assert "q" not in q, q
        assert q["singleEvents"] == ["true"]
        assert q["orderBy"] == ["startTime"]
        assert datetime.fromisoformat(q["timeMin"][0]) == TIME_MIN
        assert datetime.fromisoformat(q["timeMax"][0]) == TIME_MAX


def test_find_events_keeps_only_live_events_whose_title_holds_the_text_in_any_case() -> None:
    work, _ = calendar(
        [
            [
                event(
                    "ev-1", "ЛІКАР Іваненко", at("2026-11-16T10:00:00+01:00"), at("2026-11-16T10:30:00+01:00")
                ),
                event(
                    "ev-2",
                    "Аналізи",
                    at("2026-11-17T08:00:00+01:00"),
                    at("2026-11-17T08:30:00+01:00"),
                    description="направлення від лікаря",
                ),
                event(
                    "ev-3",
                    "Лікар повторно",
                    at("2026-11-18T10:00:00+01:00"),
                    at("2026-11-18T10:30:00+01:00"),
                    status="cancelled",
                ),
            ],
            [
                {"id": "ev-4", "status": "cancelled"},
                event("ev-5", "до лікаря", at("2026-11-19T12:00:00+01:00"), at("2026-11-19T13:00:00+01:00")),
            ],
        ]
    )
    found = work.find_events("Лікар", TIME_MIN, TIME_MAX)
    assert [(f.id, f.title) for f in found] == [("ev-1", "ЛІКАР Іваненко"), ("ev-5", "до лікаря")]


def test_find_events_empty_or_blank_text_is_empty_without_a_call() -> None:
    for text in ("", "   "):
        work, transport = calendar(
            [[event("ev-1", "Лікар", at("2026-11-16T10:00:00+01:00"), at("2026-11-16T10:30:00+01:00"))]]
        )
        assert work.find_events(text, TIME_MIN, TIME_MAX) == [], repr(text)
        assert transport.sent == [], repr(text)


# ------------------------------------------------------------------ AgendaItem


def test_seam3_list_agenda_timed_event_has_its_id_and_end_in_utc() -> None:
    work, _ = calendar(
        [[event("ev-9", "Нічний рейс", at("2026-11-16T00:30:00+01:00"), at("2026-11-16T02:15:00+01:00"))]]
    )
    found = work.list_agenda(TIME_MIN, TIME_MAX)
    assert found == [
        AgendaItem(
            "Нічний рейс",
            datetime(2026, 11, 15, 23, 30, tzinfo=UTC),
            date(2026, 11, 16),
            False,
            id="ev-9",
            end=datetime(2026, 11, 16, 1, 15, tzinfo=UTC),
        )
    ]
    end = found[0].end
    assert end is not None and end.utcoffset() == timedelta(0)


def test_seam3_list_agenda_all_day_event_has_its_id_and_no_end() -> None:
    work, _ = calendar([[event("ev-8", "Відпустка", {"date": "2026-11-18"}, {"date": "2026-11-21"})]])
    assert work.list_agenda(TIME_MIN, TIME_MAX) == [
        AgendaItem("Відпустка", None, date(2026, 11, 18), True, id="ev-8", end=None)
    ]


def test_seam3_agenda_item_made_without_id_and_end_still_works() -> None:
    item = AgendaItem("Лікар", datetime(2026, 11, 16, 9, 0, tzinfo=UTC), date(2026, 11, 16), False)
    assert (item.title, item.start, item.day, item.all_day) == (
        "Лікар",
        datetime(2026, 11, 16, 9, 0, tzinfo=UTC),
        date(2026, 11, 16),
        False,
    )
    assert item.id == ""
    assert item.end is None
    all_day = AgendaItem("Відпустка", None, date(2026, 11, 18), True)
    assert all_day.id == "" and all_day.end is None


# ------------------------------------------------------------------ I1: find_tasks


def test_I1_find_tasks_returns_the_open_tasks_matching_the_text_word_by_word_in_order_never_writing() -> None:
    # superseded by match-words (`matching.matches`: the same words in any ending, not a substring) and
    # match-endings (the ending is made of ending letters only)
    listed = (
        task("tk-1", "Оплатити СВІТЛО"),
        task("tk-2", "забрати посилку"),
        task("tk-3", "aSXSA підписати"),
        task("tk-4", "оплатити світло"),
        task("tk-5", "Купити лампочку для світлиці"),
    )
    both_lights = [TaskItem("tk-1", "Оплатити СВІТЛО"), TaskItem("tk-4", "оплатити світло")]
    cases: list[tuple[tuple[dict[str, str], ...], str, list[TaskItem]]] = [
        # another case, Cyrillic; the same title twice keeps both, in the list's order
        (listed, "оплатити світло", both_lights),
        (listed, "ОПЛАТИТИ", both_lights),
        # the words in another order
        (listed, "світло оплатити", both_lights),
        # another ending of the word; «світлиці» is another word («ц» is no ending letter)
        (listed, "світла", both_lights),
        (listed, "світл", both_lights),
        (listed, "лампочки", [TaskItem("tk-5", "Купити лампочку для світлиці")]),
        # a service word is not searched for
        (listed, "світло таски", both_lights),
        # another case, Latin
        (listed, "asxsa", [TaskItem("tk-3", "aSXSA підписати")]),
        # a part of a word from its middle is no longer found
        (listed, "SXS", []),
        # spaces at the edges of the text do not count; an ending is cut
        (listed, "  посилк  ", [TaskItem("tk-2", "забрати посилку")]),
        # every word of the text must be in the title
        (listed, "оплатити газ", []),
        # nothing holds it
        (listed, "нотаріус", []),
        # empty and blank text
        (listed, "", []),
        (listed, "   ", []),
        # an empty list
        ((), "світло", []),
        ((), "", []),
    ]
    for items, text, expected in cases:
        work, transport = google(tasks_list(*items))
        assert work.find_tasks(text) == expected, repr(text)
        assert all(r.method == "GET" for r in transport.sent), [r.method for r in transport.sent]
