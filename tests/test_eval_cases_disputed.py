"""Disputed contract tests of the slice eval-cases: each stands on a question to the contract (Q1–Q8) and
is sealed only after the slice planner answers it.

Q1: «`evals/when.jsonl` — 11 випадків `when`» while (а)–(д) list 1 + 1 + 1 + 2 + 7 = 12. Reading taken:
    every listed case is in the file (12; the count is not checked beyond that).
Q2: «`at` = `now` − 2·(len−n) хв» — is n counted from 0 (the spike's `enumerate`: the newest exchange 2
    minutes before `now`) or from 1 (the newest at `now`)? Reading taken: from 0, as the spike builds it.
Q3: `{"no_tool": true}`, `{"not_answer": true}` — is the value exactly `true`? Reading taken: yes; `false`
    is an expectation not of its form (`DatasetError`).
Q4: «`zone` — назва поясу IANA» — does `parse` refuse a name that is no IANA zone? Reading taken: yes.
Q5: `"start"`, `"end"`: «"YYYY-MM-DDTHH:MM"» — is a time with seconds (`…T09:00:00`, as `try_answer_when`
    writes `start_local`) of that form? Reading taken: no — `DatasetError`.
Q6: `{"tool": <ім'я>, "args_contain": {…}}` («`args_contain` може бути `{}`») — may `args_contain` be left
    out? Reading taken: no — it is required (it may be empty); only `from_now` is marked «необов'язково».
Q7: a `times` row `{"day": … | null, "start": … | null, "end": … | null, "from_now": bool (необов'язково…)}`
    — may `day`, `start` or `end` be left out? Reading taken: no — each is there, `null` when nothing is set.
Q8: `corpus_cases()` route input «`asked` або null» — a `CORPUS` row with no question has `asked == ""`: is
    it `null` in the case? Reading taken: yes.

Written by the slice tester from the sealed contract `.engine/slices/eval-cases.md`, without the code.
"""

from datetime import UTC, datetime
from typing import Any

import pytest

from mamamemory import dataset
from mamamemory.dataset import DatasetError
from tests.eval_cases_world import (
    loop_row,
    when_row,
    with_input,
)

WHERE = "evals/when.jsonl:4"
NOW_19 = datetime(2026, 11, 19, 9, 0, tzinfo=UTC)


def refused(row: dict[str, Any]) -> None:
    with pytest.raises(DatasetError) as caught:
        dataset.parse(row, WHERE)
    assert str(caught.value).startswith(f"{WHERE}: "), str(caught.value)


def test_q3_no_tool_and_not_answer_are_exactly_true() -> None:
    refused(loop_row(expect={"no_tool": False}))
    refused(when_row(expect={"not_answer": False}))


def test_q4_a_zone_that_is_no_iana_name_is_a_dataset_error() -> None:
    refused(with_input(loop_row(), zone="Mars/Olympus"))
    refused(with_input(when_row(), zone="Berlin time"))
    assert dataset.parse(with_input(loop_row(), zone="Europe/Kyiv"), WHERE).input["zone"] == "Europe/Kyiv"


def test_q5_a_times_hour_with_seconds_is_a_dataset_error() -> None:
    row = {"day": "2026-11-21", "start": "2026-11-21T09:00", "end": None}
    refused(when_row(expect={"times": {"t1": row | {"start": "2026-11-21T09:00:00"}}}))
    refused(when_row(expect={"times": {"t1": row | {"end": "2026-11-21T10:00:00"}}}))


def test_q6_a_tool_expectation_without_args_contain_is_a_dataset_error() -> None:
    refused(loop_row(expect={"tool": "help"}))
    refused(loop_row(expect={"tool": "case_move"}))


def test_q7_a_times_row_without_day_start_or_end_is_a_dataset_error() -> None:
    refused(when_row(expect={"times": {"t1": {"day": "2026-11-21", "start": "2026-11-21T09:00"}}}))
    refused(when_row(expect={"times": {"t1": {"start": "2026-11-21T09:00", "end": None}}}))
    refused(when_row(expect={"times": {"t1": {"day": "2026-11-21", "end": None}}}))
