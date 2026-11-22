"""Disputed contract tests of the slice trace-candidates: each takes one reading of a line of the contract
that can be read two ways (questions Q1–Q4 of the hand-in). Sealed only after the slice planner answers.

Written by the slice tester from the sealed contract `.engine/slices/trace-candidates.md`, without the code.
"""

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from mamamemory import trace_export
from tests.trace_export_world import (
    OTHER,
    OWNER,
    WHEN_Q,
    probe_rows,
    run_main,
    turn,
    turns_path,
    write_accounts,
)


def test_q1_read_accounts_is_walker_first_then_the_ids_of_the_file_in_its_order_each_once(
    tmp_path: Path,
) -> None:
    path = write_accounts(
        tmp_path,
        f"{OWNER} власник 2026-11-21",
        "walker тестовий акаунт",
        f"{OTHER} тест 2026-11-21",
        f"{OWNER} власник 2026-11-22",
    )
    assert trace_export.read_accounts(path) == ["walker", OWNER, OTHER]


def test_q2_since_in_the_filters_is_the_isoformat_of_since_in_utc() -> None:
    since = datetime(2026, 11, 14, 11, 41, 18, 250000, tzinfo=ZoneInfo("Europe/Berlin"))
    assert trace_export.turns_filter(["walker"], since) == (
        'jsonPayload.event="turn" AND timestamp>="2026-11-14T10:41:18.250000+00:00" '
        'AND jsonPayload.account=("walker")'
    )
    assert trace_export.others_filter(["walker"], since) == (
        'jsonPayload.event="turn" AND timestamp>="2026-11-14T10:41:18.250000+00:00" '
        'AND NOT jsonPayload.account=("walker")'
    )


def test_q3_a_client_retry_right_after_a_repeated_question_is_not_itself_a_repeat() -> None:
    asked = turn("m-1", "2026-11-21T08:00:00.000000+00:00", conversation="c-1", reply=("when", WHEN_Q))
    repeated = turn("m-2", "2026-11-21T08:01:00.000000+00:00", conversation="c-1", reply=("when", WHEN_Q))
    retry = turn("m-2", "2026-11-21T08:01:04.000000+00:00", conversation="c-1", reply=("when", WHEN_Q))
    found = trace_export.flags([retry, repeated, asked])
    assert [sorted(f) for f in found] == [[], ["repeat"], []]


def test_q4_main_makes_the_folders_it_writes_into_when_they_are_missing(tmp_path: Path) -> None:
    run = run_main(tmp_path, probe_rows(), [], prepare=False)
    assert run.code == 0, run.text()
    assert turns_path(tmp_path).is_file(), run.text()
