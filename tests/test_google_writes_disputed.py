"""Disputed contract tests of the slice google-writes: each fixes the reading taken on one question to the
contract `.engine/slices/google-writes.md` (Q1-Q2 of the slice tester's hand-in), sealed after the planner's
answer.

Written by the slice tester from the sealed contract, without the code.
"""

from datetime import date

from tests.test_google_writes import TASKS_PATH, TIME_MAX, TIME_MIN, answer, at, calendar, event, google, task
from tests.test_one_task_google_work import body_of, path


def test_Q1_find_events_spaces_at_the_edges_of_the_text_do_not_count_in_the_title() -> None:
    work, _ = calendar(
        [
            [
                event("ev-1", "Лікар", at("2026-11-16T10:00:00+01:00"), at("2026-11-16T10:30:00+01:00")),
                event("ev-2", "до лікаря", at("2026-11-17T10:00:00+01:00"), at("2026-11-17T10:30:00+01:00")),
            ]
        ]
    )
    found = work.find_events("  лікар  ", TIME_MIN, TIME_MAX)
    assert [(f.id, f.title) for f in found] == [("ev-1", "Лікар"), ("ev-2", "до лікаря")]


def test_Q2_patch_task_with_an_empty_title_sends_the_empty_title() -> None:
    work, transport = google(answer(200, task("tk-7", "")))
    assert work.patch_task("tk-7", title="") is True
    assert [r.method for r in transport.sent] == ["PATCH"]
    assert path(transport.sent[0]) == f"{TASKS_PATH}/tk-7"
    assert body_of(transport.sent[0]) == {"title": ""}
    work, transport = google(answer(200, task("tk-7", "")))
    assert work.patch_task("tk-7", title="", due=date(2026, 11, 20)) is True
    assert body_of(transport.sent[0]) == {"title": "", "due": "2026-11-20T00:00:00.000Z"}
