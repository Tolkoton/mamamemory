"""Invariant tests of the slice trace-candidates: one test per rule of «Invariants» (I1–I4), on inputs
chosen by hand from each rule's «Domain» — the ones an implementation written for the obvious cases gets
wrong.

Written by the slice tester from the sealed contract `.engine/slices/trace-candidates.md`, without the
code. Every run of `main` takes its own folder under `tmp_path` (`tests.trace_export_world.run_main`).
"""

import copy
import itertools
import json
import random
from pathlib import Path
from typing import Any

from mamamemory import dataset, trace_export
from tests.trace_export_world import (
    CLOCK,
    FAILED,
    LATER,
    M_0C4E,
    M_4ACC,
    MARK,
    OTHER,
    OWNER,
    WHEN_Q,
    WHICH,
    call,
    case_row,
    drafts_files,
    everything_written,
    loop_input,
    probe,
    probe_rows,
    read_jsonl,
    route_input,
    run_main,
    step,
    turn,
    turns_path,
    when_input,
    write_accounts,
    write_jsonl,
)


def listed(root: Path) -> None:
    write_accounts(root, f"{OWNER} власник 2026-11-21")


def foreign(n: int, account: str) -> dict[str, Any]:
    """A row of an account outside the list: a candidate on every count, every field of it marked."""
    at = f"2026-11-19T03:0{n}:03.03030{n}+00:00"
    exchange = {
        "said": "zzforeign said",
        "answered": "zzforeign answered",
        "at": at,
        "message_id": f"zzforeign-x-{n}",
    }
    row = turn(
        f"zzforeign-m-{n}",
        at,
        account=account,
        conversation=f"zzforeign-c-{n}",
        text=f"zzforeign фраза {n}",
        reply=("when", f"Не зрозуміла zzforeign {n}"),
        seconds=21.5,
        calls=[call("tools", "ServerError")],
        error="zzforeign-error",
        path=[
            step("loop", loop_input(at, [exchange], memory="zzforeign пам'ять"), "tasks_add"),
            step("route", route_input({"id": "zzforeign-plan", "kind": "plan"}, ["zzforeign задача"]), "yes"),
        ],
    )
    return row | {
        "revision": "zzforeign-rev",
        "intent": "zzforeign-intent",
        "tools": [{"name": "tasks_add", "args": {"title": "zzforeign задача"}}],
    }


def test_I1_no_field_of_a_row_of_an_unlisted_account_but_account_reaches_a_file_or_say(
    tmp_path: Path,
) -> None:
    owner_rows = [
        turn("m-owner-1", "2026-11-21T08:00:00.000000+00:00", conversation="c-1", reply=("text", WHICH)),
        turn("m-owner-2", "2026-11-21T08:01:00.000000+00:00", conversation="c-2"),
    ]
    scenes: list[tuple[str, bool, list[dict[str, Any]], list[str], dict[str, str], int]] = [
        ("empty", False, [], [], {}, 0),
        ("only-others", False, [foreign(1, OTHER), foreign(2, OTHER)], [OTHER, OTHER], {}, 1),
        (
            "mixed",
            True,
            [
                foreign(3, "123456789"),
                *probe_rows(),
                foreign(4, "12345678901"),
                *owner_rows,
                foreign(5, "walker2"),
            ],
            ["123456789", "12345678901", "walker2"],
            {"DRAFT": f"m-owner-2,{M_4ACC}"},
            1,
        ),
        ("walker-only-list", False, [*probe_rows()[:3], foreign(6, OWNER), *probe_rows()[3:]], [], {}, 1),
    ]
    for name, with_owner, turns, ids, environ, code in scenes:
        root = tmp_path / name
        if with_owner:
            listed(root)
        run = run_main(root, turns, ids, environ=environ)
        assert run.code == code, (name, run.text())
        written = everything_written(root, run)
        assert "zzforeign" not in written, (name, written)
        assert "03.03030" not in written, (name, written)


def test_I2_every_written_draft_loads_with_expect_none_and_repeats_no_id_already_in_evals_local(
    tmp_path: Path,
) -> None:
    def rows() -> list[dict[str, Any]]:
        t = [f"2026-11-21T08:0{minute}:00.000000+00:00" for minute in range(8)]
        exchanges = [{"said": "додай задачу", "answered": WHEN_Q, "at": t[0], "message_id": "m-earlier"}]
        return [
            *probe_rows(),
            turn(
                "m-route",
                t[1],
                conversation="c-1",
                reply=("text", WHICH),
                path=[
                    step("short", when_input(t[1]), "not_answer"),
                    step(
                        "route",
                        route_input({"id": "p-1", "kind": "plan", "fingerprint": "f-1"}, ["Купити хліб"])
                        | {"seen": ["Купити хліб"]},
                        "schedule",
                    ),
                ],
            ),
            turn(
                "m-loop",
                t[2],
                conversation="c-2",
                reply=("text", WHICH),
                path=[
                    step("loop", loop_input(t[2], exchanges) | {"extra": True}, "none"),
                    step("which", None, "asked"),
                ],
            ),
            turn(
                "m-when",
                t[3],
                conversation="c-3",
                reply=("text", FAILED),
                path=[step("short", when_input(t[3]))],
            ),
            turn(
                "m-pending",
                t[4],
                conversation="c-4",
                reply=("text", WHICH),
                path=[step("pending", None, "yes")],
            ),
            turn(
                "m-cut",
                t[5],
                conversation="c-5",
                reply=("text", WHICH),
                context_cut=True,
                path=[step("loop")],
            ),
            turn("m-retry", t[6], conversation="c-6", reply=("text", WHICH), seconds=19.0),
            turn("m-retry", t[7], conversation="c-6", reply=("text", WHICH), seconds=1.0),
            turn("m-hand", t[7], conversation="c-7", reply=("text", WHICH)),
            turn("m-agent", t[7], conversation="c-8", seconds=16.0),
        ]

    empty = tmp_path / "empty"
    full = tmp_path / "full"
    local = full / "evals" / "local"
    write_jsonl(
        local / "drafts-20261120T090000Z.jsonl",
        [case_row("trace-m-agent", "loop", {"no_tool": True}), case_row("trace-m-old")],
    )
    write_jsonl(local / "mine.jsonl", [case_row("trace-m-hand", "when", {"not_answer": True})])
    write_jsonl(local / "turns" / "turns-20261120T090000Z.jsonl", [probe(M_0C4E) | {"flags": []}])
    (local / "results").mkdir()
    (local / "results" / "20261121T100000Z-0123456.json").write_text("{}\n", encoding="utf-8")
    (local / "eval-run.log").write_text("прогін\n", encoding="utf-8")

    for root in (empty, full):
        listed(root)
        drafted = 0
        for at in (CLOCK, LATER):
            known = {c.id for c in dataset.load(dataset.local_paths(root))}
            old_files = set(drafts_files(root))
            run_main(root, rows(), [], environ={"DRAFT": f"m-loop,{M_4ACC}"}, at=at)
            dataset.load(dataset.local_paths(root))  # no id twice in evals/local/*.jsonl
            for path in sorted(set(drafts_files(root)) - old_files):
                cases = dataset.load([path])
                assert all(c.expect is None for c in cases), (path, cases)
                assert not {c.id for c in cases} & known, (path, sorted({c.id for c in cases} & known))
                drafted += len(cases)
        assert drafted > 0, root


def test_I3_a_run_removes_or_changes_no_existing_line_of_evals_local_jsonl(tmp_path: Path) -> None:
    listed(tmp_path)
    local = tmp_path / "evals" / "local"
    agent = case_row("trace-m-agent", "route", {"intent": "yes"})
    write_jsonl(local / "drafts-20261120T090000Z.jsonl", [agent, case_row("trace-m-waits")])
    (local / "mine.jsonl").write_text(
        json_line(case_row("trace-m-hand", "when", {"not_answer": True})) + "\n\n", encoding="utf-8"
    )
    write_jsonl(
        local / f"drafts-{MARK}.jsonl",
        [case_row("trace-m-same-second", "loop", {"no_tool": True})],
    )
    rows = [
        *probe_rows(OWNER),
        turn("m-agent", "2026-11-21T08:00:00.000000+00:00", conversation="c-1", reply=("text", WHICH)),
        turn("m-new", "2026-11-21T08:01:00.000000+00:00", conversation="c-2", reply=("text", FAILED)),
    ]

    def jsonl_lines() -> dict[str, list[str]]:
        return {p.name: p.read_text(encoding="utf-8").splitlines() for p in sorted(local.glob("*.jsonl"))}

    # the same second as a drafts file already there; a new second; that second again
    for at in (CLOCK, LATER, LATER):
        before = jsonl_lines()
        run_main(tmp_path, rows, [], at=at)
        after = jsonl_lines()
        for name, lines in before.items():
            assert name in after, (at, name, sorted(after))
            assert after[name][: len(lines)] == lines, (at, name)


def json_line(row: dict[str, Any]) -> str:
    return json.dumps(row, ensure_ascii=False)


def test_I4_the_flags_and_the_row_of_every_draft_do_not_depend_on_the_order_read_turns_gave(
    tmp_path: Path,
) -> None:
    first_at, retry_at = "2026-11-21T10:00:00.100000+00:00", "2026-11-21T10:00:05.200000+00:00"
    same_at = "2026-11-21T10:03:00.000000+00:00"
    rows = [
        turn(
            "m-1",
            first_at,
            conversation="c-1",
            text="видали його",
            reply=("text", WHICH),
            seconds=18.0,
            path=[step("loop", loop_input(first_at), "none"), step("which", None, "asked")],
        ),
        turn(
            "m-1",
            retry_at,
            conversation="c-1",
            text="видали його",
            reply=("text", WHICH),
            seconds=2.0,
            path=[
                step("loop", loop_input(retry_at, memory="# MEMORY.md\n\n## Фокус\n- нотаріус"), "none"),
                step("which", None, "asked"),
            ],
        ),
        turn("m-q1", "2026-11-21T10:01:00.000000+00:00", conversation="c-1", reply=("when", WHEN_Q)),
        turn("m-q2", "2026-11-21T10:02:00.000000+00:00", conversation="c-1", reply=("when", WHEN_Q)),
        turn("m-ea", same_at, conversation="c-2", reply=("when", WHEN_Q)),
        turn("m-eb", same_at, conversation="c-2", reply=("when", WHEN_Q)),
        probe(M_0C4E),
    ]
    expected = {
        ("m-1", first_at): ["not_understood", "slow"],
        ("m-1", retry_at): ["not_understood"],
        ("m-q1", "2026-11-21T10:01:00.000000+00:00"): [],
        ("m-q2", "2026-11-21T10:02:00.000000+00:00"): ["repeat"],
        ("m-ea", same_at): [],
        ("m-eb", same_at): ["repeat"],
        (M_0C4E, "2026-11-20T17:55:51.292080+00:00"): [],
    }
    for permutation in itertools.permutations(range(len(rows))):
        given = [copy.deepcopy(rows[i]) for i in permutation]
        found = trace_export.flags(given)
        assert {
            (r["message_id"], r["at"]): sorted(f) for r, f in zip(given, found, strict=True)
        } == expected, permutation

    # newest write (at + seconds) first, as gcloud gives them: the slow first attempt before its retry
    gcloud = [5, 4, 3, 2, 0, 1, 6]
    shuffled = [random.Random(seed).sample(range(len(rows)), len(rows)) for seed in (1, 2, 3)]
    inputs = {
        "trace-m-1": loop_input(first_at),
        "trace-m-q2": loop_input("2026-11-21T10:02:00.000000+00:00"),
        "trace-m-eb": loop_input(same_at),
    }
    for number, order in enumerate([gcloud, gcloud[::-1], list(range(len(rows))), *shuffled]):
        root = tmp_path / f"order-{number}"
        listed(root)
        run = run_main(root, [rows[i] for i in order], [])
        assert run.code == 0, (order, run.text())
        lines = read_jsonl(turns_path(root))
        assert {(r["message_id"], r["at"]): sorted(r["flags"]) for r in lines} == expected, order
        drafts = {c.id: c.input for path in drafts_files(root) for c in dataset.load([path])}
        assert drafts == inputs, order
