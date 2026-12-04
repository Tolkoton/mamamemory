#!/usr/bin/env python3
"""The yardstick of a product with a model in the loop: a dataset of real cases only, and its number.

    python3 .claude/hooks/product_eval.py check                       # every case has a real source and a checkable result; exit 1 on a finding
    python3 .claude/hooks/product_eval.py run [--k 3] [--adapter CMD] [--revision REV]   # k runs, a case passes only when all k pass
    python3 .claude/hooks/product_eval.py number [--revision REV] [--json]               # the last number of a revision

WHY (board 508; `.claude/references/product-eval.md`). mamamemory's eval had 235 cases, about 220 of them
invented by the agent for its own slice (`spike…`, `probe…`, `seed`), each checking one step of a decision;
the run said «no regressions», and mama's first real session (2026-11-27) gave 0 of 10. The owner
(2026-12-03): «нам треба заборонити йому генерити свої сценарії» — the dataset is built from real use of
the simplest working version, and from nothing else. An empty dataset is more honest than an invented one.

THE DATASET — `.engine/product-eval/dataset.json`, or the path in `PRODUCT_EVAL_DATASET` (`.claude/project.env`;
outside git when the goals speak of personal data — then only the owner's words stay in git). A JSON list:

    {"id": "t001",
     "source": {"trace": "<trace id>", "account": "<the real account>"}                 # a real conversation's trace
             | {"owner": "<the owner's words, verbatim>", "when": "2026-12-03, <place>"} # or the owner's words
               (+ "complaint": "c001" when it is a complaint of tests/conversations/complaints.json),
     "history": [{"who": "person" | "product", "text": "..."}],   # the conversation before the phrase
     "phrase": "what the person said",
     "wanted": "what the person wanted, one sentence",
     "expect": {"must": [CHECK, ...], "must_not": [CHECK, ...]},   # the result of the whole answer
     "pair": "t002"}                                               # optional: its «must not happen» twin
    CHECK = {"in": "recorded" | "shown" | "said", "contains": "text"} or {"in": ..., "matches": "regex"}

CHECK finds: a case with no source; a source that is a bare string; a source invented by the agent — a word
`spike`, `seed`, `probe`, `generated`, `synthetic`, `fake`, `invented`, `test`, `demo`, `example`, `sample`,
`mock`, `dummy` in its trace id or account; an owner source without the verbatim words or without a date in
`when`; a trace absent from `PRODUCT_EVAL_TRACES` when that directory is set; no phrase, no `wanted`, no check
of the result, a check of anything but what was recorded, shown or said; a repeated id; a pair that is not
there; an owner complaint (`tests/conversations/complaints.json`) that no case carries. The Stop gate runs it
whenever the dataset exists (gate.py, the product-eval guard).

RUN gives the cases to the product's adapter (`PRODUCT_EVAL_RUNNER`, or --adapter): a command that reads
`[{id, history, phrase}]` on stdin and prints `[{id, recorded, shown, said}]` (each a string or a list of
strings) — the real model against the deployed revision or the same code path. k runs (default 3); a case
passes only when all k pass (pass^k: one exact match from one run is never a verdict). Prints N of M, the
«first five minutes» separately (cases whose phrase is one of the first three of its conversation), every
failure, and what got worse against the previous run; writes `.engine/product-eval/runs/<time>-<rev>.json`
with the revision — ids and counts only, never the phrases or the answers — and `in_session`: whether it ran inside a
Claude Code session (any of CLAUDECODE, CLAUDE_CODE_SESSION_ID, CLAUDE_CODE_ENTRYPOINT, CLAUDE_PID set). Only a run outside one — the runner's, the operator's — is an external check
for `done_check.py record` (board 220): the builder's own run is not.

NUMBER prints the last recorded number of a revision (default HEAD): what board 220 and the reports read.

Exit: 0 fine; 1 a finding (check) or a failed case (run); 2 usage or the adapter failed; 4 nothing to check
(no dataset, an empty one for run, no run for the revision). Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import goals  # the project root: one reading of it

DATASET_REL = ".engine/product-eval/dataset.json"
RUNS_REL = ".engine/product-eval/runs"
COMPLAINTS_REL = "tests/conversations/complaints.json"
ENV_REL = ".claude/project.env"
EXIT_OK, EXIT_FOUND, EXIT_USAGE, EXIT_NONE = 0, 1, 2, 4

WHERE = ("recorded", "shown", "said")
FIRST_MINUTES = 3   # the first three phrases of a conversation: «перші п'ять хвилин»
INVENTED = re.compile(r"(?<![a-z])(spike|seed|probe|generated|synthetic|fake|invented|test|demo|example|sample|mock|dummy)(?![a-z])")
DATE = re.compile(r"^\s*\d{4}-\d{2}-\d{2}\b")

JsonObj = dict[str, Any]


# ------------------------------------------------------------------ reading


def load_env(root: Path) -> dict[str, str]:
    """KEY="value" lines of `.claude/project.env`; nothing else of the file is read."""
    path = root / ENV_REL
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^\s*([A-Z_][A-Z0-9_]*)=(.*)$", line)
        if match:
            value = match.group(2).strip()
            out[match.group(1)] = value[1:-1] if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'" else value
    return out


def dataset_path(root: Path, env: dict[str, str] | None = None) -> Path:
    given = (env if env is not None else load_env(root)).get("PRODUCT_EVAL_DATASET", "").strip()
    path = Path(given).expanduser() if given else Path(DATASET_REL)
    return path if path.is_absolute() else root / path


def dataset_rel(root: Path) -> str | None:
    """The dataset's path inside the repository (what the gate compares changed files with), or None outside it."""
    try:
        return dataset_path(root).resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return None


def load_dataset(path: Path) -> tuple[list[JsonObj] | None, str | None]:
    """(cases, None), (None, why it cannot be read), or (None, None) when there is none."""
    if not path.is_file():
        return None, None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        return None, f"{path}: not JSON: {exc}"
    if not isinstance(data, list) or not all(isinstance(c, dict) for c in data):
        return None, f"{path}: not a JSON list of cases"
    return data, None


def complaint_ids(root: Path) -> list[str]:
    path = root / COMPLAINTS_REL
    if not path.is_file():
        return []
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return []
    return [str(c.get("id")) for c in found if isinstance(c, dict) and c.get("id")] if isinstance(found, list) else []


# ------------------------------------------------------------------ check


def source_errors(cid: str, source: Any, traces: Path | None) -> list[str]:
    if source is None or source == "" or source == {}:
        return [f"{cid}: no source — a case comes from a real conversation's trace or from the owner's words"]
    if isinstance(source, str):
        invented = INVENTED.search(source.lower())
        why = f"invented by the agent («{invented.group(1)}»)" if invented else "a bare string"
        return [f"{cid}: source «{source}» is {why} — give {{trace, account}} of a real conversation or {{owner, when}}"]
    if not isinstance(source, dict):
        return [f"{cid}: source is not an object"]
    if "trace" in source:
        return _trace_errors(cid, source, traces)
    if "owner" in source:
        return _owner_errors(cid, source)
    return [f"{cid}: source has neither `trace` nor `owner` — nothing shows it is real"]


def _trace_errors(cid: str, source: JsonObj, traces: Path | None) -> list[str]:
    errors = []
    for key in ("trace", "account"):
        value = str(source.get(key) or "").strip()
        if not value:
            errors.append(f"{cid}: source.{key} is empty")
            continue
        invented = INVENTED.search(value.lower())
        if invented:
            errors.append(f"{cid}: source.{key} «{value}» is invented by the agent or a test account («{invented.group(1)}»)")
    trace = str(source.get("trace") or "").strip()
    if traces is not None and trace and not any(traces.glob(f"{glob_escape(trace)}*")):
        errors.append(f"{cid}: trace «{trace}» is not in {traces} (PRODUCT_EVAL_TRACES)")
    return errors


def _owner_errors(cid: str, source: JsonObj) -> list[str]:
    errors = []
    if not str(source.get("owner") or "").strip():
        errors.append(f"{cid}: source.owner is empty — the owner's words, verbatim")
    when = str(source.get("when") or "")
    if not DATE.match(when):
        errors.append(f"{cid}: source.when «{when}» has no date (YYYY-MM-DD, then the place)")
    return errors


def glob_escape(text: str) -> str:
    return re.sub(r"([*?\[])", r"[\1]", text)


def shape_errors(cid: str, case: JsonObj) -> list[str]:
    errors = []
    if not str(case.get("phrase") or "").strip():
        errors.append(f"{cid}: no phrase")
    if not str(case.get("wanted") or "").strip():
        errors.append(f"{cid}: no `wanted` — what the person wanted, one sentence")
    history = case.get("history", [])
    if not isinstance(history, list) or any(not isinstance(t, dict) or t.get("who") not in ("person", "product") for t in history):
        errors.append(f"{cid}: history is not a list of {{who: person|product, text}}")
    expect: JsonObj = case["expect"] if isinstance(case.get("expect"), dict) else {}
    checks = [c for side in ("must", "must_not") for c in (expect.get(side) or [])]
    if not checks:
        errors.append(f"{cid}: no check of the result (expect.must / expect.must_not) — what is recorded, shown or said")
    for c in checks:
        if not isinstance(c, dict) or c.get("in") not in WHERE or not (c.get("contains") or c.get("matches")):
            errors.append(f"{cid}: check {json.dumps(c, ensure_ascii=False)} is not {{in: recorded|shown|said, contains|matches}}"
                          " — the result of the answer, not a step of the decision")
        elif c.get("matches"):
            try:
                re.compile(str(c["matches"]))
            except re.error as exc:
                errors.append(f"{cid}: check matches «{c['matches']}» is not a regex: {exc}")
    return errors


def dataset_errors(root: Path, cases: list[JsonObj], env: dict[str, str]) -> list[str]:
    given = env.get("PRODUCT_EVAL_TRACES", "").strip()
    traces = (root / Path(given).expanduser()) if given else None
    errors: list[str] = []
    seen: set[str] = set()
    for n, case in enumerate(cases, 1):
        cid = str(case.get("id") or f"case #{n}")
        if not case.get("id"):
            errors.append(f"{cid}: no id")
        elif cid in seen:
            errors.append(f"{cid}: the id is repeated")
        seen.add(cid)
        errors += source_errors(cid, case.get("source"), traces)
        errors += shape_errors(cid, case)
    ids = {str(c.get("id")) for c in cases}
    errors += [f"{c.get('id')}: pair «{c['pair']}» is not in the dataset" for c in cases if c.get("pair") and str(c["pair"]) not in ids]
    carried = {str((c.get("source") or {}).get("complaint")) for c in cases if isinstance(c.get("source"), dict)}
    errors += [f"owner complaint {cid} ({COMPLAINTS_REL}) is in no case — the owner's complaints go into the dataset"
               for cid in complaint_ids(root) if cid not in carried]
    return errors


def all_errors(root: Path) -> tuple[int, list[str]]:
    env = load_env(root)
    cases, problem = load_dataset(dataset_path(root, env))
    if problem:
        return EXIT_FOUND, [problem]
    if cases is None:
        return EXIT_NONE, []
    errors = dataset_errors(root, cases, env)
    return (EXIT_FOUND if errors else EXIT_OK), errors


def cmd_check(root: Path) -> int:
    code, errors = all_errors(root)
    path = dataset_path(root)
    if code == EXIT_NONE:
        print(f"no dataset ({path}): nothing to check — it is built from real use of the simplest version, never invented")
        return code
    for message in errors:
        print(f"FINDING {message}")
    if code == EXIT_OK:
        cases, _ = load_dataset(path)
        cases = cases or []
        negative = sum(1 for c in cases if (c.get("expect") or {}).get("must_not"))
        print(f"{path}: {len(cases)} case(s), every one from a real source; {negative} with a «must not» side")
    return code


# ------------------------------------------------------------------ run


def observe(adapter: str, root: Path, cases: list[JsonObj]) -> dict[str, JsonObj]:
    given = [{"id": c["id"], "history": c.get("history") or [], "phrase": c["phrase"]} for c in cases]
    proc = subprocess.run(shlex.split(adapter), cwd=root, input=json.dumps(given, ensure_ascii=False), capture_output=True,
                          text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"the adapter failed (exit {proc.returncode}): {(proc.stderr or proc.stdout)[-500:]}")
    return {str(o.get("id")): o for o in json.loads(proc.stdout) if isinstance(o, dict)}


def _text(value: Any) -> str:
    if isinstance(value, list):
        return "\n".join(str(v) for v in value)
    return "" if value is None else str(value)


def holds(check: JsonObj, seen: JsonObj) -> bool:
    text = _text(seen.get(check["in"]))
    if check.get("matches"):
        return re.search(str(check["matches"]), text, re.IGNORECASE) is not None
    return str(check["contains"]).lower() in text.lower()


def broken(case: JsonObj, seen: JsonObj | None) -> list[str]:
    """What of the expected result did not hold in one run: `must 1 (said)`, `must_not 2 (recorded)`; `no answer`."""
    if seen is None:
        return ["no answer"]
    expect = case.get("expect") or {}
    out = [f"must {n} ({c['in']})" for n, c in enumerate(expect.get("must") or [], 1) if not holds(c, seen)]
    return out + [f"must_not {n} ({c['in']})" for n, c in enumerate(expect.get("must_not") or [], 1) if holds(c, seen)]


def first_minutes(case: JsonObj) -> bool:
    return sum(1 for t in case.get("history") or [] if isinstance(t, dict) and t.get("who") == "person") < FIRST_MINUTES


# Every variable Claude Code puts into the shells of a session: clearing one of them does not make a run external.
SESSION_MARKERS = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_PID")


def in_session() -> bool:
    """Whether this run is inside a Claude Code session — the builder's — by any of its markers (board 220)."""
    return any(os.environ.get(name) for name in SESSION_MARKERS)


def git_head(root: Path) -> str:
    return subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=False).stdout.strip()


def run_records(root: Path) -> list[JsonObj]:
    out = []
    for path in sorted((root / RUNS_REL).glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if isinstance(record, dict):
            out.append(record | {"file": path.relative_to(root).as_posix()})
    return sorted(out, key=lambda r: str(r.get("time")))


def cmd_run(root: Path, adapter: str | None, k: int, revision: str | None) -> int:
    env = load_env(root)
    adapter = adapter or env.get("PRODUCT_EVAL_RUNNER", "").strip()
    if not adapter:
        print(f"no adapter: set PRODUCT_EVAL_RUNNER in {ENV_REL} or pass --adapter")
        return EXIT_USAGE
    code, errors = all_errors(root)
    path = dataset_path(root, env)
    if code == EXIT_NONE:
        print(f"no dataset ({path}): nothing to run")
        return EXIT_NONE
    if errors:
        print("the dataset fails `product_eval.py check` — no number from it:\n" + "\n".join(f"  {e}" for e in errors))
        return EXIT_FOUND
    cases, _ = load_dataset(path)
    if not cases:
        print(f"{path}: empty — no number yet (an empty dataset is honest; an invented one is not)")
        return EXIT_NONE
    try:
        runs = [observe(adapter, root, cases) for _ in range(k)]
    except (RuntimeError, OSError, json.JSONDecodeError) as exc:
        print(f"no result from the adapter `{adapter}`: {exc}")
        return EXIT_USAGE
    failed: list[JsonObj] = []
    for case in cases:
        per_run = [broken(case, run.get(str(case["id"]))) for run in runs]
        if any(per_run):
            failed.append({"id": str(case["id"]), "runs_passed": sum(1 for b in per_run if not b),
                           "broken": sorted({b for bs in per_run for b in bs})})
    failed_ids = {f["id"] for f in failed}
    early = [c for c in cases if first_minutes(c)]
    previous = run_records(root)
    record: JsonObj = {"time": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), "revision": revision or git_head(root), "k": k,
              "in_session": in_session(),
              "dataset_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "cases": len(cases),
              "passed": len(cases) - len(failed),
              "first_minutes": {"cases": len(early), "passed": sum(1 for c in early if str(c["id"]) not in failed_ids)},
              "failed": failed, "passed_ids": [str(c["id"]) for c in cases if str(c["id"]) not in failed_ids]}
    worse = sorted(failed_ids & set(previous[-1].get("passed_ids") or [])) if previous else []
    out = root / RUNS_REL / f"{record['time'].replace(':', '').replace('.', '')}-{(record['revision'] or 'norev')[:7]}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record | {"worse": worse}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    by_id = {str(c["id"]): c for c in cases}
    for f in failed:
        c = by_id[f["id"]]
        print(f"FAIL {f['id']} «{c['phrase']}» — wanted: {c.get('wanted')}; passed {f['runs_passed']}/{k}; broken: {', '.join(f['broken'])}")
    for cid in worse:
        print(f"WORSE {cid}: passed in the previous run ({previous[-1]['file']}), fails now")
    print(f"pass^{k}: {record['passed']}/{record['cases']}; перші п'ять хвилин: "
          f"{record['first_minutes']['passed']}/{record['first_minutes']['cases']}; rev {record['revision'][:12]} → {out.relative_to(root)}")
    return EXIT_FOUND if failed else EXIT_OK


# ------------------------------------------------------------------ number


def _same_revision(a: str, b: str) -> bool:
    """A full sha and its abbreviation are the same revision."""
    return bool(a and b) and (a.startswith(b) or b.startswith(a))


def cmd_number(root: Path, revision: str | None, as_json: bool) -> int:
    rev = revision or git_head(root)
    found = [r for r in run_records(root) if rev and _same_revision(rev, str(r.get("revision") or ""))]
    if not found:
        print(f"no run recorded for revision {rev[:12] or '?'} ({RUNS_REL}/)")
        return EXIT_NONE
    last = found[-1]
    if as_json:
        print(json.dumps({k: last.get(k) for k in ("revision", "time", "k", "cases", "passed", "first_minutes", "file")}, ensure_ascii=False))
    else:
        fm = last.get("first_minutes") or {}
        print(f"{last.get('passed')}/{last.get('cases')} (pass^{last.get('k')}); перші п'ять хвилин {fm.get('passed')}/{fm.get('cases')}; "
              f"rev {str(last.get('revision'))[:12]}, {last.get('time')} — {last['file']}")
    return EXIT_OK


# ------------------------------------------------------------------ main


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check")
    run = sub.add_parser("run")
    run.add_argument("--adapter", default=None)
    run.add_argument("--k", type=int, default=3)
    run.add_argument("--revision", default=None, help="the deployed revision the adapter ran against (default: HEAD)")
    num = sub.add_parser("number")
    num.add_argument("--revision", default=None)
    num.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    root = goals.project_root()
    if args.command == "check":
        return cmd_check(root)
    if args.command == "number":
        return cmd_number(root, args.revision, args.json)
    if args.k < 1:
        parser.error("--k must be at least 1")
    return cmd_run(root, args.adapter, args.k, args.revision)


if __name__ == "__main__":
    sys.exit(main())
