"""Contract tests of the slice trace-candidates: the list of accounts, the two filters of the log
query and the arguments of `gcloud` (Seam `read_accounts`, `turns_filter`, `others_filter`,
`gcloud_args`; Hardest seam 1).

Written by the slice tester from the sealed contract `.engine/slices/trace-candidates.md`, without the
code. Where the form of `<since ISO UTC>` is not the point, a `since` with no fraction of a second is used
and both UTC forms (`Z`, `+00:00`) are let through: which one is fixed is question Q2 (the disputed file).
The order and the repeats of the list `read_accounts` gives are question Q1: here it is compared as a set.
"""

import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from mamamemory import trace_export
from tests.trace_export_world import OTHER, OWNER, write_accounts

SINCE = datetime(2026, 11, 14, 11, 41, 18, tzinfo=ZoneInfo("Europe/Berlin"))
"""2026-11-14 10:41:18 UTC, given in another zone: the filter carries it in UTC."""
SINCE_UTC = r"2026-11-14T10:41:18(?:\.0+)?(?:Z|\+00:00)"


def test_read_accounts_without_a_file_is_walker_alone(tmp_path: Path) -> None:
    assert trace_export.read_accounts(tmp_path / "evals" / "local" / "accounts.txt") == ["walker"]


def test_read_accounts_is_walker_and_the_first_word_of_every_line_skipping_comments_and_blank_lines(
    tmp_path: Path,
) -> None:
    path = write_accounts(
        tmp_path,
        "# перелік акаунтів, чиї траси вивантажуються (поза git)",
        f"{OWNER} власник 2026-11-21",
        "",
        f"{OTHER} тест 2026-11-21",
    )
    accounts = trace_export.read_accounts(path)
    assert set(accounts) == {"walker", OWNER, OTHER}, accounts
    assert len(accounts) == 3, accounts


def test_read_accounts_refuses_a_first_word_that_is_neither_digits_nor_walker_and_names_file_and_line(
    tmp_path: Path,
) -> None:
    lawful = write_accounts(tmp_path / "lawful", "walker тестовий акаунт", f"{OWNER} власник 2026-11-21")
    assert set(trace_export.read_accounts(lawful)) == {"walker", OWNER}

    named = write_accounts(
        tmp_path / "named", "# перелік", "", f"{OWNER} власник 2026-11-21", f"мама {OTHER}"
    )
    with pytest.raises(trace_export.ExportError) as caught:
        trace_export.read_accounts(named)
    assert "accounts.txt:4" in str(caught.value), str(caught.value)

    mixed = write_accounts(tmp_path / "mixed", "12a4567890 хтось 2026-11-21")
    with pytest.raises(trace_export.ExportError) as caught:
        trace_export.read_accounts(mixed)
    assert "accounts.txt:1" in str(caught.value), str(caught.value)


def test_turns_filter_is_exactly_the_line_of_the_contract_with_the_ids_in_list_order_and_since_in_utc() -> (
    None
):
    three = trace_export.turns_filter(["walker", OWNER, OTHER], SINCE)
    assert re.fullmatch(
        r'jsonPayload\.event="turn" AND timestamp>="' + SINCE_UTC + r'" AND '
        r'jsonPayload\.account=\("walker" OR "1234567890" OR "5550001112"\)',
        three,
    ), three
    turned = trace_export.turns_filter([OTHER, "walker"], SINCE)
    assert turned.endswith(' AND jsonPayload.account=("5550001112" OR "walker")'), turned
    alone = trace_export.turns_filter(["walker"], SINCE)
    assert re.fullmatch(
        r'jsonPayload\.event="turn" AND timestamp>="'
        + SINCE_UTC
        + r'" AND jsonPayload\.account=\("walker"\)',
        alone,
    ), alone


def test_turns_filter_escapes_quotes_and_backslashes_inside_an_id() -> None:
    text = trace_export.turns_filter(["walker", 'a"b\\c'], SINCE)
    assert text.endswith(' AND jsonPayload.account=("walker" OR "a\\"b\\\\c")'), text


def test_others_filter_is_the_same_filter_with_not_before_the_accounts() -> None:
    others = trace_export.others_filter(["walker", OWNER], SINCE)
    assert re.fullmatch(
        r'jsonPayload\.event="turn" AND timestamp>="' + SINCE_UTC + r'" AND '
        r'NOT jsonPayload\.account=\("walker" OR "1234567890"\)',
        others,
    ), others
    assert others.replace(
        " AND NOT jsonPayload.account=", " AND jsonPayload.account="
    ) == trace_export.turns_filter(["walker", OWNER], SINCE)


def test_gcloud_args_read_the_turns_bucket_in_the_given_form_with_no_freshness_and_no_limit() -> None:
    head = [
        "gcloud",
        "logging",
        "read",
        'jsonPayload.event="turn"',
        "--bucket=mamamemory-turns",
        "--location=europe-west3",
        "--view=_AllLogs",
        "--project=pocket-lawyer-431614",
    ]
    assert trace_export.gcloud_args('jsonPayload.event="turn"', "json") == [*head, "--format=json"]
    assert trace_export.gcloud_args('jsonPayload.event="turn"', "value(jsonPayload.account)") == [
        *head,
        "--format=value(jsonPayload.account)",
    ]
