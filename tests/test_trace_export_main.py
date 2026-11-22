"""Contract tests of the slice trace-candidates: the whole export `trace_export.main` on a `tmp_path`
(Seam `main`, Hardest seams 1 and 4).

Written by the slice tester from the sealed contract `.engine/slices/trace-candidates.md`, without the
code. Every run takes a `tmp_path` as `root`, fake `read_turns`/`read_ids` that record their filters and a
fixed clock (`tests.trace_export_world.run_main`), and checks that the repository's own `evals/local/` did
not change. What `say` prints is read loosely — a line naming an account and its count, the words of a
reason, the name of a file — because the contract fixes what is printed, not the wording around it.
"""

import json
import re
from datetime import timedelta
from pathlib import Path
from typing import Any

from mamamemory import dataset
from tests.trace_export_world import (
    CLOCK,
    FAILED,
    LATER,
    LATER_MARK,
    M_4ACC,
    M_5C63,
    M_109E,
    M_BA40,
    MARK,
    OTHER,
    OTHERS_RE,
    OWNER,
    PROBE_IDS,
    REMINDER,
    TURNS_RE,
    WHICH,
    Run,
    case_row,
    drafts_files,
    drafts_path,
    everything_written,
    loop_input,
    probe_rows,
    read_filter,
    read_jsonl,
    run_main,
    step,
    tree,
    turn,
    turns_path,
    write_accounts,
    write_jsonl,
)


def count_line(run: Run, name: str, count: int) -> bool:
    """Some line of `say` names `name` and, apart from it, the number `count`."""
    number = re.compile(rf"(?<![\d.,]){count}(?![\d.,]*\d)")
    return any(name in line and number.search(line.replace(name, " ")) for line in run.lines())


def listed(root: Path) -> None:
    write_accounts(root, "# перелік акаунтів (поза git)", f"{OWNER} власник 2026-11-21")


def test_another_account_read_ids_names_is_said_with_its_count_and_the_run_returns_1(tmp_path: Path) -> None:
    run = run_main(tmp_path, probe_rows(), [OTHER, OTHER, OTHER, "5550009999"])
    assert run.code == 1, run.text()
    assert count_line(run, OTHER, 3), run.text()
    assert count_line(run, "5550009999", 1), run.text()


def test_the_run_returns_1_with_the_reminder_when_another_account_is_in_the_window_and_0_without(
    tmp_path: Path,
) -> None:
    alone = run_main(tmp_path / "alone", probe_rows(), [])
    assert alone.code == 0, alone.text()
    assert REMINDER not in alone.text(), alone.text()
    other = run_main(tmp_path / "other", probe_rows(), [OTHER])
    assert other.code == 1, other.text()
    assert REMINDER in other.text(), other.text()


def test_main_asks_read_ids_first_with_the_others_filter_then_read_turns_with_the_turns_filter(
    tmp_path: Path,
) -> None:
    listed(tmp_path)
    run = run_main(tmp_path, probe_rows(), [])
    assert [kind for kind, _ in run.calls] == ["ids", "turns"], run.calls
    since, ids = read_filter(OTHERS_RE, run.calls[0][1])
    assert since == CLOCK - timedelta(days=7), run.calls[0][1]
    assert sorted(ids) == sorted(["walker", OWNER]), run.calls[0][1]
    since, ids = read_filter(TURNS_RE, run.calls[1][1])
    assert since == CLOCK - timedelta(days=7), run.calls[1][1]
    assert sorted(ids) == sorted(["walker", OWNER]), run.calls[1][1]


def test_days_sets_the_window_of_both_filters_and_is_7_when_absent(tmp_path: Path) -> None:
    for days, environ in ((7, {}), (1, {"DAYS": "1"}), (30, {"DAYS": "30"})):
        run = run_main(tmp_path / str(days), probe_rows(), [], environ=environ)
        assert run.code == 0, run.text()
        windows = [read_filter(OTHERS_RE, run.calls[0][1])[0], read_filter(TURNS_RE, run.calls[1][1])[0]]
        assert windows == [CLOCK - timedelta(days=days)] * 2, (days, run.calls)


def test_days_that_is_not_a_whole_number_of_at_least_1_returns_2(tmp_path: Path) -> None:
    for value in ("0", "-2", "abc", "2.5"):
        run = run_main(tmp_path / f"days-{value}", probe_rows(), [], environ={"DAYS": value})
        assert run.code == 2, (value, run.text())


def test_an_accounts_file_of_the_wrong_form_returns_2(tmp_path: Path) -> None:
    write_accounts(tmp_path, f"{OWNER} власник 2026-11-21", f"мама {OTHER}")
    run = run_main(tmp_path, probe_rows(), [])
    assert run.code == 2, run.text()


def test_a_row_of_an_unlisted_account_read_turns_gives_is_neither_written_nor_said_only_its_account_counts(
    tmp_path: Path,
) -> None:
    at = "2026-11-19T03:03:03.030303+00:00"
    foreign = turn(
        "zzforeign-m-1",
        at,
        account=OTHER,
        conversation="zzforeign-c-1",
        text="zzforeign фраза",
        reply=("text", "Не зрозуміла zzforeign"),
        path=[step("loop", loop_input(at, memory="zzforeign пам'ять"), "none")],
    ) | {"revision": "zzforeign-rev"}
    rows = probe_rows()
    run = run_main(tmp_path, [*rows[:4], foreign, *rows[4:]], [])
    assert run.code == 1, run.text()
    assert OTHER in run.text(), run.text()
    written = everything_written(tmp_path, run)
    assert "zzforeign" not in written and "03:03:03.030303" not in written, written
    assert sorted(line["message_id"] for line in read_jsonl(turns_path(tmp_path))) == sorted(PROBE_IDS)


def test_the_turns_file_holds_every_listed_row_with_its_flags(tmp_path: Path) -> None:
    listed(tmp_path)
    rows = [
        *probe_rows(),
        turn("m-slow", "2026-11-21T08:00:00.000000+00:00", conversation="c-1", seconds=21.0),
        turn("m-which", "2026-11-21T08:01:00.000000+00:00", conversation="c-2", reply=("text", WHICH)),
        turn("m-ok", "2026-11-21T08:02:00.000000+00:00", conversation="c-3"),
    ]
    run = run_main(tmp_path, rows, [])
    assert run.code == 0, run.text()
    lines = read_jsonl(turns_path(tmp_path, MARK))
    assert {line["message_id"]: sorted(line["flags"]) for line in lines} == {mid: [] for mid in PROBE_IDS} | {
        "m-slow": ["slow"],
        "m-which": ["not_understood"],
        "m-ok": [],
    }

    def without_flags(line: dict[str, Any]) -> str:
        return json.dumps({key: value for key, value in line.items() if key != "flags"}, sort_keys=True)

    assert sorted(without_flags(line) for line in lines) == sorted(
        json.dumps(row, sort_keys=True) for row in rows
    )


def test_every_candidate_is_drafted_into_a_drafts_file_dataset_load_reads(tmp_path: Path) -> None:
    listed(tmp_path)
    run = run_main(tmp_path, probe_rows(OWNER), [])
    assert run.code == 0, run.text()
    cases = dataset.load([drafts_path(tmp_path, MARK)])
    assert sorted((c.id, c.kind, c.phrase, c.expect, c.source) for c in cases) == sorted(
        [
            (f"trace-{M_5C63}", "loop", "видали його", None, f"trace:{M_5C63}"),
            (f"trace-{M_BA40}", "loop", "які в мене задачі?", None, f"trace:{M_BA40}"),
            (f"trace-{M_109E}", "route", "які в мене задачі?", None, f"trace:{M_109E}"),
        ]
    )


def test_no_drafts_file_is_written_when_there_is_no_new_draft(tmp_path: Path) -> None:
    run = run_main(tmp_path, probe_rows(), [])
    assert run.code == 0, run.text()
    assert turns_path(tmp_path).is_file(), run.text()
    assert drafts_files(tmp_path) == [], drafts_files(tmp_path)


def test_draft_gives_the_draft_of_rows_that_are_no_candidates(tmp_path: Path) -> None:
    run = run_main(tmp_path, probe_rows(), [], environ={"DRAFT": f"{M_4ACC},{M_5C63},{M_109E}"})
    assert run.code == 0, run.text()
    cases = dataset.load([drafts_path(tmp_path)])
    assert sorted((c.id, c.kind, c.expect) for c in cases) == [
        (f"trace-{M_109E}", "route", None),
        (f"trace-{M_4ACC}", "when", None),
        (f"trace-{M_5C63}", "loop", None),
    ]


def test_a_draft_id_missing_from_the_export_is_named(tmp_path: Path) -> None:
    run = run_main(tmp_path, probe_rows(), [], environ={"DRAFT": f"{M_4ACC},0000deadbeef0000"})
    assert run.code == 0, run.text()
    assert "DRAFT 0000deadbeef0000: немає у вивантаженні" in run.text(), run.text()
    assert [c.id for c in dataset.load([drafts_path(tmp_path)])] == [f"trace-{M_4ACC}"]


def test_two_rows_of_one_message_id_give_one_draft_with_the_input_of_the_row_with_the_earliest_at(
    tmp_path: Path,
) -> None:
    listed(tmp_path)
    first_at, retry_at = "2026-11-21T08:00:00.100000+00:00", "2026-11-21T08:00:05.200000+00:00"
    first = turn(
        "m-retried",
        first_at,
        text="видали його",
        reply=("text", WHICH),
        seconds=18.0,
        path=[step("loop", loop_input(first_at), "none"), step("which", None, "asked")],
    )
    retry = turn(
        "m-retried",
        retry_at,
        text="видали його",
        reply=("text", WHICH),
        seconds=2.0,
        path=[
            step(
                "loop", loop_input(retry_at, memory="# MEMORY.md\n\n## Фокус\n- Подзвонити нотаріусу"), "none"
            ),
            step("which", None, "asked"),
        ],
    )
    newer = turn("m-newer", "2026-11-21T08:01:00.000000+00:00")
    older = turn("m-older", "2026-11-21T07:59:00.000000+00:00")
    run = run_main(tmp_path, [newer, first, retry, older], [])  # gcloud: newest write first
    assert run.code == 0, run.text()
    cases = dataset.load([drafts_path(tmp_path)])
    assert [c.id for c in cases] == ["trace-m-retried"], cases
    assert cases[0].input == loop_input(first_at), cases[0].input
    assert "уже є" in run.text(), run.text()
    assert [line["at"] for line in read_jsonl(turns_path(tmp_path)) if line["message_id"] == "m-retried"] in (
        [first_at, retry_at],
        [retry_at, first_at],
    )


def test_a_second_run_after_expect_was_written_keeps_that_line_byte_for_byte_and_drafts_those_ids_no_more(
    tmp_path: Path,
) -> None:
    listed(tmp_path)
    first = run_main(tmp_path, probe_rows(OWNER), [], at=CLOCK)
    assert first.code == 0, first.text()
    path = drafts_path(tmp_path, MARK)
    lines = path.read_text(encoding="utf-8").splitlines()
    edited = []
    for line in lines:
        obj = json.loads(line)
        if obj["id"] == f"trace-{M_5C63}":
            obj["expect"] = {"no_tool": True}
            line = json.dumps(obj, ensure_ascii=False)
        edited.append(line + "\n")
    path.write_text("".join(edited), encoding="utf-8")
    before = path.read_bytes()

    second = run_main(tmp_path, probe_rows(OWNER), [], at=LATER)
    assert second.code == 0, second.text()
    assert path.read_bytes() == before
    assert not drafts_path(tmp_path, LATER_MARK).exists(), second.text()
    assert turns_path(tmp_path, LATER_MARK).is_file(), second.text()
    assert "уже є" in second.text(), second.text()
    cases = {c.id: c.expect for c in dataset.load(dataset.local_paths(tmp_path))}
    assert cases == {f"trace-{M_5C63}": {"no_tool": True}, f"trace-{M_BA40}": None, f"trace-{M_109E}": None}


def test_an_id_already_in_any_local_jsonl_is_not_drafted_again(tmp_path: Path) -> None:
    listed(tmp_path)
    mine = tmp_path / "evals" / "local" / "mine.jsonl"
    before = write_jsonl(mine, [case_row(f"trace-{M_5C63}", "loop", {"no_tool": True})])
    run = run_main(tmp_path, probe_rows(OWNER), [])
    assert run.code == 0, run.text()
    assert sorted(c.id for c in dataset.load([drafts_path(tmp_path)])) == sorted(
        [f"trace-{M_BA40}", f"trace-{M_109E}"]
    )
    assert mine.read_bytes() == before
    assert "уже є" in run.text(), run.text()


def test_two_runs_with_the_same_clock_the_second_returns_3_and_changes_no_file(tmp_path: Path) -> None:
    listed(tmp_path)
    first = run_main(tmp_path, probe_rows(OWNER), [])
    assert first.code == 0, first.text()
    before = tree(tmp_path / "evals" / "local")
    assert f"turns/turns-{MARK}.jsonl" in before and f"drafts-{MARK}.jsonl" in before, sorted(before)
    second = run_main(tmp_path, probe_rows(OWNER), [])
    assert second.code == 3, second.text()
    assert tree(tmp_path / "evals" / "local") == before


def test_a_run_writes_its_turns_file_and_drafts_file_and_nothing_else(tmp_path: Path) -> None:
    listed(tmp_path)
    run = run_main(tmp_path, probe_rows(OWNER), [])
    assert run.code == 0, run.text()
    assert sorted(tree(tmp_path)) == sorted(
        [
            "evals/local/accounts.txt",
            f"evals/local/turns/turns-{MARK}.jsonl",
            f"evals/local/drafts-{MARK}.jsonl",
        ]
    )


def test_main_says_rows_by_account_drafts_new_and_skipped_with_their_reasons_and_the_paths(
    tmp_path: Path,
) -> None:
    listed(tmp_path)
    write_jsonl(tmp_path / "evals" / "local" / "mine.jsonl", [case_row("trace-m-known")])
    t = [f"2026-11-21T08:0{minute}:00.000000+00:00" for minute in range(5)]
    rows = [
        *probe_rows(),
        turn("m-new", t[0], conversation="c-1", reply=("text", WHICH)),
        turn("m-cut", t[1], conversation="c-2", reply=("text", WHICH), context_cut=True, path=[step("loop")]),
        turn(
            "m-nostep", t[2], conversation="c-3", reply=("text", FAILED), path=[step("pending", None, "yes")]
        ),
        turn(
            "m-form",
            t[3],
            conversation="c-4",
            seconds=20.0,
            path=[step("loop", loop_input(t[3]) | {"zone": "Nowhere/Town"})],
        ),
        turn("m-known", t[4], conversation="c-5", reply=("text", WHICH)),
    ]
    run = run_main(tmp_path, rows, [])
    assert run.code == 0, run.text()
    text = run.text()
    assert count_line(run, "walker", 8), text
    assert count_line(run, OWNER, 5), text
    for reason in ("немає кроку з входом", "context_cut", "форма", "уже є"):
        assert reason in text, (reason, text)
    assert f"turns-{MARK}.jsonl" in text and f"drafts-{MARK}.jsonl" in text, text
    assert [c.id for c in dataset.load([drafts_path(tmp_path)])] == ["trace-m-new"]


def test_any_other_exception_is_said_with_its_class_and_its_text_and_returns_3(tmp_path: Path) -> None:
    def broken_turns(filter: str) -> list[dict[str, Any]]:
        raise RuntimeError("gcloud повернув код 1")

    def broken_ids(filter: str) -> list[str]:
        raise OSError("немає програми gcloud")

    turns = run_main(tmp_path / "turns", read_turns=broken_turns)
    assert turns.code == 3, turns.text()
    assert "RuntimeError" in turns.text() and "gcloud повернув код 1" in turns.text(), turns.text()
    ids = run_main(tmp_path / "ids", read_ids=broken_ids)
    assert ids.code == 3, ids.text()
    assert "OSError" in ids.text() and "немає програми gcloud" in ids.text(), ids.text()
