#!/usr/bin/env python3
"""A fake of a service is a recording of its real answer, with its date and source — or an invented failure, named so.

    python3 .claude/hooks/recordings.py check [FILE…]       # the recordings and the test files given (none: all): 0 / 1 findings
    python3 .claude/hooks/recordings.py list [--json]       # every recording, and every test file that fakes a service with none

WHY (board 331; docs/tasks/331-real-service-first.md, change (б)). upwork-sales-engine had 13 files `tests/*_fakes.py`
(4 883 lines) and mamamemory 18 test files faking Google, the model or the storage (5 508 lines); not one answer in
them came from a real call. Where our own logic over a service's answer is genuinely complex (parsing, retries,
failures) and a real call on every run is impossible (limits, money, the risk of a ban), the test reads a recording.

A RECORDING — `tests/recordings/<service>/<case>.json`, a JSON object:
    {"source": "<the command or request that produced it>", "recorded": "YYYY-MM-DD", "account": "test" | "read-only",
     "revision": "<sha>", "response": …}
An answer that carries personal data lives outside git (`.engine/recordings-local/`, a `.gitignore` line); in git
only its anonymised copy. An INVENTED answer is allowed only for a failure that cannot be caused (a 5xx of the
service, a broken network): {"kind": "invented", "why-not-real": "<why it cannot be caused>", "response": …}.

THE CHECK. Refused: a recording without `source`, without a `recorded` date, with an account that is not `test` or
`read-only`; an invented one without `why-not-real`; a test file that fakes a service glue module (SERVICE_PATHS,
service_check.py) — a `class Fake…`, a local HTTP server, a mocking library of HTTP — and reads no recording
(`recordings/` nowhere in it); a file named `*_fakes.*` that reads no recording is one by its name. The Stop gate (gate.py) runs it over the files the turn changed: a new file whole, an old
one only when a line the turn added builds a fake. An old fake in an existing project is listed (`list`, the proposal of change (ґ)), not blocked.
The limit (docs/engine-limits.md, «The risk line»): the script looks at names and shapes; a fake disguised on
purpose it does not see.

Exit: 0 fine; 1 findings; 2 usage. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import goals  # the project root
import product_eval  # load_env
import service_check  # the service glue

JsonObj = dict[str, Any]

RECORDINGS_DIR = "recordings"
EXIT_OK, EXIT_FOUND, EXIT_USAGE = 0, 1, 2
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}")
FAKE_RE = re.compile(r"^\s*class\s+(?:Fake|Stub|Mock)\w*|\b(?:HTTPServer|ThreadingHTTPServer|BaseHTTPRequestHandler)\b|"
                     r"\b(?:respx|httpretty|responses\.(?:add|activate)|aioresponses|requests_mock|pytest_httpserver|"
                     r"nock\(|msw|setupServer)\b", re.MULTILINE)
IMPORT_RE = re.compile(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))|(?:require\(|from\s+)['\"]([^'\"]+)['\"]", re.MULTILINE)
TEST_FILE_RE = re.compile(r"(?:^|/)(?:tests?|__tests__|e2e)/|(?:^|/)test_[^/]+$|_test\.\w+$|\.(?:test|spec)\.\w+$|_fakes?\.\w+$")


def is_test(rel: str) -> bool:
    return bool(TEST_FILE_RE.search(rel))


def is_recording(rel: str) -> bool:
    return f"/{RECORDINGS_DIR}/" in f"/{rel}" and rel.endswith(".json")


def recording_errors(rel: str, text: str) -> list[str]:
    try:
        data = json.loads(text)
    except ValueError as exc:
        return [f"{rel}: not JSON ({exc})"]
    if not isinstance(data, dict):
        return [f"{rel}: a recording is a JSON object with its source and date"]
    if data.get("kind") == "invented":
        return [] if str(data.get("why-not-real") or "").strip() else [
            f"{rel}: an invented answer without `why-not-real` — invented is allowed only for a failure that cannot be caused, and says why"]
    errors = []
    if not str(data.get("source") or "").strip():
        errors.append(f"{rel}: no `source` — the command or request that produced this answer (an answer nobody recorded is invented)")
    if not DATE_RE.match(str(data.get("recorded") or "")):
        errors.append(f"{rel}: no `recorded` date (YYYY-MM-DD)")
    if data.get("account") not in ("test", "read-only"):
        errors.append(f"{rel}: `account` is `test` or `read-only` — never a write into the owner's own account")
    return errors


def glue_modules(globs: list[str]) -> re.Pattern[str]:
    """An import of a module one of whose parts is a service folder: `app.edges.upwork`, `../integrations/google`."""
    names = "|".join(re.escape(g).replace(r"\*", r"[\w-]*") for g in globs)
    return re.compile(rf"(?:^|[./])(?:{names})(?:[./]|$)")


def fakes_service(text: str, globs: list[str], rel: str = "", local: frozenset[str] | set[str] = frozenset()) -> list[str]:
    """The service modules a test file fakes without a recording: [] when it reads one, fakes nothing or imports no glue.
    A file named `*_fakes.*` is one by its name, whatever it imports or builds."""
    if f"{RECORDINGS_DIR}/" in text:
        return []
    if re.search(r"_fakes?\.\w+$", rel):
        return ["a fakes file"]
    if not FAKE_RE.search(text):
        return []
    pattern = glue_modules(globs)
    found = []
    for groups in IMPORT_RE.findall(text):
        module = next((g for g in groups if g), "")
        if pattern.search(module) and (module.startswith(".") or module.split(".")[0].split("/")[0] in local):
            found.append(module)
    return sorted(set(found))


def local_packages(root: Path) -> set[str]:
    """The project's own top-level packages (folders at the root or under src/): `requests.adapters` is not ours."""
    return {p.name for base in (root, root / "src") if base.is_dir() for p in base.iterdir() if p.is_dir() and not p.name.startswith(".")}


def test_errors(rel: str, text: str, globs: list[str], added: set[int] | None = None, local: set[str] | None = None) -> list[str]:
    """A test file that fakes a service and reads no recording. With `added`, only when the turn added the fake."""
    modules = fakes_service(text, globs, rel, local or set())
    if not modules:
        return []
    if added is not None:
        lines = text.splitlines()
        if not any(FAKE_RE.search(lines[n - 1]) for n in added if 0 < n <= len(lines)):
            return []
    return [(f"{rel}: fakes the service ({', '.join(modules)}) and reads no recording — the glue is checked by a real call "
             "(service_check.py), and a fake for our own logic is a recording `tests/recordings/<service>/<case>.json` with "
             "its source and date (board 331)")]


def errors_of(root: Path, files: list[str], added: dict[str, set[int] | None] | None = None) -> list[str]:
    globs = service_check.service_globs(product_eval.load_env(root))
    local = local_packages(root)
    errors: list[str] = []
    for rel in files:
        path = root / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if is_recording(rel):
            errors += recording_errors(rel, text)
        elif is_test(rel):
            errors += test_errors(rel, text, globs, (added or {}).get(rel), local)
    return errors


def tracked(root: Path) -> list[str]:
    """The project's files git knows or would add; the folders whose name starts with a dot are not the project's code."""
    out = subprocess.run(["git", "-C", str(root), "ls-files", "--cached", "--others", "--exclude-standard"],
                         capture_output=True, text=True, check=False).stdout
    return [line for line in out.splitlines() if line and not line.startswith(".")]   # not .claude/ (the engine's own hooks), .engine/


def inventory(root: Path) -> JsonObj:
    """For the number (test_ratio.py) and the per-project list of change (ґ)."""
    globs = service_check.service_globs(product_eval.load_env(root))
    local = local_packages(root)
    recorded: list[str] = []
    invented: list[str] = []
    broken: list[str] = []
    fakes: list[JsonObj] = []
    for rel in tracked(root):
        path = root / rel
        if not path.is_file():
            continue
        if is_recording(rel):
            text = path.read_text(encoding="utf-8", errors="replace")
            (broken if recording_errors(rel, text) else invented if '"invented"' in text else recorded).append(rel)
        elif is_test(rel) and path.suffix in (".py", ".ts", ".js", ".tsx", ".jsx", ".mjs"):
            text = path.read_text(encoding="utf-8", errors="replace")
            modules = fakes_service(text, globs, rel, local)
            if modules:
                fakes.append({"file": rel, "lines": text.count("\n"), "fakes": modules})
    return {"recorded": recorded, "invented": invented, "broken": broken, "fakes_without_source": fakes}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check").add_argument("files", nargs="*")
    sub.add_parser("list").add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    root = goals.project_root()
    if args.command == "list":
        found = inventory(root)
        if args.json:
            print(json.dumps(found, indent=1, ensure_ascii=False))
            return EXIT_OK
        print(f"recordings: {len(found['recorded'])}; invented failures: {len(found['invented'])}; broken: {len(found['broken'])}")
        fakes = found["fakes_without_source"]
        print(f"test files faking a service with no recording: {len(fakes)}, {sum(f['lines'] for f in fakes)} lines")
        for f in fakes:
            print(f"  {f['file']} ({f['lines']} lines) — {', '.join(f['fakes'])}")
        return EXIT_OK
    errors = errors_of(root, args.files or tracked(root))
    for e in errors:
        print(f"FINDING {e}")
    if not errors:
        print("every fake of a service is a recording with its source, or an invented failure named so")
    return EXIT_FOUND if errors else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
