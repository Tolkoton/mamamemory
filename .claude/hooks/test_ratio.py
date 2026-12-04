#!/usr/bin/env python3
"""The number: lines of tests per line of code, and how the services are checked — by a real call, a recording, or a fake.

    python3 .claude/hooks/test_ratio.py number [--root DIR] [--json]     # the project: one line (the daily digest reads it)
    python3 .claude/hooks/test_ratio.py slice <slug> [--base REV]         # the lines a slice added: its line of PROGRESS.md

WHY (board 331; docs/tasks/331-real-service-first.md, change (г)). Measured 2026-12-04: upwork-sales-engine 3.9 lines of
tests per line of code, mamamemory 3.4 (Python alone 5.8), and not one check of a service by a real call or a recording;
mamamemory's 2 467 green tests stood beside 33 real phrases of 61. The number is put before the owner every day (the
digest, board 509) and in every slice's line of `.engine/PROGRESS.md`.

WHAT IS COUNTED. Code — the files git knows or would add (tracked and untracked, not ignored) with CODE_EXTENSIONS (empty: the usual source extensions) under SOURCE_DIRS
(empty: everywhere), tests excluded; tests — the tracked files a test runner would read (recordings.is_test), whatever
the folder. Lines are lines of the files, blank ones too, as `wc -l` counts them. The service checks: `real` — the
slices whose last real call outside a session passed (service_check.py), `recorded` and `invented` — the recordings
under `tests/recordings/` (recordings.py), `fakes` — the test files that fake a service with no recording.

THE SIGNAL. Over 2 lines of tests to 1 of code is a signal to the simplifier with the lens `tests`
(`python3 .claude/hooks/simplifier.py request --lens tests`), never a refusal: the line says so.

Exit: 0; 2 usage. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import goals  # the project root
import product_eval  # load_env
import recordings  # is_test, inventory
import service_check  # the real calls

JsonObj = dict[str, Any]

SIGNAL_OVER = 2.0
DEFAULT_EXTENSIONS = ("py", "pyi", "js", "jsx", "ts", "tsx", "mjs", "go", "rs", "rb", "java", "kt", "swift", "php", "cs",
                      "vue", "svelte", "html")
SIGNAL = "сигнал simplifier-у: `python3 .claude/hooks/simplifier.py request --lens tests` (не заборона)"


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False).stdout


def kinds(root: Path) -> tuple[tuple[str, ...], tuple[str, ...]]:
    env = product_eval.load_env(root)
    ext = tuple(e.strip("'\". ").lower() for e in env.get("CODE_EXTENSIONS", "").replace(",", " ").split() if e.strip("'\". "))
    dirs = tuple(d.strip("'\"").rstrip("/") + "/" for d in env.get("SOURCE_DIRS", "").replace(",", " ").split() if d.strip("'\""))
    return ext or DEFAULT_EXTENSIONS, dirs


def side(rel: str, ext: tuple[str, ...], dirs: tuple[str, ...]) -> str | None:
    """'tests', 'code' or None (neither: a document, a recording, a file of another extension)."""
    if rel.rsplit(".", 1)[-1].lower() not in ext or recordings.is_recording(rel):
        return None
    if recordings.is_test(rel):
        return "tests"
    return "code" if not dirs or rel.startswith(dirs) else None


def ratio_text(tests: int, code: int) -> str:
    return f"{tests / code:.1f}".replace(".", ",") if code else "—"


def services(root: Path) -> JsonObj:
    found = recordings.inventory(root)
    last: dict[str, JsonObj] = {}
    for run in service_check.run_records(root):
        if run.get("in_session") is False:
            last[str(run["slug"])] = run
    return {"real": sum(1 for r in last.values() if r.get("verdict") == "PASS"), "recorded": len(found["recorded"]),
            "invented": len(found["invented"]), "fakes": len(found["fakes_without_source"]),
            "fake_lines": sum(f["lines"] for f in found["fakes_without_source"])}


def number(root: Path) -> JsonObj:
    ext, dirs = kinds(root)
    lines = {"code": 0, "tests": 0}
    for rel in recordings.tracked(root):
        which = side(rel, ext, dirs)
        if which:
            try:
                lines[which] += (root / rel).read_bytes().count(b"\n")
            except OSError:
                continue
    return {"code": lines["code"], "tests": lines["tests"], "ratio": round(lines["tests"] / lines["code"], 2) if lines["code"] else None,
            "signal": bool(lines["code"]) and lines["tests"] > SIGNAL_OVER * lines["code"], **services(root)}


def number_line(n: JsonObj) -> str:
    """The line of the digest and of `number`: Ukrainian, the owner reads it."""
    s = (f"тестів на рядок коду {ratio_text(n['tests'], n['code'])} ({n['tests']} / {n['code']}); перевірки сервісів: "
         f"справжнім викликом {n['real']}, записом {n['recorded']}, вигадкою збою {n['invented']}, "
         f"підробок без джерела {n['fakes']}")
    return s + (" — понад 2 до 1: сигнал simplifier-у, не заборона" if n["signal"] else "")


def slice_base(root: Path, slug: str) -> str | None:
    """Where the slice began: the row `opened` testing.py wrote for it."""
    path = root / ".claude/state/testing/rows.jsonl"
    base = None
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines() if path.is_file() else []:
        try:
            row = json.loads(raw)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("type") == "opened" and row.get("slice") == slug:
            base = str(row.get("base") or "") or base
    return base


def slice_number(root: Path, base: str) -> JsonObj:
    ext, dirs = kinds(root)
    lines = {"code": 0, "tests": 0}
    for row in git(root, "diff", "--numstat", base).splitlines():
        parts = row.split("\t")
        if len(parts) == 3 and parts[0].isdigit():
            which = side(parts[2], ext, dirs)
            if which:
                lines[which] += int(parts[0])
    for rel in git(root, "ls-files", "--others", "--exclude-standard").splitlines():
        which = side(rel, ext, dirs)
        if which:
            lines[which] += (root / rel).read_bytes().count(b"\n")
    return {"code": lines["code"], "tests": lines["tests"], "signal": bool(lines["code"]) and lines["tests"] > SIGNAL_OVER * lines["code"]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    n = sub.add_parser("number")
    n.add_argument("--root", default=None)
    n.add_argument("--json", action="store_true")
    s = sub.add_parser("slice")
    s.add_argument("slug")
    s.add_argument("--base", default=None)
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if getattr(args, "root", None) else goals.project_root()
    if args.command == "number":
        found = number(root)
        print(json.dumps(found, ensure_ascii=False) if args.json else number_line(found))
        return 0
    base = args.base or slice_base(root, args.slug)
    if not base:
        print(f"{args.slug}: no base — the slice never opened through `testing.py request {args.slug} --point a`; pass --base REV")
        return 2
    found = slice_number(root, base)
    line = (f"{args.slug}: тестів на рядок коду {ratio_text(found['tests'], found['code'])} "
            f"(додано {found['tests']} рядків тестів / {found['code']} коду від {base[:12]})")
    print(line + (f" — понад 2 до 1, {SIGNAL}" if found["signal"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
