#!/usr/bin/env python3
"""Board 322: a record «come back at a time» — the one way a session says it returns to work by itself.

thinkhow, 2026-11-27 22:43 UTC: «Вранці о 8:00 перевірю все як слід…» — and nobody came back at 8:00: the promise lived
in a reply only. upwork-sales-engine, 2026-11-27 22:49: «Подивлюсь… після 22:40 UTC 28 листопада» — the same. A promise
of work at a time is kept only when something delivers it; this script writes what is to be delivered, the watchdog
(board 427) delivers it, and the Stop hook lets a turn that promises work at a time end only when such a record is open
(overseer_stop.py, board 322).

    python3 .claude/unattended/wake_at.py add <time ISO, UTC> <text…>   → prints the record's id
    python3 .claude/unattended/wake_at.py list [--all]                   → open records (with --all, delivered too)
    python3 .claude/unattended/wake_at.py done <id>                      → marks the record delivered

The time is ISO 8601 (`2026-12-03T08:00Z`, `2026-12-03T08:00:00+00:00`; no zone = UTC) and not in the past. The
records live in `.claude/state/wake/records.json`, written by this script only (engine-rules: «never write
.claude/state/ with your own tools»). Exit 0 on success, 1 on an unknown id, 2 on a usage error.
"""

from __future__ import annotations

import json
import os
import secrets
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

RECORDS_REL = Path(".claude/state/wake/records.json")
PAST_GRACE = timedelta(minutes=1)
# A record past its time and not delivered still covers the promise this long: the watchdog delivers it, the Stop
# hook does not refuse the turn that made it; an older one has failed and the promise needs a new record.
OPEN_AFTER_DUE = timedelta(hours=1)
Record = dict[str, Any]


def project_dir() -> Path:
    env = os.environ.get("CLAUDE_PROJECT_DIR", "")
    return Path(env) if env else Path(__file__).resolve().parent.parent.parent


def parse_when(text: str) -> datetime | None:
    try:
        when = datetime.fromisoformat(text.strip().replace("Z", "+00:00").replace("z", "+00:00"))
    except ValueError:
        return None
    return when.replace(tzinfo=UTC) if when.tzinfo is None else when.astimezone(UTC)


def stamp(when: datetime) -> str:
    return when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def load(root: Path) -> list[Record]:
    try:
        data = json.loads((root / RECORDS_REL).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [r for r in data if isinstance(r, dict) and isinstance(r.get("id"), str)] if isinstance(data, list) else []


def save(root: Path, records: list[Record]) -> None:
    path = root / RECORDS_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(records, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


def open_records(root: Path, now: datetime | None = None) -> list[Record]:
    """Records not delivered whose time is ahead, or passed less than OPEN_AFTER_DUE ago — what still covers a promise."""
    now = now or datetime.now(UTC)
    found = []
    for record in load(root):
        when = parse_when(str(record.get("at", "")))
        if not record.get("done") and when is not None and when + OPEN_AFTER_DUE >= now:
            found.append(record)
    return found


def add(root: Path, when_text: str, text: str, now: datetime | None = None) -> Record:
    now = now or datetime.now(UTC)
    when = parse_when(when_text)
    if when is None:
        raise ValueError(f"not an ISO time: {when_text!r} (e.g. 2026-12-03T08:00Z)")
    if when < now - PAST_GRACE:
        raise ValueError(f"the time {stamp(when)} is in the past (now {stamp(now)})")
    if not text.strip():
        raise ValueError("the text is empty: say what to come back to")
    records = load(root)
    record = {"id": secrets.token_hex(4), "at": stamp(when), "text": " ".join(text.split()), "created": stamp(now), "done": None}
    save(root, records + [record])
    return record


def done(root: Path, ident: str, now: datetime | None = None, via: str | None = None) -> bool:
    """Mark the record delivered; `via` — how the watchdog delivered it (board 427: `typed <tmux>`, `operator`)."""
    records = load(root)
    for record in records:
        if record["id"] == ident and not record.get("done"):
            record["done"] = stamp(now or datetime.now(UTC))
            if via:
                record["via"] = via
            save(root, records)
            return True
    return False


def mark(root: Path, ident: str, via: str) -> bool:
    """Replace how a delivered record was delivered (board 427: typed, not answered, then the operator)."""
    records = load(root)
    for record in records:
        if record["id"] == ident:
            record["via"] = via
            save(root, records)
            return True
    return False


def line(record: Record) -> str:
    return f"{record['id']}  {record.get('at')}  {'done ' + str(record['done']) if record.get('done') else 'open'}  {record.get('text', '')}"


def main(argv: list[str]) -> int:
    root = project_dir()
    if len(argv) >= 3 and argv[0] == "add":
        try:
            record = add(root, argv[1], " ".join(argv[2:]))
        except ValueError as error:
            print(f"wake_at.py: {error}", file=sys.stderr)
            return 2
        print(record["id"])
        return 0
    if argv[:1] == ["list"] and argv[1:] in ([], ["--all"]):
        for record in load(root) if argv[1:] else open_records(root):
            print(line(record))
        return 0
    if len(argv) == 2 and argv[0] == "done":
        if done(root, argv[1]):
            return 0
        print(f"wake_at.py: no open record {argv[1]}", file=sys.stderr)
        return 1
    print(__doc__.split("\n\n")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
