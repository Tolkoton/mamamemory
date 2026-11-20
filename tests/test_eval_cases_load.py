"""Contract tests of the slice eval-cases: `dataset.load` (Seam 2), `seed_paths`, `local_paths` and
`evals/local/` kept out of git.

Written by the slice tester from the sealed contract `.engine/slices/eval-cases.md` («Seam (contract)»,
«Hardest seams» Seam 2), without the code. The files are written into a temporary folder; a place in an error
is read as `…<file name>:<line>`, the line counted from 1 with the empty lines among them.
"""

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from mamamemory import dataset
from mamamemory.dataset import DatasetError
from tests.eval_cases_world import REPO, loop_row, place_of, route_row, when_row, write_lines


def line(row: dict[str, Any]) -> str:
    return json.dumps(row, ensure_ascii=False)


def test_load_reads_every_line_of_every_file_and_skips_empty_lines(tmp_path: Path) -> None:
    first = write_lines(
        tmp_path / "evals" / "a.jsonl",
        line(route_row(id="a-route")),
        "",
        line(loop_row(id="a-loop")),
        "",
    )
    second = write_lines(tmp_path / "evals" / "b.jsonl", "", line(when_row(id="b-when")))
    blank = write_lines(tmp_path / "evals" / "c.jsonl", "", "")
    cases = dataset.load([first, second, blank])
    assert sorted((c.id, c.kind) for c in cases) == [
        ("a-loop", "loop"),
        ("a-route", "route"),
        ("b-when", "when"),
    ]
    by_id = {c.id: c for c in cases}
    assert by_id["b-when"] == dataset.parse(when_row(id="b-when"), "b.jsonl:2")
    assert by_id["a-loop"].input == loop_row()["input"]
    assert dataset.load([]) == []


def test_a_row_of_the_wrong_form_names_its_file_and_line(tmp_path: Path) -> None:
    path = write_lines(
        tmp_path / "evals" / "bad-kind.jsonl",
        line(route_row(id="fine")),
        "",
        line(loop_row(id="chat", kind="chat")),
    )
    with pytest.raises(DatasetError) as caught:
        dataset.load([path])
    assert place_of(str(caught.value), "bad-kind.jsonl", 3), f"no «bad-kind.jsonl:3» in {str(caught.value)!r}"

    later = write_lines(
        tmp_path / "evals" / "late.jsonl",
        "",
        "",
        line(route_row(id="r1")),
        line(route_row(id="r2")),
        "",
        line({k: v for k, v in loop_row(id="no-input").items() if k != "input"}),
    )
    with pytest.raises(DatasetError) as caught:
        dataset.load([later])
    assert place_of(str(caught.value), "late.jsonl", 6), f"no «late.jsonl:6» in {str(caught.value)!r}"


def test_a_line_that_is_not_json_is_a_dataset_error_with_its_place(tmp_path: Path) -> None:
    good = write_lines(tmp_path / "evals" / "good.jsonl", line(route_row(id="good")))
    broken = write_lines(
        tmp_path / "evals" / "broken.jsonl",
        line(route_row(id="before")),
        '{"id": "half", "kind": "route",',
        line(route_row(id="after")),
    )
    with pytest.raises(DatasetError) as caught:
        dataset.load([good, broken])
    assert place_of(str(caught.value), "broken.jsonl", 2), f"no «broken.jsonl:2» in {str(caught.value)!r}"


def test_two_cases_with_one_id_are_a_dataset_error_naming_both_places(tmp_path: Path) -> None:
    first = write_lines(
        tmp_path / "evals" / "first.jsonl", line(route_row(id="same")), line(loop_row(id="other"))
    )
    second = write_lines(tmp_path / "evals" / "local" / "second.jsonl", "", line(when_row(id="same")))
    with pytest.raises(DatasetError) as caught:
        dataset.load([first, second])
    message = str(caught.value)
    assert place_of(message, "first.jsonl", 1) and place_of(message, "second.jsonl", 2), message

    one = write_lines(
        tmp_path / "evals" / "one.jsonl", line(route_row(id="twice")), "", line(loop_row(id="twice"))
    )
    with pytest.raises(DatasetError) as caught:
        dataset.load([one])
    message = str(caught.value)
    assert place_of(message, "one.jsonl", 1) and place_of(message, "one.jsonl", 3), message


def test_seed_paths_are_the_jsonl_files_of_evals_by_name(tmp_path: Path) -> None:
    for name in ("when.jsonl", "recent-turns.jsonl", "notes.md", "local/2026-11-20.jsonl", "local/a.jsonl"):
        write_lines(tmp_path / "evals" / name, "")
    write_lines(tmp_path / "other" / "x.jsonl", "")
    assert dataset.seed_paths(tmp_path) == [
        tmp_path / "evals" / "recent-turns.jsonl",
        tmp_path / "evals" / "when.jsonl",
    ]


def test_local_paths_are_the_jsonl_files_of_evals_local_by_name(tmp_path: Path) -> None:
    for name in ("when.jsonl", "local/trace-b.jsonl", "local/2026-11-20.jsonl", "local/readme.txt"):
        write_lines(tmp_path / "evals" / name, "")
    assert dataset.local_paths(tmp_path) == [
        tmp_path / "evals" / "local" / "2026-11-20.jsonl",
        tmp_path / "evals" / "local" / "trace-b.jsonl",
    ]


def ignored(rel: str) -> bool:
    done = subprocess.run(["git", "check-ignore", "-q", rel], cwd=REPO, capture_output=True, check=False)
    assert done.returncode in (0, 1), done.stderr
    return done.returncode == 0


def test_evals_local_is_kept_out_of_git_and_the_seed_is_not() -> None:
    assert ignored("evals/local/2026-11-20.jsonl"), "evals/local/ is not in .gitignore"
    assert not ignored("evals/when.jsonl"), "the seed evals/when.jsonl is ignored by git"
    assert not ignored("evals/recent-turns.jsonl"), "the seed evals/recent-turns.jsonl is ignored by git"
