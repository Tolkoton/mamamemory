#!/usr/bin/env python3
"""The end of a design stage: committed, and the next step left on record — not in a reply (board 218).

    python3 .claude/hooks/design_stage.py close <stage> --next <stage|done> --turn session|owner
                 [--not-before <ISO date/time>] [--needs <text>] [--approved «<owner's words>»] [--notified] [files…]
    python3 .claude/hooks/design_stage.py next [--json]      # what is next, whose turn, from what date (exit 4: no record)
    python3 .claude/hooks/design_stage.py baseline [--projects FILE] [--since YYYY-MM-DD]   # the table of item 1
    python3 .claude/hooks/design_stage.py metric --from YYYY-MM-DD --to YYYY-MM-DD [--projects FILE]   # one number

WHY. upwork-sales-engine, 2026-11-21 … 2026-12-02: goals, ten sealed journeys, M1–M3, eleven ADRs and a PoC lay in
`git add` for eleven days — no design command named `commit_checkpoint.sh`, and the rules' «`git add` and a suggested
message» read as the design's end too. The session ended on 2026-11-27 with «Вранці: …»: the next step (a check at
+1 and +7 days, M4) lived in a reply and in a proposal without a date, and the watchdog saw «nothing can move» —
it reads the board and the slice DAG, and a project in design has neither (tasks/done/218-…/task.md).

THE STAGE AND ITS SEAL. `close` refuses a stage without its seal (exit 3, nothing written, nothing committed):
    goals                 `.claude/state/goals/goals.sha256` names the sha256 of `.engine/goals.md`
    journey:<unit>        `.claude/state/journeys/<unit>.sha256` names its file's sha256 (index, j-N, interference)
    contract:<slug>       `.claude/state/contracts/<slug>.sha256` names the sha256 of `.engine/slices/<slug>.md`
    dag:<feature>         the feature's slice DAG is written: `.engine/architecture/feature/<feature>.md` with its
                          section «Slices (the DAG)», or `.engine/architecture/feature-dag.json` whose "feature" it is
    M1 M2 M3 M4 mvp onboard   no seal file exists for these: `--approved` carries the owner's words that approved the
                          stage, verbatim; without them the stage is not closed
The sealed file itself (and the files named) is staged with the record.

THE RECORD. One line under `## Design — next step` at the top of `.engine/PROGRESS.md`, replaced at each close:
    Design next: <stage> · turn: session|owner · not before: <UTC|—> · needs: <text|—> · after: <stage> · at: <UTC> · notified: <UTC|—>
`next` reads it back as the three answers — what next, whose turn, from what date; `--next done` says the design
is finished (the slice DAG and board 314 take over). A `--not-before` in the future also writes a record «come back
at a time» (`wake_at.py`, board 322): a dated check is a record, not a proposal without a date. `--notified` says the
owner has been told already (a card in `tasks/blocked/`, a PushNotification): the watchdog does not tell them again.

THE COMMIT. On an `unattended/*` branch: `commit_checkpoint.sh --staged design-<stage>` — the script that holds the
branch rule itself (a hook never sees a command run from inside a script). On any other branch: the files are staged
and one line says the commit is the owner's — `main` and feature branches are a human's checkpoint.

The watchdog reads the record (`stall_check.py`): an empty board with the session's turn and no movement wakes the
session; the owner's turn not yet told is one line to the owner; a date not reached is silence until it.

Exit: 0 done; 3 refused (no seal, the commit refused); 4 no record (`next`); 2 usage.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import TypedDict

HERE = Path(__file__).resolve().parent
PROGRESS_REL = Path(".engine/PROGRESS.md")
SECTION = "## Design — next step"
LINE_RE = re.compile(r"^Design next: (?P<next>.+?) · turn: (?P<turn>session|owner) · not before: (?P<not_before>\S+)"
                     r" · needs: (?P<needs>.*?) · after: (?P<after>.+?) · at: (?P<at>\S+)(?: · notified: (?P<notified>\S+))?\s*$",
                     re.MULTILINE)
APPROVED_STAGES = {"M1", "M2", "M3", "M4", "mvp", "onboard"}
SEAL_DIRS = {"goals": ".claude/state/goals", "journey": ".claude/state/journeys", "contract": ".claude/state/contracts"}
HOUR = 3600.0
EXIT_OK, EXIT_USAGE, EXIT_REFUSED, EXIT_NONE = 0, 2, 3, 4


def utc(epoch: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


def parse_when(text: str) -> float | None:
    """An ISO date or time (no zone — UTC); a bare date is its midnight UTC."""
    raw = text.strip().replace("Z", "+00:00").replace("z", "+00:00")
    try:
        when = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return (when.replace(tzinfo=UTC) if when.tzinfo is None else when).timestamp()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


def project_root() -> Path:
    given = os.environ.get("CLAUDE_PROJECT_DIR", "").strip()
    if given and Path(given).is_dir():
        return Path(given).resolve()
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=False)
    return Path(top.stdout.strip()).resolve() if top.returncode == 0 and top.stdout.strip() else Path.cwd()


def git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False)


# --- the seal of a stage -------------------------------------------------------------------------------------------

def seal_file(root: Path, kind: str, name: str) -> Path:
    return root / SEAL_DIRS[kind] / f"{'goals' if kind == 'goals' else name}.sha256"


def sealed(root: Path, record: Path) -> tuple[bool, str]:
    """(the file the seal names has that sha256, its path relative to root)."""
    if not record.is_file():
        return False, ""
    parts = record.read_text(encoding="utf-8").split()
    if len(parts) < 2:
        return False, ""
    return sha256(root / parts[1]) == parts[0], parts[1]


def dag_written(root: Path, feature: str) -> str:
    artifact = Path(".engine/architecture/feature") / f"{feature}.md"
    if (root / artifact).is_file() and re.search(r"^#+ .*Slices \(the DAG\)", (root / artifact).read_text(encoding="utf-8"), re.MULTILINE):
        return artifact.as_posix()
    dag = Path(".engine/architecture/feature-dag.json")
    try:
        if json.loads((root / dag).read_text(encoding="utf-8")).get("feature") == feature:
            return dag.as_posix()
    except (OSError, ValueError, AttributeError):
        pass
    return ""


def stage_seal(root: Path, stage: str, approved: str) -> tuple[bool, str, list[str]]:
    """(sealed, why not, the stage's own files to stage)."""
    kind, _, name = stage.partition(":")
    if stage == "goals":
        ok, rel = sealed(root, seal_file(root, "goals", ""))
        return ok, "" if ok else "the goals document is not the sealed one (goals.py status)", [rel] if ok else []
    if kind in ("journey", "contract") and name:
        ok, rel = sealed(root, seal_file(root, kind, name))
        return ok, "" if ok else f"{stage} has no seal matching its file", [rel] if ok else []
    if kind == "dag" and name:
        rel = dag_written(root, name)
        return bool(rel), "" if rel else f"no slice DAG of the feature {name}", [rel] if rel else []
    if stage in APPROVED_STAGES:
        ok = len(approved.strip()) >= 2
        return ok, "" if ok else f"{stage} has no seal file: --approved must carry the owner's words, verbatim", []
    return False, (f"unknown stage {stage!r}: goals, journey:<unit>, contract:<slug>, dag:<feature>, "
                   + ", ".join(sorted(APPROVED_STAGES))), []


# --- the record --------------------------------------------------------------------------------------------------

def read_record(text: str) -> dict[str, str] | None:
    found = LINE_RE.search(text)
    if found is None:
        return None
    record = {k: (v or "—").strip() for k, v in found.groupdict().items()}
    return record


def record_line(record: dict[str, str]) -> str:
    return (f"Design next: {record['next']} · turn: {record['turn']} · not before: {record['not_before']} · "
            f"needs: {record['needs']} · after: {record['after']} · at: {record['at']} · notified: {record['notified']}")


def write_record(root: Path, record: dict[str, str]) -> None:
    path = root / PROGRESS_REL
    text = path.read_text(encoding="utf-8") if path.is_file() else "# PROGRESS\n"
    block = f"{SECTION}\n{record_line(record)}\n"
    if SECTION in text:
        text = re.sub(re.escape(SECTION) + r"\n(?:Design next: [^\n]*\n)?", lambda _m: block, text, count=1)
    else:
        lines = text.split("\n", 1)
        head, rest = (lines[0], lines[1] if len(lines) > 1 else "") if lines[0].startswith("# ") else ("", text)
        text = (f"{head}\n\n{block}\n{rest.lstrip(chr(10))}" if head else f"{block}\n{rest}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def answers(record: dict[str, str] | None, now: float) -> str:
    if record is None:
        return "no design record: .engine/PROGRESS.md has no «Design next:» line"
    if record["next"] == "done":
        return f"design finished after {record['after']} ({record['at']}): the slice DAG and the board take over"
    when = parse_when(record["not_before"]) if record["not_before"] != "—" else None
    date = "now" if when is None or when <= now else f"not before {record['not_before']}"
    needs = "" if record["needs"] == "—" else f"; needs: {record['needs']}"
    return f"next: {record['next']}; turn: {record['turn']}; from: {date}{needs} (after {record['after']}, {record['at']})"


# --- commands ----------------------------------------------------------------------------------------------------

def cmd_close(root: Path, a: argparse.Namespace, now: float) -> int:
    ok, why, own = stage_seal(root, a.stage, a.approved or "")
    if not ok:
        print(f"NOT SEALED: {why}. Nothing recorded, nothing committed.", file=sys.stderr)
        return EXIT_REFUSED
    not_before = "—"
    if a.not_before:
        when = parse_when(a.not_before)
        if when is None:
            print(f"--not-before {a.not_before!r} is not an ISO date or time", file=sys.stderr)
            return EXIT_USAGE
        not_before = utc(when)
    record = {"next": a.next.strip(), "turn": a.turn, "not_before": not_before, "needs": (a.needs or "—").strip() or "—",
              "after": a.stage + (f" (approved: «{a.approved.strip()}»)" if a.stage in APPROVED_STAGES else ""),
              "at": utc(now), "notified": utc(now) if a.notified else "—"}
    write_record(root, record)
    print(f"recorded: {answers(record, now)}")
    if not_before != "—" and (parse_when(not_before) or 0) > now:
        sys.path.insert(0, str(HERE.parent / "unattended"))
        import wake_at
        added = wake_at.add(root, not_before, f"design: {record['next']} — not before {not_before} (after {record['after']})",
                            datetime.fromtimestamp(now, UTC))
        print(f"come back at a time: wake_at record {added['id']} at {not_before}")
    paths = [PROGRESS_REL.as_posix(), *own, *a.files]
    staged = git(root, "add", "--", *paths)
    if staged.returncode != 0:
        print(f"git add failed: {staged.stderr.strip()}", file=sys.stderr)
        return EXIT_REFUSED
    branch = git(root, "branch", "--show-current").stdout.strip()
    message = f"design({a.stage}): stage closed; next — {record['next']} ({record['turn']}'s turn)"
    if not branch.startswith("unattended/"):
        print(f"COMMIT IS THE OWNER'S: on branch {branch or '(detached)'} the stage {a.stage} is staged; "
              f"suggested message: «{message}»")
        return EXIT_OK
    script = root / ".claude/unattended/commit_checkpoint.sh"
    if not script.is_file():
        script = HERE.parent / "unattended/commit_checkpoint.sh"
    done = subprocess.run(["bash", str(script), "--staged", f"design-{a.stage.replace(':', '-')}", message],
                          capture_output=True, text=True, check=False, env={**os.environ, "CLAUDE_PROJECT_DIR": str(root)})
    sys.stdout.write(done.stdout)
    sys.stderr.write(done.stderr)
    return EXIT_OK if done.returncode == 0 else EXIT_REFUSED


def cmd_next(root: Path, as_json: bool, now: float) -> int:
    path = root / PROGRESS_REL
    record = read_record(path.read_text(encoding="utf-8")) if path.is_file() else None
    print(json.dumps(record, ensure_ascii=False) if as_json else answers(record, now))
    return EXIT_OK if record is not None else EXIT_NONE


# --- the measurement (item 1 and the forecast) ---------------------------------------------------------------------

def projects_of(listing: Path | None) -> list[Path]:
    path = listing or Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "claude-engine" / "projects.txt"
    found = [Path(line.strip()).expanduser() for line in path.read_text(encoding="utf-8").splitlines()
             if line.strip() and not line.lstrip().startswith("#")] if path.is_file() else []
    engine = HERE.parents[1]
    return found + ([engine] if engine.resolve() not in {p.resolve() for p in found} else [])


def seal_events(root: Path) -> list[tuple[str, float, str, str]]:
    """(stage, sealed at — the seal file's mtime, the sealed file, its sha256) of every seal the project holds."""
    out = []
    for kind, folder in SEAL_DIRS.items():
        for record in sorted((root / folder).glob("*.sha256")) if (root / folder).is_dir() else []:
            parts = record.read_text(encoding="utf-8").split()
            if len(parts) >= 2:
                stage = "goals" if kind == "goals" else f"{kind}:{record.stem}"
                out.append((stage, record.stat().st_mtime, parts[1], parts[0]))
    return out


def committed_within(root: Path, rel: str, digest: str, when: float) -> bool:
    """A commit within an hour of the seal (either side) holds the sealed file with the sealed content."""
    log = git(root, "log", "--all", "--format=%H %ct", f"--since={int(when - HOUR)}", f"--until={int(when + HOUR)}", "--", rel)
    for line in log.stdout.splitlines():
        commit, _, _stamp = line.partition(" ")
        blob = subprocess.run(["git", "-C", str(root), "show", f"{commit}:{rel}"], capture_output=True, check=False)
        if blob.returncode == 0 and hashlib.sha256(blob.stdout).hexdigest() == digest:
            return True
    return False


def uncommitted(root: Path) -> tuple[int, float | None]:
    raw = git(root, "status", "--porcelain", "-z").stdout.split("\0")
    files, oldest, skip = 0, None, False
    for item in raw:
        if skip or len(item) < 4:
            skip = False
            continue
        skip = item[0] in "RC"
        files += 1
        try:
            mtime = (root / item[3:]).stat().st_mtime
        except OSError:
            continue
        oldest = mtime if oldest is None else min(oldest, mtime)
    return files, oldest


class Row(TypedDict):
    project: str
    stages: int
    committed: int
    late: list[str]
    files: int
    oldest: str


def measure(projects: list[Path], start: float, end: float) -> list[Row]:
    rows = []
    for root in projects:
        if not (root / ".git").exists():
            continue
        events = [(s, w, r, d) for s, w, r, d in seal_events(root) if start <= w < end]
        late = [s for s, w, r, d in events if not committed_within(root, r, d, w)]
        files, oldest = uncommitted(root)
        rows.append(Row(project=root.name, stages=len(events), committed=len(events) - len(late), late=late,
                        files=files, oldest=utc(oldest) if oldest else "—"))
    return rows


def cmd_baseline(a: argparse.Namespace, now: float) -> int:
    start = parse_when(a.since) or 0.0
    print("| Проєкт | Етапів дизайну з печаткою | З commit-ом протягом години | Без commit-а | Файлів без commit-а зараз | Найстаріший з |")
    print("|---|---|---|---|---|---|")
    for row in measure(projects_of(a.projects), start, now + 1):
        print(f"| {row['project']} | {row['stages']} | {row['committed']} | {len(row['late'])} | {row['files']} | {row['oldest']} |")
    return EXIT_OK


def cmd_metric(a: argparse.Namespace) -> int:
    start, end = parse_when(a.from_), parse_when(a.to)
    if start is None or end is None:
        print("--from and --to are ISO dates", file=sys.stderr)
        return EXIT_USAGE
    print(sum(len(row["late"]) for row in measure(projects_of(a.projects), start, end)))
    return EXIT_OK


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Close a design stage: commit it and record the next step (board 218).")
    sub = parser.add_subparsers(dest="cmd", required=True)
    close = sub.add_parser("close")
    close.add_argument("stage")
    close.add_argument("--next", required=True)
    close.add_argument("--turn", required=True, choices=("session", "owner"))
    close.add_argument("--not-before", default="")
    close.add_argument("--needs", default="")
    close.add_argument("--approved", default="")
    close.add_argument("--notified", action="store_true")
    close.add_argument("files", nargs="*")
    nxt = sub.add_parser("next")
    nxt.add_argument("--json", action="store_true")
    base = sub.add_parser("baseline")
    base.add_argument("--projects", type=Path, default=None)
    base.add_argument("--since", default="2026-11-01")
    metric = sub.add_parser("metric")
    metric.add_argument("--projects", type=Path, default=None)
    metric.add_argument("--from", dest="from_", required=True)
    metric.add_argument("--to", required=True)
    parser.add_argument("--now", type=float, default=None, help=argparse.SUPPRESS)
    a = parser.parse_args(argv)
    now = a.now if a.now is not None else time.time()
    if a.cmd == "close":
        return cmd_close(project_root(), a, now)
    if a.cmd == "next":
        return cmd_next(project_root(), a.json, now)
    if a.cmd == "baseline":
        return cmd_baseline(a, now)
    return cmd_metric(a)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
