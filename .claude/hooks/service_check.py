#!/usr/bin/env python3
"""Code that only talks to another service is checked by a real call, not by a test against an invented one.

    python3 .claude/hooks/service_check.py contract <slug>                 # the contract names its real call: 0 / 1 a finding
    python3 .claude/hooks/service_check.py run <slug> [--revision REV]     # the operator's or the runner's real call: 0 PASS, 1 FAIL
    python3 .claude/hooks/service_check.py glue PATH…                      # which paths are service glue (SERVICE_PATHS)

WHY (board 331; docs/tasks/331-real-service-first.md). upwork-sales-engine had three sign-in slices with 191 green
tests, 6 384 lines of them, against an Upwork and a Google the slice tester invented, and not one real sign-in; the
owner: «Ми прийдемо до реального сервісу, ми або залогінимося, або ні». A test against a fake the agent wrote proves
only that the agent agrees with itself. So the code whose job is to talk to a service — sign in, refresh a token,
read, send, turn the answer into our type — is held by a real call on the deployed revision, made outside the
builder's session, with a test account or read-only.

SERVICE GLUE. A path is glue when one of its folders matches SERVICE_PATHS of `.claude/project.env` (globs, matched
against each folder of the path; empty → `edges integrations clients adapters`). A slice whose «Goal» or «Seam»
names a glue path carries in its contract one line per service:

    Service check: upwork — `uv run python scripts/check_upwork.py` — read-only
    (Ukrainian: «Перевірка сервісу: <сервіс> — `<команда>` — тестовий акаунт | лише читання»)

`contract` refuses a glue slice without it, a line without a command in backticks, and an account that is not
`test` or `read-only` — never the owner's own account for a write.

THE RUN (`run`). Runs every command of the contract's lines in the project's root, one at a time, and writes
`.engine/service-checks/<slug>/<time>-<rev7>.json`: the revision, each service's exit code and seconds, and
`in_session` — whether the run was inside a Claude Code session (product_eval.SESSION_MARKERS). The output itself
is printed, never written: a real answer can carry personal data, and the record goes into git. Exit 0 is the
service answering as the command expects. Only a run outside a session — the operator's, the runner's — counts:
`done_check.py record` reads the last such run of the revision as the third kind of external check, `service`.

THE FIRST SIGN-IN. An OAuth consent is a click of the owner (reason 1, only a person): one request with the exact
command; after it the token refresh and the reads are the operator's, without the owner.

Exit: 0 fine; 1 a finding or a FAIL; 2 usage; 4 nothing run yet. Standard library only.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import goals  # the project root
import product_eval  # load_env, in_session: one reading of each

JsonObj = dict[str, Any]

CONTRACTS_REL = ".engine/slices"
RUNS_REL = ".engine/service-checks"
EXIT_OK, EXIT_FOUND, EXIT_USAGE, EXIT_NONE = 0, 1, 2, 4
DEFAULT_SERVICE_PATHS = ("edges", "integrations", "clients", "adapters")
RUN_TIMEOUT_S = 600
LINE_RE = re.compile(r"^[ \t]*[-*]?[ \t]*(?:\*\*)?(?:Service check|Перевірка сервісу)(?:\*\*)?[ \t]*:[ \t]*(?:\*\*)?[ \t]*(.*)$",
                     re.MULTILINE | re.IGNORECASE)
COMMAND_RE = re.compile(r"`([^`]+)`")
ACCOUNTS = {"test": "test", "test account": "test", "тестовий": "test", "тестовий акаунт": "test",
            "read-only": "read-only", "readonly": "read-only", "read only": "read-only", "лише читання": "read-only",
            "тільки читання": "read-only"}
PATH_RE = re.compile(r"(?<![\w./-])((?:[\w.-]+/)+[\w.-]*)")
SECTION_RE = r"^#{{2,4}}\s*{title}\b[^\n]*\n(.*?)(?=^#{{1,4}}\s|\Z)"


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def section(text: str, title: str) -> str:
    match = re.search(SECTION_RE.format(title=re.escape(title)), text, re.MULTILINE | re.DOTALL)
    return match.group(1) if match else ""


def service_globs(env: dict[str, str]) -> list[str]:
    """SERVICE_PATHS as folder globs: `src/app/edges/` and `edges` both mean a folder named `edges`."""
    raw = [w.strip("'\"").strip("/") for w in env.get("SERVICE_PATHS", "").replace(",", " ").split()]
    own = [w.rsplit("/", 1)[-1] if "/" in w and not w.endswith("*") else w for w in raw if w]
    return [g.lower() for g in own] or list(DEFAULT_SERVICE_PATHS)


def is_glue(path: str, globs: list[str]) -> bool:
    """A path one of whose folders (not the file's own name) matches a service glob."""
    folders = [p for p in path.lower().replace("\\", "/").split("/")[:-1] if p]
    return any(fnmatch.fnmatch(f, g) for f in folders for g in globs)


def named_glue(text: str, globs: list[str]) -> list[str]:
    """The glue paths the contract's title, «Goal» and «Seam» name (what the slice does, not what it leaves out)."""
    title = text.splitlines()[0] if text else ""
    told = "\n".join((title, section(text, "Goal"), section(text, "Seam")))
    return sorted({p.rstrip(".,;:") for p in PATH_RE.findall(told) if is_glue(p.rstrip(".,;:"), globs)})


def checks_of(text: str) -> list[JsonObj]:
    """Every «Service check:» line: {service, command, account, line}; a part that is missing is None."""
    found = []
    for raw in LINE_RE.findall(text):
        line = raw.strip()
        if not line or line[0] in "<[" or line.lower().split()[0].strip(".—-") in ("none", "немає", "ні", "no"):
            continue   # the template's placeholder, or «none»: no real call named
        command = COMMAND_RE.search(line)
        rest = COMMAND_RE.sub(" ", line)
        parts = [p.strip(" .*") for p in re.split(r"[—–|]| - ", rest) if p.strip(" .*")]
        service = parts[0].split()[0] if parts else None
        account = next((ACCOUNTS[p.lower()] for p in parts[1:] if p.lower() in ACCOUNTS), None)
        found.append({"service": service, "command": command.group(1).strip() if command else None, "account": account, "line": line})
    return found


def contract_errors(root: Path, slug: str, text: str | None = None) -> list[str]:
    text = read(root / CONTRACTS_REL / f"{slug}.md") if text is None else text
    glue = named_glue(text, service_globs(product_eval.load_env(root)))
    checks = checks_of(text)
    errors = []
    if glue and not checks:
        errors.append(f"{slug}: the slice talks to a service ({', '.join(glue)}) and names no real call — «Service check: <service> — "
                      "`<command>` — test | read-only»; a test against an invented service is no proof (board 331)")
    for c in checks:
        if not c["command"]:
            errors.append(f"{slug}: «Service check: {c['line']}» — no command in backticks: the operator runs exactly it")
        if not c["account"]:
            errors.append(f"{slug}: «Service check: {c['line']}» — the account is `test` or `read-only`: never a write into the owner's account")
    return errors


def glue_only(root: Path, text: str) -> tuple[list[str], bool]:
    """(the glue paths the contract names, whether every code path it names is glue and a real call is named)."""
    globs = service_globs(product_eval.load_env(root))
    title = text.splitlines()[0] if text else ""
    told = "\n".join((title, section(text, "Goal"), section(text, "Seam")))
    files = [p.rstrip(".,;:") for p in PATH_RE.findall(told) if re.search(r"\.\w{1,5}$", p.rstrip(".,;:"))]
    glue = [f for f in files if is_glue(f, globs)]
    return glue, bool(glue) and len(glue) == len(files) and bool(checks_of(text)) and not contract_errors(root, "x", text)


# ------------------------------------------------------------------ the run


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False).stdout.strip()


def same_revision(a: str, b: str) -> bool:
    return bool(a and b) and (a.startswith(b) or b.startswith(a))


def run(root: Path, slug: str, revision: str) -> tuple[int, str]:
    text = read(root / CONTRACTS_REL / f"{slug}.md")
    if not text:
        return EXIT_USAGE, f"no contract {CONTRACTS_REL}/{slug}.md"
    errors = contract_errors(root, slug, text)
    checks = checks_of(text)
    if errors or not checks:
        return EXIT_USAGE, "\n".join(errors) or f"{slug}: the contract names no «Service check:» — nothing to run"
    results = []
    for c in checks:
        started = time.monotonic()
        try:
            done = subprocess.run(c["command"], shell=True, cwd=root, text=True, capture_output=True, timeout=RUN_TIMEOUT_S, check=False)
            code, out = done.returncode, (done.stdout + done.stderr)
        except subprocess.TimeoutExpired:
            code, out = 124, f"timed out after {RUN_TIMEOUT_S} s"
        print(f"--- {c['service']} ({c['account']}): `{c['command']}` → exit {code}\n{out.rstrip()}")
        results.append({"service": c["service"], "account": c["account"], "command": c["command"], "exit": code,
                        "seconds": round(time.monotonic() - started, 1)})
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    record = {"slug": slug, "revision": revision, "time": now, "in_session": product_eval.in_session(), "services": results,
              "verdict": "PASS" if all(r["exit"] == 0 for r in results) else "FAIL"}
    out_path = root / RUNS_REL / slug / f"{now.replace(':', '').replace('.', '')}-{revision[:7]}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    where = out_path.relative_to(root).as_posix()
    note = " — inside a Claude Code session: recorded, but not an external check" if record["in_session"] else ""
    return (EXIT_OK if record["verdict"] == "PASS" else EXIT_FOUND), f"{record['verdict']} {slug} rev {revision[:12]} → {where}{note}"


def run_records(root: Path, slug: str | None = None) -> list[JsonObj]:
    out = []
    for path in sorted((root / RUNS_REL).glob(f"{slug or '*'}/*.json")):
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(entry, dict) and entry.get("slug") and entry.get("revision"):
            out.append(entry | {"file": path.relative_to(root).as_posix()})
    return sorted(out, key=lambda e: str(e.get("time")))


def check(root: Path, slug: str, revision: str) -> tuple[str | None, JsonObj]:
    """For done_check.py record: (None when no external run of the revision, else 'PASS' | 'FAIL'), what was seen."""
    runs = [r for r in run_records(root, slug) if same_revision(revision, str(r.get("revision") or ""))]
    outside = [r for r in runs if r.get("in_session") is False]
    if not outside:
        why = (f"{len(runs)} real call(s) of rev {revision[:12]} were made inside a Claude Code session — not an external check"
               if runs else f"no real call of rev {revision[:12]}")
        return None, {"missing": [why + f" — the operator or the runner: `python3 .claude/hooks/service_check.py run {slug} --revision {revision[:12]}`"]}
    last = outside[-1]
    broken = [f"{s.get('service')} answered exit {s.get('exit')}" for s in last.get("services") or [] if s.get("exit") != 0]
    seen = {"run": last.get("file"), "services": ", ".join(f"{s.get('service')} ({s.get('account')})" for s in last.get("services") or [])}
    return ("FAIL" if broken else "PASS"), seen | ({"broken": broken} if broken else {})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("contract").add_argument("slug")
    r = sub.add_parser("run")
    r.add_argument("slug")
    r.add_argument("--revision", default=None)
    sub.add_parser("glue").add_argument("paths", nargs="+")
    args = parser.parse_args(argv)
    root = goals.project_root()
    if args.command == "glue":
        globs = service_globs(product_eval.load_env(root))
        for p in args.paths:
            print(f"{'glue' if is_glue(p, globs) else 'own '} {p}")
        return EXIT_OK
    if args.command == "contract":
        if not (root / CONTRACTS_REL / f"{args.slug}.md").is_file():
            print(f"no contract {CONTRACTS_REL}/{args.slug}.md")
            return EXIT_USAGE
        errors = contract_errors(root, args.slug)
        for e in errors:
            print(f"FINDING {e}")
        if not errors:
            print(f"{args.slug}: " + ("names its real call" if checks_of(read(root / CONTRACTS_REL / f'{args.slug}.md')) else "talks to no service"))
        return EXIT_FOUND if errors else EXIT_OK
    revision = args.revision or git(root, "rev-parse", "HEAD")
    full = git(root, "rev-parse", "--verify", "--quiet", f"{revision}^{{commit}}") or revision
    if not full:
        print("no revision: pass --revision")
        return EXIT_USAGE
    code, text = run(root, args.slug, full)
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
