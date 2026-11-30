"""Contract tests of the slice proposal-content on the lower seams: Seam 4 (`GoogleWork.Event.title` from
`list_events`) and the window of a named hour of «додай» in `placement.place_many` (`named_end`,
`TaskSpec.far`).

Written by the slice tester from the sealed contract `.engine/slices/proposal-content.md`, without the code.
The Google side is the stand-in transport of `tests/test_one_task_google_work.py`. The names the slice adds
(`named_end`, `far`) are passed through `Any`, so the type-checker reads this file before they exist.
Every moment is written by hand, in UTC; Berlin is UTC+1 in December.
"""

from datetime import UTC, datetime, timedelta
from typing import Any, cast
from zoneinfo import ZoneInfo

from mamamemory.integrations.google_work import UNTITLED, Event
from mamamemory.planning import placement
from mamamemory.planning.placement import Interval, TaskSpec
from tests.proposal_content_world import title_of
from tests.test_one_task_google_work import T0, timed, work

BERLIN = ZoneInfo("Europe/Berlin")


# ------------------------------------------------------------------ Seam 4: Event.title


def test_list_events_gives_each_event_its_title() -> None:
    items = [
        timed("named", "2026-11-09T11:00:00+01:00", "2026-11-09T12:00:00+01:00", summary="Пацієнт Вольф"),
        timed("nameless", "2026-11-09T13:00:00+01:00", "2026-11-09T14:00:00+01:00"),
        timed("blank", "2026-11-09T15:00:00+01:00", "2026-11-09T16:00:00+01:00", summary=""),
        {
            "id": "allday",
            "status": "confirmed",
            "summary": "Відпустка",
            "start": {"date": "2026-11-10"},
            "end": {"date": "2026-11-11"},
        },
        timed(
            "free1",
            "2026-11-09T17:00:00+01:00",
            "2026-11-09T18:00:00+01:00",
            summary="Вільний час",
            transparency="transparent",
        ),
    ]
    calendar, _ = work(lambda r: (200, {"items": items}))
    events = calendar.list_events(T0, T0 + timedelta(days=7))
    by_id = {e.id: e for e in events}
    assert sorted(by_id) == ["blank", "named", "nameless"]
    assert title_of(by_id["named"]) == "Пацієнт Вольф"
    assert title_of(by_id["nameless"]) == UNTITLED
    assert title_of(by_id["blank"]) == UNTITLED
    assert by_id["named"].start == datetime(2026, 11, 9, 10, 0, tzinfo=UTC)
    assert by_id["named"].end == datetime(2026, 11, 9, 11, 0, tzinfo=UTC)
    built = Event("e1", T0, T0 + timedelta(hours=1))
    assert title_of(built) == ""


# ------------------------------------------------------------------ the window of a named hour


def test_place_many_named_end_widens_only_the_window_of_far_named_tasks() -> None:
    now = datetime(2026, 11, 27, 8, 0, tzinfo=UTC)
    horizon_end = now + timedelta(days=7)
    named_end = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
    make = cast(Any, TaskSpec)
    far = make(
        task_id="t1", title="Стоматолог", duration_min=60, start_local=datetime(2026, 12, 15, 10, 0), far=True
    )
    week = make(task_id="t2", title="Нотаріус", duration_min=60, start_local=datetime(2026, 12, 10, 10, 0))
    loose = make(task_id="t3", title="Подзвонити сестрі", duration_min=30)
    busy = [Interval(now, horizon_end)]
    result = cast(Any, placement.place_many)(
        [far, week, loose],
        busy,
        now=now,
        tz=BERLIN,
        step_min=15,
        horizon_end=horizon_end,
        t0=None,
        named_end=named_end,
    )
    found = {task_id: (start, end) for task_id, start, end in result.placed}
    assert found == {"t1": (datetime(2026, 12, 15, 9, 0, tzinfo=UTC), named_end)}, result
    assert sorted(result.unplaced) == ["t2", "t3"], result
