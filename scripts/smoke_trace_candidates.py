"""Smoke F8 S4 (trace-candidates): `trace_export.main` with the real readers of `scripts/export_turns.py`
(`gcloud logging read` of the bucket `mamamemory-turns`) over the last 7 days, twice, then the live path of
the other accounts. Writes into `evals/local/` (outside git), as the operator's run does. Holds whatever else
is in the window: the eight probe rows of 2026-11-20 (walker) are there until 2026-11-27 17:54 UTC.

    GCP_PROJECT=pocket-lawyer-431614 uv run python scripts/smoke_trace_candidates.py
"""

import collections
import importlib.util
import json
import re
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

from mamamemory import dataset, trace_export

REPO = Path(__file__).resolve().parents[1]
LOCAL = REPO / "evals" / "local"
PROBE = [
    "d8dd5d5b0737469da82e207b453df362",
    "78c659ded1f74afc8b6fa4a349b859d4",
    "5c63765b4108412f86bdee2cf249346c",
    "ba40864546534f7994f663b7b77440f3",
    "4acc14b2d8604a2bbf6b1ca647e52087",
    "0c4e9cfe099b43ad9e064b9cb9698cf1",
    "0ff367691f3b45c19749788da766dc56",
    "109ef48625dd4fefa80d702cd8df6401",
]
DRAFT = [
    "4acc14b2d8604a2bbf6b1ca647e52087",
    "5c63765b4108412f86bdee2cf249346c",
    "109ef48625dd4fefa80d702cd8df6401",
]
EXPECTED = {f"trace-{DRAFT[0]}": "when", f"trace-{DRAFT[1]}": "loop", f"trace-{DRAFT[2]}": "route"}
OTHER_LINE = re.compile(r"Інший акаунт (\S+): (\d+) рядків")


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("export_turns", REPO / "scripts" / "export_turns.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(script: ModuleType) -> tuple[int, datetime, list[str]]:
    at = datetime.now(UTC)
    said: list[str] = []
    code = trace_export.main(
        REPO, {"DAYS": "7", "DRAFT": ",".join(DRAFT)}, script._turns, script._ids, lambda: at, said.append
    )
    print(f"--- run at {at.isoformat()}: exit {code}")
    for line in said:
        print(line)
    return code, at, said


def _mark(at: datetime) -> str:
    return at.strftime("%Y%m%dT%H%M%SZ")


def _rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _first_run(code: int, at: datetime, said: list[str], accounts: list[str]) -> list[str]:
    failures = []
    if code not in (0, 1):
        failures.append(f"run 1: exit {code}")
        return failures
    rows = _rows(LOCAL / "turns" / f"turns-{_mark(at)}.jsonl")
    found = {row["message_id"]: row for row in rows}
    missing = [mid for mid in PROBE if mid not in found]
    if missing:
        failures.append(f"run 1: probe rows missing from the turns file: {missing}")
    wrong = [
        mid
        for mid in PROBE
        if mid in found and (found[mid]["account"], found[mid]["flags"]) != ("walker", [])
    ]
    if wrong:
        failures.append(f"run 1: probe rows not walker with flags []: {wrong}")
    strangers = sorted({row["account"] for row in rows} - set(accounts))
    if strangers:
        failures.append(f"run 1: accounts outside the list in the turns file: {strangers}")
    drafts = {case.id: case.kind for case in dataset.load([LOCAL / f"drafts-{_mark(at)}.jsonl"])}
    if drafts != EXPECTED:
        failures.append(f"run 1: drafts {drafts}, expected {EXPECTED}")
    dataset.load(dataset.local_paths(REPO))
    if (code == 1) != (trace_export.REMINDER in said):
        failures.append("run 1: exit 1 and the reminder must come together")
    return failures


def _second_run(code: int, at: datetime, said: list[str], first: Path, before: bytes) -> list[str]:
    failures = []
    if code not in (0, 1):
        failures.append(f"run 2: exit {code}")
    if sum(line.endswith(": уже є") for line in said) < len(DRAFT):
        failures.append("run 2: fewer than three «уже є»")
    if (LOCAL / f"drafts-{_mark(at)}.jsonl").exists():
        failures.append("run 2: a new drafts file was written")
    if first.read_bytes() != before:
        failures.append("run 2: the first drafts file changed")
    return failures


def _live_others(at: datetime, said: list[str], accounts: list[str]) -> list[str]:
    """The other accounts' rows in the same window, read live (only `jsonPayload.account`)."""
    failures = []
    end = f' AND timestamp<="{at.isoformat()}"'
    named = sum(int(found.group(2)) for line in said if (found := OTHER_LINE.fullmatch(line)))
    since = at - timedelta(days=7)
    others = _accounts(trace_export.others_filter(accounts, since) + end)
    everyone = _accounts(trace_export.others_filter(["nobody"], since) + end)
    print(f"--- live: others {sum(others.values())} rows (the run named {named})")
    print(f"--- live: walker {everyone['walker']} rows")
    if sum(others.values()) != named:
        failures.append(f"live: {sum(others.values())} rows of other accounts, the run named {named}")
    if everyone["walker"] < len(PROBE):
        failures.append(
            f"live: {everyone['walker']} walker rows in the window, expected at least {len(PROBE)}"
        )
    return failures


def _accounts(filter: str) -> collections.Counter[str]:
    args = trace_export.gcloud_args(filter, "value(jsonPayload.account)")
    out = subprocess.run(args, capture_output=True, text=True, check=True).stdout
    return collections.Counter(line.strip() for line in out.splitlines() if line.strip())


def main() -> int:
    script = _script()
    accounts = trace_export.read_accounts(LOCAL / "accounts.txt")
    code, at, said = _run(script)
    failures = _first_run(code, at, said, accounts)
    if not failures:
        first = LOCAL / f"drafts-{_mark(at)}.jsonl"
        before = first.read_bytes()
        time.sleep(1.1)
        code2, at2, said2 = _run(script)
        failures += _second_run(code2, at2, said2, first, before)
        failures += _live_others(at, said, accounts)
    for failure in failures:
        print(f"FAIL {failure}")
    print("SMOKE PASSED" if not failures else f"SMOKE FAILED: {len(failures)}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
