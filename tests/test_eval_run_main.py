"""Contract tests of the slice eval-run: the whole run `eval_run.main` outside the real folder
(Seam 5, Seam 3).

Written by the slice tester from the sealed contract `.engine/slices/eval-run.md`, without the code. Every
run takes a `tmp_path` as `root` (the dataset is files under `tmp_path/evals/`, plus `corpus_cases()`), a
client that counts its calls, a fixed `git` and a fixed clock (`tests.eval_run_world.run_main`); each run
checks that the repository's own `evals/local/results/` did not change. The fake model answers every route
`other` and calls no tool in the loop: `seed-route` (expects `yes`) is wrong, `seed-loop` (expects no tool)
is right, and no run fails.
"""

from datetime import UTC, datetime
from pathlib import Path

from mamamemory import dataset
from tests.eval_run_world import (
    ENVIRON,
    REPO_RESULTS,
    SHA,
    a_seed,
    answering,
    base_doc,
    case_ids,
    dataset_row,
    failing,
    git_says,
    read_doc,
    results_dir,
    run_main,
    served,
    snapshot,
    write_json,
    write_rows,
)

FIRST = datetime(2026, 11, 21, 10, 0, 0, tzinfo=UTC)
SECOND = datetime(2026, 11, 21, 11, 0, 0, tzinfo=UTC)
FIRST_NAME = "20261121T100000Z-0123456.json"
SECOND_NAME = "20261121T110000Z-0123456.json"
BASE_NAME = "20261120T080000Z-abcdef0.json"
ADVICE = "відкладіть названий файл з теки"


def listing(root: Path) -> list[str]:
    return sorted(p.name for p in results_dir(root).iterdir())


def test_main_on_a_clean_judged_run_with_no_regression_returns_0(tmp_path: Path) -> None:
    a_seed(tmp_path)
    run = run_main(tmp_path, answering())
    assert run.code == 0, run.text()


def test_main_writes_the_record_into_the_results_folder_it_creates(tmp_path: Path) -> None:
    a_seed(tmp_path)
    assert not results_dir(tmp_path).exists()
    run = run_main(tmp_path, answering(), at=FIRST)
    assert listing(tmp_path) == [FIRST_NAME], run.text()
    doc = read_doc(results_dir(tmp_path) / FIRST_NAME)
    assert doc["format"] == 1
    assert datetime.fromisoformat(doc["at"]) == FIRST
    top = {key: doc[key] for key in ("commit", "dirty", "runs", "base", "regressions", "unjudged")}
    assert top == {"commit": SHA, "dirty": False, "runs": 1, "base": None, "regressions": [], "unjudged": []}
    by_id = {c["id"]: c for c in doc["cases"]}
    assert (by_id["seed-route"]["ok"], by_id["seed-loop"]["ok"]) == (False, True)


def test_main_says_the_report(tmp_path: Path) -> None:
    a_seed(tmp_path)
    run = run_main(tmp_path, answering())
    text = run.text()
    assert "0/1 seed-route" in text, text
    assert "1/1 seed-loop" in text, text
    assert "бази немає" in text.casefold(), text


def test_main_leaves_no_temporary_file_in_the_results_folder(tmp_path: Path) -> None:
    a_seed(tmp_path)
    write_json(results_dir(tmp_path) / BASE_NAME, base_doc([("seed-loop", True)]))
    run_main(tmp_path, answering(), at=FIRST)
    assert listing(tmp_path) == [BASE_NAME, FIRST_NAME]
    run_main(tmp_path, answering(), at=SECOND)
    assert listing(tmp_path) == [BASE_NAME, FIRST_NAME, SECOND_NAME]


def test_main_runs_the_seed_the_local_files_and_the_corpus_and_skips_drafts(tmp_path: Path) -> None:
    write_rows(
        tmp_path / "evals" / "a.jsonl",
        dataset_row("seed-route", "route", {"intent": "yes"}),
        dataset_row("seed-draft", "route", None),
    )
    write_rows(tmp_path / "evals" / "b.jsonl", dataset_row("seed-loop", "loop", {"no_tool": True}))
    write_rows(
        tmp_path / "evals" / "local" / "mine.jsonl", dataset_row("local-route", "route", {"intent": "no"})
    )
    run = run_main(tmp_path, answering(), at=FIRST)
    doc = read_doc(results_dir(tmp_path) / FIRST_NAME)
    corpus = [c.id for c in dataset.corpus_cases()]
    assert case_ids(doc) == ["seed-route", "seed-loop", "local-route", *corpus], run.text()


def test_main_runs_on_the_server_models_of_load_config_with_the_project_and_location(tmp_path: Path) -> None:
    a_seed(tmp_path)
    environ = ENVIRON | {"GCP_PROJECT": "eval-run-elsewhere", "VERTEX_LOCATION": "europe-west4"}
    run = run_main(tmp_path, answering(), environ=environ)
    assert run.configs, "make_client was never called"
    server = served()
    for config in run.configs:
        assert (config.gcp_project, config.vertex_location) == ("eval-run-elsewhere", "europe-west4")
        assert dict(config.models) == dict(server.models)
    loop_models = {sent.model for sent in run.client.models.sent if sent.is_tools}
    assert loop_models == {server.models["tools"].model}, loop_models


def test_seam5_the_same_results_twice_against_a_base_where_x_was_ok_are_a_regression_both_times(
    tmp_path: Path,
) -> None:
    a_seed(tmp_path)
    write_json(results_dir(tmp_path) / BASE_NAME, base_doc([("seed-route", True), ("seed-loop", True)]))

    first = run_main(tmp_path, answering(), at=FIRST)
    assert first.code == 1, first.text()
    doc = read_doc(results_dir(tmp_path) / FIRST_NAME)
    assert (doc["base"], doc["regressions"]) == (BASE_NAME, ["seed-route"])
    assert BASE_NAME in first.text() and "seed-route" in first.text()

    second = run_main(tmp_path, answering(), at=SECOND)
    assert second.code == 1, second.text()
    doc = read_doc(results_dir(tmp_path) / SECOND_NAME)
    assert (doc["base"], doc["regressions"]) == (FIRST_NAME, ["seed-route"])
    assert FIRST_NAME in second.text()


def test_main_with_unjudged_cases_returns_1_and_its_file_never_becomes_the_base(tmp_path: Path) -> None:
    a_seed(tmp_path)
    first = run_main(tmp_path, failing(), at=FIRST)
    assert first.code == 1, first.text()
    unjudged = "20261121T100000Z-0123456-unjudged.json"
    assert listing(tmp_path) == [unjudged]
    doc = read_doc(results_dir(tmp_path) / unjudged)
    assert {"seed-route", "seed-loop"} <= set(doc["unjudged"]), doc["unjudged"]

    second = run_main(tmp_path, answering(), at=SECOND)
    assert second.code == 0, second.text()
    assert read_doc(results_dir(tmp_path) / SECOND_NAME)["base"] is None


def test_main_with_a_dirty_tree_writes_a_dirty_file_that_never_becomes_the_base(tmp_path: Path) -> None:
    a_seed(tmp_path)
    write_json(results_dir(tmp_path) / BASE_NAME, base_doc([("seed-loop", True)]))
    run_main(tmp_path, answering(), git=git_says(SHA, True), at=FIRST)
    dirty = "20261121T100000Z-0123456-dirty.json"
    assert listing(tmp_path) == [BASE_NAME, dirty]
    assert read_doc(results_dir(tmp_path) / dirty)["dirty"] is True

    run_main(tmp_path, answering(), at=SECOND)
    assert read_doc(results_dir(tmp_path) / SECOND_NAME)["base"] == BASE_NAME


def test_main_with_runs_not_a_whole_number_of_at_least_1_returns_2_before_any_model_call(
    tmp_path: Path,
) -> None:
    a_seed(tmp_path)
    for value in ("0", "-1", "abc", "1.5"):
        run = run_main(tmp_path, answering(), environ=ENVIRON | {"RUNS": value})
        assert run.code == 2, (value, run.text())
        assert run.calls == 0, (value, run.calls)
        assert run.text().strip(), f"RUNS={value}: no reason said"


def test_main_runs_every_case_runs_times_and_three_when_runs_is_not_set(tmp_path: Path) -> None:
    unset = tmp_path / "unset"
    a_seed(unset)
    run_main(unset, answering(), environ={k: v for k, v in ENVIRON.items() if k != "RUNS"}, at=FIRST)
    doc = read_doc(results_dir(unset) / FIRST_NAME)
    assert doc["runs"] == 3
    assert {len(c["seconds"]) for c in doc["cases"]} == {3}

    two = tmp_path / "two"
    a_seed(two)
    run_main(two, answering(), environ=ENVIRON | {"RUNS": "2"}, at=FIRST)
    doc = read_doc(results_dir(two) / FIRST_NAME)
    assert doc["runs"] == 2
    assert {len(c["seconds"]) for c in doc["cases"]} == {2}


def test_main_on_a_dataset_error_says_it_and_returns_2_before_any_model_call(tmp_path: Path) -> None:
    a_seed(tmp_path)
    (tmp_path / "evals" / "bad.jsonl").write_text("це не JSON\n", encoding="utf-8")
    run = run_main(tmp_path, answering())
    assert run.code == 2, run.text()
    assert run.calls == 0
    assert "bad.jsonl:1" in run.text(), run.text()


def test_main_on_a_base_that_cannot_be_read_says_why_with_the_advice_and_returns_3_before_any_call(
    tmp_path: Path,
) -> None:
    whole = base_doc([("seed-route", True)])
    for label, text in (
        ("not-json", '{"format": 1, "cases": ['),
        ("format-2", None),
        ("no-regressions", None),
    ):
        root = tmp_path / label
        a_seed(root)
        path = results_dir(root) / BASE_NAME
        if label == "format-2":
            write_json(path, whole | {"format": 2})
        elif label == "no-regressions":
            write_json(path, {k: v for k, v in whole.items() if k != "regressions"})
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(str(text), encoding="utf-8")
        run = run_main(root, answering())
        assert run.code == 3, (label, run.text())
        assert run.calls == 0, (label, run.calls)
        assert BASE_NAME in run.text(), (label, run.text())
        assert ADVICE in run.text().casefold(), (label, run.text())


def test_main_on_any_other_exception_says_its_class_and_text_and_returns_3(tmp_path: Path) -> None:
    a_seed(tmp_path)

    def broken_git(root: Path) -> tuple[str, bool]:
        raise RuntimeError("git is gone")

    run = run_main(tmp_path, answering(), git=broken_git)
    assert run.code == 3, run.text()
    assert "RuntimeError" in run.text() and "git is gone" in run.text(), run.text()


def test_seam5_a_run_on_tmp_path_writes_under_it_and_never_into_the_repository_folder(tmp_path: Path) -> None:
    before = snapshot(REPO_RESULTS)
    a_seed(tmp_path)
    run_main(tmp_path, answering(), at=FIRST)
    assert (results_dir(tmp_path) / FIRST_NAME).is_file()
    assert snapshot(REPO_RESULTS) == before
