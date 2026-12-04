#!/usr/bin/env python3
"""tmp_runs.py — one temporary directory per run of checks, and the sweeper of what a killed run left (board 329).

    python3 .claude/hooks/tmp_runs.py sweep [--older-than-hours 24] [--tmp DIR] [--stamp FILE --every-hours 24]

WHY. The engine's suites ran with the shared temporary directory and left their directories there: 379 entries
for one `run_all.sh --fast`, and the Stop gate runs it at the end of every turn that changed code. On 2026-12-03
/tmp grew by 32 121 entries, 3.5 million files of the disk's 4.88 million, and the server ran out of inodes. The
owner, 2026-12-04: «сервак забивається файлами в ноль, причому темпами».

ONE RUN, ONE DIRECTORY. `tests/run_all.sh` and every command `gate.py` runs get a directory of their own
(`engine-run-<what>-…`), carrying the mark file `.engine-tmp-run` (`{"pid": …, "what": …}`), with TMPDIR set to
it for everything they start; it is removed when the run ends — success, failure or signal.

THE SWEEPER. A run killed with SIGKILL removes nothing. `sweep` removes, in the top level of the temporary
directory, a directory only when ALL of these hold: it is a real directory (not a link) owned by this user; it
holds the mark as a regular file — the engine's own mark, never a name: nothing the engine did not make is
touched; the mark is older than `--older-than-hours`; and the process the mark names is not alive. The board
runner calls it when it starts and then once a day (`--stamp`).

Standard library only; Python 3.11+. Exit 0 always for `sweep` (a sweep never stops the runner); 2 on usage.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

MARK = ".engine-tmp-run"
PREFIX = "engine-run-"
DAY_S = 86400


def make(what: str, pid: int | None = None, base: str | None = None) -> Path:
    """A new marked directory under `base` (default: the temporary directory) for one run of `what`."""
    where = Path(tempfile.mkdtemp(prefix=f"{PREFIX}{what}-", dir=base))
    (where / MARK).write_text(json.dumps({"pid": pid or os.getpid(), "what": what}) + "\n", encoding="utf-8")
    return where


def _writable(func: Any, path: str, _exc: object) -> None:
    """rmtree's error handler: a test may leave a directory without write or search permission."""
    try:
        os.chmod(os.path.dirname(path) or ".", stat.S_IRWXU)
        if os.path.isdir(path) and not os.path.islink(path):
            os.chmod(path, stat.S_IRWXU)
        func(path)
    except OSError:
        pass


def remove(where: Path | str) -> None:
    """Remove a run directory whatever permissions a test left inside it; never raises."""
    if sys.version_info >= (3, 12):
        shutil.rmtree(where, onexc=_writable)
    else:   # Python 3.11 has only onerror, whose third argument is an exc_info tuple
        shutil.rmtree(where, onerror=_writable)  # pylint: disable=deprecated-argument
    if os.path.lexists(where):
        shutil.rmtree(where, ignore_errors=True)


def alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def mark_of(entry: Path) -> dict[str, Any] | None:
    """The mark of a run directory the engine made, or None — for anything else, whatever its name."""
    try:
        st = entry.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
            return None
        mark = entry / MARK
        mst = mark.lstat()
        if not stat.S_ISREG(mst.st_mode):
            return None
        data = json.loads(mark.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("pid"), int):
            return None
        data["_mtime"] = mst.st_mtime
        return data
    except (OSError, ValueError):
        return None


def sweep(base: Path | None = None, older_than_s: float = DAY_S, now: float | None = None) -> list[Path]:
    """Remove the engine's run directories in `base` older than `older_than_s` whose process is gone."""
    base = base or Path(tempfile.gettempdir())
    now = time.time() if now is None else now
    removed: list[Path] = []
    try:
        entries = list(os.scandir(base))
    except OSError:
        return removed
    for item in entries:
        entry = Path(item.path)
        mark = mark_of(entry)
        if mark is None or now - mark["_mtime"] < older_than_s or alive(mark["pid"]):
            continue
        remove(entry)
        if not os.path.lexists(entry):
            removed.append(entry)
    return removed


def due(stamp: Path, every_s: float, now: float) -> bool:
    try:
        return now - stamp.stat().st_mtime >= every_s
    except OSError:
        return True


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sw = sub.add_parser("sweep", help="remove the run directories a killed run left")
    sw.add_argument("--tmp", type=Path, help="the temporary directory to look in (default: TMPDIR, else /tmp)")
    sw.add_argument("--older-than-hours", type=float, default=24.0)
    sw.add_argument("--stamp", type=Path, help="sweep only when this file is older than --every-hours; touch it after")
    sw.add_argument("--every-hours", type=float, default=24.0)
    args = parser.parse_args(argv)
    now = time.time()
    if args.stamp and not due(args.stamp, args.every_hours * 3600, now):
        return 0
    removed = sweep(args.tmp, args.older_than_hours * 3600, now)
    print(f"tmp_runs: removed {len(removed)} run director{'y' if len(removed) == 1 else 'ies'} a killed run left"
          + "".join(f"\n  {p}" for p in removed))
    if args.stamp:
        try:
            args.stamp.parent.mkdir(parents=True, exist_ok=True)
            args.stamp.touch()
        except OSError as error:
            print(f"tmp_runs: the stamp {args.stamp} was not written: {error}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
