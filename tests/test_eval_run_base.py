"""Contract tests of the slice eval-run: the results document (`record`), its file name, the base
(`baseline`, `read_base`) and the regressions (Seam 3, I1, I3).

Written by the slice tester from the sealed contract `.engine/slices/eval-run.md`, without the code. Every
expected value is written by hand.
"""

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from mamamemory.eval_run import BaseError, baseline, file_name, read_base, record, regressions
from tests.eval_run_world import (
    NO,
    NO_TOOL,
    SHA,
    YES,
    base_doc,
    loop_case,
    outcome,
    result,
    route_case,
    route_result,
    write_json,
)

AT = datetime(2026, 11, 21, 9, 31, 12, tzinfo=UTC)

# ------------------------------------------------------------------ record


def test_record_is_the_results_document_of_format_1() -> None:
    a = result(
        route_case("case-a", "так, записуй", YES),
        outcome(YES, None, 1.5),
        outcome(NO, None, 2.5),
        outcome(None, "ServerError", 0.5),
    )
    b = result(
        loop_case("case-b", "ну не знаю", NO_TOOL),
        outcome(NO_TOOL, "ServerError", 3.0),
        outcome(None, "ReadTimeout", 4.0),
        outcome(NO_TOOL, "NoModelCall", 5.0),
    )
    models = {"route": "gemini-3.5-flash-lite", "tools": "gemini-4-hydrogen"}
    doc = record([a, b], AT, SHA, True, models, "20261120T080000Z-abcdef0.json", ["case-a"], 123.4)

    assert json.loads(json.dumps(doc)) == doc, "the document is not JSON as it stands"
    assert doc["format"] == 1
    at = datetime.fromisoformat(doc["at"])
    assert at == AT and at.utcoffset() == timedelta(0), doc["at"]
    top = {key: doc[key] for key in ("commit", "dirty", "runs", "models", "wall_seconds", "base")}
    assert top == {
        "commit": SHA,
        "dirty": True,
        "runs": 3,
        "models": models,
        "wall_seconds": 123.4,
        "base": "20261120T080000Z-abcdef0.json",
    }
    assert doc["regressions"] == ["case-a"]
    assert doc["unjudged"] == ["case-b"]
    keys = ("id", "kind", "k", "judged", "runs", "ok", "seconds", "got", "error")
    assert [{key: c[key] for key in keys} for c in doc["cases"]] == [
        {
            "id": "case-a",
            "kind": "route",
            "k": 1,
            "judged": 2,
            "runs": 3,
            "ok": False,
            "seconds": [1.5, 2.5, 0.5],
            "got": [YES, NO, None],
            "error": [None, None, "ServerError"],
        },
        {
            "id": "case-b",
            "kind": "loop",
            "k": 0,
            "judged": 0,
            "runs": 3,
            "ok": None,
            "seconds": [3.0, 4.0, 5.0],
            "got": [NO_TOOL, None, NO_TOOL],
            "error": ["ServerError", "ReadTimeout", "NoModelCall"],
        },
    ]

    clean = record([route_result("case-c", "R")], AT, SHA, False, {}, None, [], 0.0)
    assert (clean["base"], clean["regressions"], clean["unjudged"], clean["dirty"]) == (None, [], [], False)


# ------------------------------------------------------------------ file_name


def test_file_name_is_the_utc_time_the_short_commit_and_the_marks() -> None:
    assert file_name(AT, SHA, False, False) == "20261121T093112Z-0123456.json"
    assert file_name(AT, SHA, True, False) == "20261121T093112Z-0123456-dirty.json"
    assert file_name(AT, SHA, False, True) == "20261121T093112Z-0123456-unjudged.json"
    assert file_name(AT, SHA, True, True) == "20261121T093112Z-0123456-dirty-unjudged.json"
    with_micro = datetime(2026, 11, 21, 9, 31, 12, 654321, tzinfo=UTC)
    assert file_name(with_micro, "fedcba9876", False, False) == "20261121T093112Z-fedcba9.json"


# ------------------------------------------------------------------ baseline


def _touch(directory: Path, *names: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name in names:
        (directory / name).write_text("{}", encoding="utf-8")


def test_baseline_without_the_folder_is_none(tmp_path: Path) -> None:
    assert baseline(tmp_path / "results") is None
    assert baseline(tmp_path / "evals" / "local" / "results") is None


def test_I3_baseline_is_the_newest_by_name_never_dirty_nor_unjudged(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    assert baseline(empty) is None

    marked = tmp_path / "marked"
    _touch(
        marked,
        "20261121T080000Z-0123456-dirty.json",
        "20261121T090000Z-0123456-unjudged.json",
        "20261121T100000Z-0123456-dirty-unjudged.json",
    )
    assert baseline(marked) is None

    others = tmp_path / "others"
    _touch(
        others,
        "notes.json",
        "20261121T080000Z-0123456.txt",
        "20261121T080000Z-0123456.json.tmp",
        "20261121T080000Z-012345.json",
        "20261121T080000Z-01234567.json",
        "20261121T080000Z-012345g.json",
        "x20261121T080000Z-0123456.json",
        "20261121T080000Z-0123456-old.json",
    )
    assert baseline(others) is None

    one = tmp_path / "one"
    _touch(one, "20261119T080000Z-abcdef0.json")
    assert baseline(one) == one / "20261119T080000Z-abcdef0.json"

    mixed = tmp_path / "mixed"
    _touch(
        mixed,
        "20261120T080000Z-1234567.json",
        "20261119T080000Z-abcdef0.json",
        "20261121T080000Z-89abcde-dirty.json",
        "20261122T080000Z-0123456-unjudged.json",
        "20261123T080000Z-0123456-dirty-unjudged.json",
        "20261124T080000Z-0123456.txt",
        "20261125T080000Z-0123456.json.tmp",
        "20261126T080000Z-012345.json",
        "20261127T080000Z-01234567.json",
        "20261128T080000Z-012345g.json",
        "x20261129T080000Z-0123456.json",
        "20261130T080000Z-0123456-old.json",
        "notes.json",
    )
    # the oldest by name is the newest on disk: the name decides
    newest_on_disk = mixed / "20261119T080000Z-abcdef0.json"
    later = (mixed / "20261120T080000Z-1234567.json").stat().st_mtime + 3600
    os.utime(newest_on_disk, (later, later))
    assert baseline(mixed) == mixed / "20261120T080000Z-1234567.json"


# ------------------------------------------------------------------ regressions


def test_I1_regressions_are_exactly_the_ids_now_not_ok_that_were_ok_or_named_in_the_base() -> None:
    a_bad, b_ok, c_none = route_result("a", "W"), route_result("b", "R"), route_result("c", "F")

    # an empty base
    assert regressions(base_doc([]), [a_bad, b_ok, c_none]) == []
    # ok in the base, not ok now; an id only in the base and one with ok None now are not regressions
    base = base_doc([("a", True), ("b", True), ("c", True), ("d", True)])
    assert regressions(base, [a_bad, b_ok, c_none]) == ["a"]
    # false or None in the base and false now: not a regression
    assert regressions(base_doc([("a", False), ("b", None)]), [a_bad, route_result("b", "W")]) == []
    # an id the base lacks
    assert regressions(base_doc([("b", True)]), [a_bad, route_result("b", "W")]) == ["b"]
    # named a regression by the base: stays one while not ok; fixed or unjudged now — not;
    # absent from the run — not
    named = base_doc([("a", False)], ["a", "z"])
    assert regressions(named, [a_bad]) == ["a"]
    assert regressions(named, [route_result("a", "R")]) == []
    assert regressions(named, [route_result("a", "F")]) == []
    # ok in the base and named there too: one id, once
    assert regressions(base_doc([("a", True)], ["a"]), [a_bad]) == ["a"]
    # in the order of the results
    order = base_doc([("c", True), ("a", True), ("b", True)])
    found = regressions(order, [route_result("b", "W"), route_result("c", "W"), route_result("a", "W")])
    assert found == ["b", "c", "a"]
    # the same commit again, against a base that is the run with the regression
    repeat = base_doc([("a", False), ("b", True)], ["a"])
    assert regressions(repeat, [a_bad, b_ok]) == ["a"]


# ------------------------------------------------------------------ read_base


def test_read_base_returns_the_document(tmp_path: Path) -> None:
    doc = base_doc([("a", True), ("b", None)], ["c"])
    path = write_json(tmp_path / "20261120T080000Z-abcdef0.json", doc)
    assert read_base(path) == doc


def test_read_base_of_a_file_that_is_not_json_is_a_base_error_naming_it(tmp_path: Path) -> None:
    path = tmp_path / "20261120T080000Z-abcdef0.json"
    path.write_text('{"format": 1, "cases": [', encoding="utf-8")
    with pytest.raises(BaseError) as caught:
        read_base(path)
    assert path.name in str(caught.value), str(caught.value)


def test_read_base_without_format_1_is_a_base_error_naming_it(tmp_path: Path) -> None:
    whole = base_doc([("a", True)])
    for label, value in (
        ("format 2", whole | {"format": 2}),
        ("no format", {k: v for k, v in whole.items() if k != "format"}),
        ("a list", [whole]),
    ):
        path = write_json(tmp_path / label / "20261120T080000Z-abcdef0.json", value)
        with pytest.raises(BaseError) as caught:
            read_base(path)
        assert path.name in str(caught.value), (label, str(caught.value))


def test_read_base_without_cases_or_regressions_is_a_base_error_naming_it(tmp_path: Path) -> None:
    whole = base_doc([("a", True)])
    for missing in ("cases", "regressions"):
        path = write_json(
            tmp_path / missing / "20261120T080000Z-abcdef0.json",
            {k: v for k, v in whole.items() if k != missing},
        )
        with pytest.raises(BaseError) as caught:
            read_base(path)
        assert path.name in str(caught.value), (missing, str(caught.value))
