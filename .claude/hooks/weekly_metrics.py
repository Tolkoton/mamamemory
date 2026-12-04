#!/usr/bin/env python3
"""weekly_metrics.py — the week's numbers of development and the cost of every session, no model (board 506).

    python3 .claude/hooks/weekly_metrics.py week [--project DIR] [--date YYYY-MM-DD] [--days 7]
    python3 .claude/hooks/weekly_metrics.py costs [--project DIR] (--date YYYY-MM-DD | --from DATE --to DATE)
    python3 .claude/hooks/weekly_metrics.py table --from DATE --to DATE --project DIR [--project DIR ...]

WHY. The owner, 2026-11-29, engine session engine-27, took the research's advice into the board: every run leaves a
line with its cost and outcome, and every week five numbers are counted — the share of changes accepted without
rework, the price of an accepted change (dollars and the owner's minutes), the time to close, reverts within 14
days, the owner's interventions. The share of green runs is a trap (it rises while quality falls) and is not shown.
Before this only the board runner wrote a cost (`costs.json`); a TUI session wrote nothing.

THE COST OF A SESSION is counted from its transcripts — the session's own file and its subagents'
(`<session>/subagents/*.jsonl`): every assistant message's `usage`, once per (message id, request id) — the CLI
writes one record per content block, all with the same usage — times the price of its model from `prices.json`
(one file with its date; every sum says «оцінка за цінами від <date>»). Cache writes are priced by their TTL
(5 minutes ×1.25 the input price, 1 hour ×2), `speed: fast` ×2. A session without a single usage record is
«невідомо», never 0; a model without a price leaves the session's sum «щонайменше» and names the model. A runner
session (its id in `costs.json`) is checked against the runner's own figure: off by more than 10 % — a line.

THE FIVE NUMBERS, for a window (`week`: the seven days that end with --date; `table`: --from → --to), from the
task board's history in git, the overseer's verdicts, the engine records and the transcripts:
  1. closed — tasks that arrived in `done/` in the window (the engine's own cards — `gate-escalation`,
     `rule-proposal` — are not work and are left out). Closed without rework: it never left `done/` again, the
     overseer never answered BLOCK on it (its name in the verdict's unit, or the verdict fell between its `doing/`
     and its `done/` when the unit names no task), and no `/bugfix`, `/hotfix` or `/owner-feedback` record named it
     within 14 days after it closed.
  2. the price of a closed task — every session's cost in the window divided by the tasks closed; and the owner's
     minutes: each of the owner's messages in a session (a user record whose origin is `human`) counts the time
     since the record before it, at most 5 minutes; answers through the inbox are counted, not timed.
  3. the time from `todo/` to `done/` (the median), and how much of it the task stood in `blocked/` (waiting for the
     owner).
  4. reverts (`Revert` commits) and urgent fixes (`.engine/debt.md` records) in the window.
  5. the owner's interventions — messages in sessions plus answers and new tasks through the inbox (`events.log`).
A window with no closed task divides nothing: its per-task numbers are «—».

THE DEBT TREND: lines of code (SOURCE_DIRS, CODE_EXTENSIONS, tests excluded), lines of tests, lines of `.engine/`
records — in git at the window's end against its start — and the full test suite's time (the last
`.claude/state/health/tests-full.json`; none — «невідомо»).

Where it is read: the section «Цифри тижня» of `/maintain`'s report (`maintain.py report` calls `section`) and one
line of the morning idle report (`idle_report.py` calls `morning_line`). Read-only; standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import complexity_budget as budget
import hotfix

PRICES = HERE / "prices.json"
STATES = ("todo", "doing", "done", "blocked", "proposed")
TASK_PATH = re.compile(r"^tasks/(todo|doing|done|blocked|proposed)/(\d+-[^/]+?)(?:\.md)?(?:/.*)?$")
MACHINE_CARD = re.compile(r"gate-escalation|rule-proposal")
OWNER_GAP_CAP_S = 300
REWORK_DAYS = 14
DRIFT = 0.10
MANUAL = "python3 .claude/hooks/weekly_metrics.py"
TIMESTAMP = re.compile(rb'"timestamp":\s*"([^"]+)"')
Usage = dict[str, Any]


# ------------------------------------------------------------------ prices and one message's cost


def load_prices(path: Path = PRICES) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"as_of": "?", "models": {}}
    return data if isinstance(data, dict) else {"as_of": "?", "models": {}}


def message_cost(model: str, usage: Usage, prices: dict[str, Any]) -> float | None:
    """Dollars for one message's usage; None when the model has no price."""
    price = prices.get("models", {}).get(model)
    if not isinstance(price, dict):
        return None
    write = usage.get("cache_creation") if isinstance(usage.get("cache_creation"), dict) else None
    w5 = int(write.get("ephemeral_5m_input_tokens") or 0) if write else int(usage.get("cache_creation_input_tokens") or 0)
    w1 = int(write.get("ephemeral_1h_input_tokens") or 0) if write else 0
    base = price["input"]
    total = (int(usage.get("input_tokens") or 0) * base + int(usage.get("output_tokens") or 0) * price["output"]
             + int(usage.get("cache_read_input_tokens") or 0) * price["cache_read"]
             + w5 * base * float(prices.get("cache_write_5m", 1.25)) + w1 * base * float(prices.get("cache_write_1h", 2.0)))
    if usage.get("speed") == "fast":
        total *= float(prices.get("fast_multiplier", 2.0))
    return float(total) / 1e6


# ------------------------------------------------------------------ transcripts


def transcripts_dir(project: Path) -> Path:
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    return base / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(project.resolve()))


def epoch(stamp: object) -> float | None:
    try:
        return _utc(datetime.fromisoformat(str(stamp))).timestamp()
    except ValueError:
        return None


def is_owner_message(record: dict[str, Any]) -> bool:
    """A message the owner typed: a user record with string content whose origin is `human`. A runner's prompt
    (origin absent, prompt source `sdk`), a hook's feedback and a subagent's hand-back (`isMeta`), a background
    task's notification and a compaction summary are not."""
    message = record.get("message")
    if record.get("type") != "user" or not isinstance(message, dict) or not isinstance(message.get("content"), str):
        return False
    if record.get("isMeta") or record.get("isCompactSummary"):
        return False
    origin = record.get("origin")
    return isinstance(origin, dict) and origin.get("kind") == "human"


@dataclass
class Session:
    sid: str
    kind: str = "other"                  # runner | tui | other
    usd: float = 0.0
    priced: int = 0                      # messages with usage and a price
    unpriced: set[str] = field(default_factory=set)
    first: float | None = None
    last: float | None = None
    days: dict[str, float] = field(default_factory=dict)
    owner_messages: int = 0
    owner_seconds: float = 0.0
    reported: float | None = None        # the runner's own figure (costs.json)
    whole: float = 0.0                   # the whole session, the window aside: what the runner's figure covers
    stamps: list[tuple[float, float]] = field(default_factory=list)  # (time, dollars) of each priced message in the window

    @property
    def known(self) -> bool:
        return self.priced > 0

    def money(self, as_of: str) -> str:
        if not self.known:
            return "невідомо (немає записів про токени)"
        floor = f" щонайменше, без цін для {', '.join(sorted(self.unpriced))}" if self.unpriced else ""
        return f"${self.usd:,.2f}{floor} (оцінка за цінами від {as_of})"


def read_session(main: Path, since: float | None, until: float | None, prices: dict[str, Any]) -> Session:
    """One session: its file and its subagents'. The CLI writes one record per content block of a message and the
    early ones carry a partial output count, so each (message id, request id) is counted once, by its record with the
    most output tokens (the first record alone undercounts a session by 10-20 %)."""
    session = Session(main.stem)
    messages: dict[tuple[str, str], tuple[float, str, Usage]] = {}
    for path in [main, *sorted((main.parent / main.stem / "subagents").glob("*.jsonl"))]:
        try:
            _read_file(path, path is main, session, messages, since, until)
        except OSError:
            continue
    for when, model, usage in messages.values():
        _count(session, when, model, usage, since, until, prices)
    return session


def _read_file(path: Path, main: bool, session: Session, messages: dict[tuple[str, str], tuple[float, str, Usage]],
               since: float | None, until: float | None) -> None:
    """One transcript file: its usage into `messages`; in the session's own file, the owner's messages too."""
    previous_t: float | None = None
    with path.open("rb") as handle:
        for line in handle:
            if main and b'"origin"' in line and b'"human"' in line:
                _owner(session, line, previous_t, since, until)
            elif b'"usage"' in line:
                when = _keep_usage(line, messages)
                previous_t = when if main and when is not None else previous_t


def _owner(session: Session, line: bytes, previous_t: float | None, since: float | None, until: float | None) -> None:
    """The owner's message: counted, with the time since the assistant's last message (at most 5 minutes)."""
    try:
        record = json.loads(line)
    except ValueError:
        return
    when = epoch(record.get("timestamp"))
    if when is None or not is_owner_message(record):
        return
    if (since is None or when >= since) and (until is None or when < until):
        session.owner_messages += 1
        session.owner_seconds += min(OWNER_GAP_CAP_S, max(0.0, when - previous_t)) if previous_t else OWNER_GAP_CAP_S


def _keep_usage(line: bytes, messages: dict[tuple[str, str], tuple[float, str, Usage]]) -> float | None:
    """Keeps the record of a message with the most output tokens; returns the record's time (None: not a message)."""
    try:
        record = json.loads(line)
    except ValueError:
        return None
    message = record.get("message")
    if record.get("type") != "assistant" or not isinstance(message, dict) or not isinstance(message.get("usage"), dict):
        return None
    when = epoch(record.get("timestamp"))
    if when is None:
        return None
    key = (str(message.get("id") or record.get("uuid")), str(record.get("requestId")))
    usage = message["usage"]
    kept = messages.get(key)
    if kept is None or int(usage.get("output_tokens") or 0) > int(kept[2].get("output_tokens") or 0):
        messages[key] = (kept[0] if kept else when, str(message.get("model") or ""), usage)
    return when


def _count(session: Session, when: float, model: str, usage: Usage, since: float | None, until: float | None,
           prices: dict[str, Any]) -> None:
    if model.startswith("<"):          # `<synthetic>`: the CLI's own notice, no tokens
        return
    cost = message_cost(model, usage, prices)
    session.whole += cost or 0.0
    if (since is not None and when < since) or (until is not None and when >= until):
        return
    if cost is None:
        session.unpriced.add(model)
        return
    session.usd += cost
    session.priced += 1
    day = datetime.fromtimestamp(when, UTC).strftime("%Y-%m-%d")
    session.days[day] = session.days.get(day, 0.0) + cost
    session.stamps.append((when, cost))     # board 509: the daily digest buckets one reading into its own days
    session.first = when if session.first is None else min(session.first, when)
    session.last = when if session.last is None else max(session.last, when)


def runner_figures(project: Path) -> dict[str, float]:
    """session id → the runner's own cost of it (the largest attempt figure: a resumed session reports its total)."""
    try:
        tasks = json.loads((project / ".claude/state/board/costs.json").read_text(encoding="utf-8")).get("tasks", {})
    except (OSError, ValueError, AttributeError):
        return {}
    found: dict[str, float] = {}
    for task in tasks.values() if isinstance(tasks, dict) else []:
        for attempt in task.get("attempts", []) if isinstance(task, dict) else []:
            sid, usd = attempt.get("session_id"), attempt.get("reported_usd")
            if sid and isinstance(usd, (int, float)):
                found[sid] = max(found.get(sid, 0.0), float(usd))
    return found


def sessions(project: Path, since: float | None, until: float | None, prices: dict[str, Any]) -> list[Session]:
    """Every session of the project with a record in the window (a file last written before it is skipped unread)."""
    folder, figures = transcripts_dir(project), runner_figures(project)
    found = []
    for main in sorted(folder.glob("*.jsonl")) if folder.is_dir() else []:
        newest = max([main.stat().st_mtime, *(p.stat().st_mtime for p in (folder / main.stem / "subagents").glob("*.jsonl"))])
        if since is not None and newest < since:
            continue
        session = read_session(main, since, until, prices)
        empty = not session.known and not session.unpriced and not session.owner_messages
        if empty and since is not None and not _has_record_in(main, since, until):
            continue                             # nothing of it in the window; with something but no usage: «невідомо»
        session.reported = figures.get(session.sid)
        session.kind = "runner" if session.sid in figures else ("tui" if _is_tui(main) else "other")
        found.append(session)
    return found


def _has_record_in(path: Path, since: float, until: float | None) -> bool:
    with path.open("rb") as handle:
        for line in handle:
            hit = TIMESTAMP.search(line)
            when = epoch(hit.group(1).decode()) if hit else None
            if when is not None and when >= since and (until is None or when < until):
                return True
    return False


def _is_tui(path: Path) -> bool:
    """A session the owner typed into: one record whose origin is `human`."""
    with path.open("rb") as handle:
        return any(_owner_line(line) for line in handle if b'"human"' in line and b'"origin"' in line)


def _owner_line(line: bytes) -> bool:
    try:
        return is_owner_message(json.loads(line))
    except ValueError:
        return False


def drift_lines(found: list[Session]) -> list[str]:
    """A runner session whose counted cost is off the runner's own figure by more than 10 %."""
    lines = []
    for s in found:
        if s.kind == "runner" and s.reported and s.known and abs(s.whole - s.reported) > DRIFT * s.reported:
            lines.append(f"- розбіжність із `costs.json`: сесія `{s.sid}` — пораховано ${s.whole:,.2f} за всю сесію, runner "
                         f"записав ${s.reported:,.2f} ({(s.whole - s.reported) / s.reported:+.0%})")
    return lines


# ------------------------------------------------------------------ the task board in git


def git(root: Path, *args: str) -> str:
    return budget.git(root, *args)


CARD_FILE = re.compile(r"^tasks/(todo|doing|blocked|proposed)/(\d+-[^/]+?)\.md$")
REMOVED = "removed"


def board_events(root: Path, removed: bool = False) -> dict[str, list[tuple[float, str]]]:
    """task → [(time, the state it arrived in)], oldest first, from every commit that added or moved its file.
    `removed` — a card file deleted (or renamed to another number) from the column it stood in, and not moved anywhere
    in the same commit, ends its
    trail with REMOVED (board 510: a card deleted from blocked/ 58 days before was still «waiting for the owner»)."""
    out = git(root, "log", "--reverse", "-M", "--format=%x01%ct", "--name-status", "--", "tasks/")
    events: dict[str, list[tuple[float, str]]] = {}
    when = 0.0
    gone: list[tuple[str, str]] = []
    moved: set[str] = set()

    def settle() -> None:
        for task, state in gone:
            trail = events.get(task)
            if task not in moved and trail and trail[-1][1] == state:
                trail.append((when, REMOVED))
        gone.clear()
        moved.clear()

    for line in out.splitlines():
        if line.startswith("\x01"):
            settle()
            when = float(line[1:])
            continue
        parts = line.split("\t")
        if removed and len(parts) == 2 and parts[0] == "D" and (card := CARD_FILE.match(parts[1])):
            gone.append((card.group(2), card.group(1)))
            continue
        if removed and len(parts) == 3 and parts[0][:1] == "R" and (card := CARD_FILE.match(parts[1])):
            gone.append((card.group(2), card.group(1)))   # renamed to another number: the old card is gone
        if len(parts) < 2 or parts[0][:1] not in "ARC":
            continue
        match = TASK_PATH.match(parts[-1])
        if not match:
            continue
        state, task = match.group(1), match.group(2)
        moved.add(task)
        trail = events.setdefault(task, [])
        if not trail or trail[-1][1] != state:
            trail.append((when, state))
    settle()
    return events


@dataclass
class Closed:
    task: str
    closed: float
    started: float
    blocked_s: float
    rework: list[str]

    @property
    def lead_s(self) -> float:
        return self.closed - self.started


def closed_in(events: dict[str, list[tuple[float, str]]], since: float, until: float) -> list[tuple[str, float]]:
    """(task, the time it last arrived in done/ within the window)."""
    found = []
    for task, trail in events.items():
        if MACHINE_CARD.search(task):
            continue
        hits = [t for t, state in trail if state == "done" and since <= t < until]
        if hits:
            found.append((task, hits[-1]))
    return found


def lifecycle(trail: list[tuple[float, str]], closed: float) -> tuple[float, float, bool]:
    """(the start — first arrival in todo/ or doing/, else the first event; seconds in blocked/ before closing;
    whether it ever left done/ again)."""
    work = [t for t, state in trail if state in ("todo", "doing") and t <= closed]
    started = work[0] if work else trail[0][0]
    blocked = 0.0
    for (t, state), (t_next, _next) in zip(trail, [*trail[1:], (closed, "")], strict=True):
        if state == "blocked" and started <= t < closed:
            blocked += min(t_next, closed) - t
    returned = any(state == "done" and later != "done" for (_t, state), (_t2, later) in pairwise(trail))
    return started, blocked, returned


def overseer_blocks(root: Path) -> list[tuple[float, str]]:
    """(time, the task its unit names — '' when none) of every BLOCK the overseer answered."""
    found = []
    try:
        text = (root / ".claude/state/overseer/verdicts.jsonl").read_text(encoding="utf-8")
    except OSError:
        return []
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not isinstance(row, dict) or row.get("verdict") != "BLOCK":
            continue
        when = epoch(row.get("utc"))
        parts = str(row.get("unit_key") or "").split("|")
        task = parts[1] if len(parts) > 2 and parts[1] not in ("", "-") else ""
        if when is not None:
            found.append((when, task))
    return found


def later_records(root: Path) -> list[tuple[float, str, str]]:
    """(time, kind, text) of every /bugfix, /owner-feedback and /hotfix record: a record file at its first commit, a
    debt line at its recorded date."""
    found = []
    out = git(root, "log", "--diff-filter=A", "--format=%x01%ct", "--name-only", "--", ".engine/bugs", ".engine/feedback")
    when = 0.0
    for line in out.splitlines():
        if line.startswith("\x01"):
            when = float(line[1:])
        elif line.strip() and (root / line).is_file():
            kind = "bugfix" if "/bugs/" in line else "owner-feedback"
            found.append((when, kind, hotfix.read(root / line)))
    for debt in hotfix.debts(hotfix.read(root / hotfix.DEBT_REL)):
        stamp = epoch(debt.recorded + "T00:00:00+00:00") if re.match(r"\d{4}-\d\d-\d\d$", debt.recorded) else None
        if stamp is not None:
            found.append((stamp, "hotfix", debt.line))
    return found


def names_task(text: str, task: str) -> bool:
    number = task.split("-", 1)[0]
    return task in text or bool(re.search(rf"(?i)(?:задач\w*|board|task|картк\w*)\s+{number}\b", text))


def closed_tasks(root: Path, since: float, until: float) -> list[Closed]:
    events, blocks, records = board_events(root), overseer_blocks(root), later_records(root)
    found = []
    for task, closed in closed_in(events, since, until):
        trail = events[task]
        started, blocked_s, returned = lifecycle(trail, closed)
        doing = [t for t, state in trail if state == "doing" and t <= closed]
        rework = ["повернулась із done/"] if returned else []
        if any(name == task or (not name and doing and doing[0] <= t <= closed) for t, name in blocks):
            rework.append("BLOCK overseer-а")
        rework += sorted({f"/{kind}" for t, kind, text in records if closed < t <= closed + REWORK_DAYS * 86400 and names_task(text, task)})
        found.append(Closed(task, closed, started, blocked_s, rework))
    return sorted(found, key=lambda c: c.closed)


def inbox_events(root: Path, since: float, until: float) -> int:
    """The owner's answers and new tasks the runner took from the inbox in the window."""
    try:
        text = (root / ".claude/state/board/events.log").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return 0
    seen = set()
    for line in text.splitlines():
        parts = line.split(" ", 3)
        if len(parts) < 4 or parts[1] != "inbox" or not re.search(r"\b(?:answered|imported):", parts[3]):
            continue
        when = epoch(parts[0])
        if when is not None and since <= when < until:
            seen.add((parts[2], parts[3].split(":", 1)[0]))
    return len(seen)


def reverts(root: Path, since: float, until: float) -> int:
    out = git(root, "log", f"--since=@{int(since)}", f"--until=@{int(until)}", "-i", "--grep=^Revert", "--format=%H")
    return len(out.split())


def urgent_fixes(root: Path, since: float, until: float) -> int:
    return sum(1 for when, kind, _ in later_records(root) if kind == "hotfix" and since <= when < until)


# ------------------------------------------------------------------ the debt trend


def line_counts(root: Path, rev: str, env: dict[str, str]) -> dict[str, int] | None:
    """Lines of code, of tests and of .engine/ records in git at `rev`; None when there is no such revision."""
    if not rev:
        return None
    out = git(root, "grep", "-I", "-c", "-e", "", rev, "--")
    if not out and not git(root, "rev-parse", "--verify", "--quiet", rev):
        return None
    sources = budget.source_dirs_of(env)
    extensions = tuple("." + e for e in (env.get("CODE_EXTENSIONS") or "py").split())
    totals = {"code": 0, "tests": 0, "records": 0}
    for line in out.splitlines():
        path, _, count = line[len(rev) + 1:].rpartition(":")
        if not count.isdigit():
            continue
        if path.startswith(".engine/"):
            totals["records"] += int(count)
        elif path.endswith(extensions) and budget.is_test(path):
            totals["tests"] += int(count)
        elif path.endswith(extensions) and budget.in_source(path, sources):
            totals["code"] += int(count)
    return totals


def rev_at(root: Path, when: float) -> str:
    return git(root, "rev-list", "-1", f"--before=@{int(when)}", "HEAD").strip()


def suite_seconds(root: Path) -> float | None:
    try:
        data = json.loads((root / ".claude/state/health/tests-full.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    value = data.get("seconds") if isinstance(data, dict) else None
    return float(value) if isinstance(value, (int, float)) else None


# ------------------------------------------------------------------ the numbers of one window


def measure(root: Path, since: float, until: float, prices: dict[str, Any] | None = None) -> dict[str, Any]:
    prices = prices or load_prices()
    env = budget.project_env(root)
    found = sessions(root, since, until, prices)
    closed = closed_tasks(root, since, until)
    clean = [c for c in closed if not c.rework]
    known = [s for s in found if s.known]
    usd = sum(s.usd for s in known)
    messages = sum(s.owner_messages for s in found)
    minutes = sum(s.owner_seconds for s in found) / 60
    inbox = inbox_events(root, since, until)
    now, before = line_counts(root, rev_at(root, until), env), line_counts(root, rev_at(root, since), env)
    return {
        "from": since, "to": until, "prices_as_of": prices.get("as_of", "?"),
        "closed": len(closed), "clean": len(clean),
        "rework": {c.task: c.rework for c in closed if c.rework},
        "usd": round(usd, 2), "sessions": len(found), "sessions_unknown": sum(1 for s in found if not s.known),
        "unpriced": sorted({m for s in found for m in s.unpriced}),
        "by_kind": {k: round(sum(s.usd for s in known if s.kind == k), 2) for k in ("runner", "tui", "other")},
        "owner_messages": messages, "owner_minutes": round(minutes, 1), "inbox": inbox,
        "lead_h": round(statistics.median(c.lead_s for c in closed) / 3600, 1) if closed else None,
        "blocked_h": round(statistics.median(c.blocked_s for c in closed) / 3600, 1) if closed else None,
        "reverts": reverts(root, since, until), "urgent": urgent_fixes(root, since, until),
        "lines": now, "lines_before": before, "suite_s": suite_seconds(root),
        "drift": drift_lines(found),
    }


def per_task(value: float, closed: int, fmt: str) -> str:
    return fmt.format(value / closed) if closed else "—"


def share(m: dict[str, Any]) -> str:
    return f"{m['clean'] / m['closed']:.0%} ({m['clean']} з {m['closed']})" if m["closed"] else "— (жодної закритої)"


def trend(now: dict[str, int] | None, before: dict[str, int] | None, key: str) -> str:
    if not now:
        return "невідомо"
    if not before:
        return f"{now[key]:,}".replace(",", " ")
    delta = now[key] - before[key]
    return f"{now[key]:,} ({'+' if delta >= 0 else ''}{delta:,})".replace(",", " ")


def section(m: dict[str, Any], previous_suite_s: float | None = None) -> list[str]:
    """The lines of «Цифри тижня»: the five numbers and the debt trend."""
    span = f"{_day(m['from'])} → {_day(m['to'])}"
    unknown = f"; сесій без записів про токени: {m['sessions_unknown']} (вартість невідома)" if m["sessions_unknown"] else ""
    unpriced = f"; без ціни: {', '.join(m['unpriced'])} — суми щонайменше" if m["unpriced"] else ""
    suite = "невідомо (немає `.claude/state/health/tests-full.json`)" if m["suite_s"] is None else f"{m['suite_s'] / 60:.1f} хв"
    if m["suite_s"] is not None and previous_suite_s:
        suite += f" (було {previous_suite_s / 60:.1f} хв)"
    rework = "; ".join(f"`{t}` — {', '.join(r)}" for t, r in m["rework"].items())
    lead = "—" if m["lead_h"] is None else f"{m['lead_h']} год"
    waited = "—" if m["blocked_h"] is None else f"{m['blocked_h']} год"
    kinds = m["by_kind"]
    lines = m["lines"], m["lines_before"]
    return [
        (f"Вікно {span} (UTC). Пораховано `{MANUAL} week`; частку зелених gates тут не показано навмисно: "
         "вона росте й тоді, коли якість падає."),
        "",
        f"1. Закрито задач: {m['closed']}; без переробки: {share(m)}." + (f" Перероблені: {rework}." if rework else ""),
        (f"2. Ціна закритої задачі: {per_task(m['usd'], m['closed'], '${:,.2f}')} і "
         f"{per_task(m['owner_minutes'], m['closed'], '{:.0f} хв власника')}. Усього ${m['usd']:,.2f} (runner "
         f"${kinds['runner']:,.2f}, сесії з власником ${kinds['tui']:,.2f}, інші ${kinds['other']:,.2f}; оцінка за цінами від "
         f"{m['prices_as_of']}{unknown}{unpriced}); хвилини власника — {m['owner_minutes']:.0f}."),
        f"3. Від `todo/` до `done/` (медіана): {lead}; з них чекала власника в `blocked/`: {waited}.",
        f"4. Відкати: {m['reverts']}; термінові виправлення: {m['urgent']}.",
        (f"5. Втручання власника: {m['owner_messages'] + m['inbox']} (повідомлень у сесіях {m['owner_messages']}, "
         f"відповідей і задач через inbox {m['inbox']})."),
        "",
        (f"Борг проти початку вікна: рядків коду {trend(*lines, 'code')}, тестів {trend(*lines, 'tests')}, "
         f"записів `.engine/` {trend(*lines, 'records')}; повний набір тестів — {suite}."),
        *(["", *m["drift"]] if m["drift"] else []),
    ]


def short_line(name: str, m: dict[str, Any]) -> str:
    return (f"{name} — закрито {m['closed']}, без переробки {share(m).split(' ')[0]}, {per_task(m['usd'], m['closed'], '${:,.0f}')} на задачу, "
            f"втручань {m['owner_messages'] + m['inbox']}")


def morning_line(projects: list[Path], until: float) -> str:
    """The one line of the morning idle report: the last seven days, every project."""
    prices = load_prices()
    parts = []
    for root in projects:
        try:
            parts.append(short_line(root.name, measure(root, until - 7 * 86400, until, prices)))
        except (OSError, ValueError) as error:
            parts.append(f"{root.name} — не пораховано ({error})")
    return "Цифри тижня (7 днів, `weekly_metrics.py week`): " + "; ".join(parts) + "."


def _day(when: float) -> str:
    return datetime.fromtimestamp(when, UTC).strftime("%Y-%m-%d %H:%M")


# ------------------------------------------------------------------ entry points


def _utc(when: datetime) -> datetime:
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def _window(args: argparse.Namespace) -> tuple[float, float]:
    if getattr(args, "start", None):
        since, until = (_utc(datetime.fromisoformat(value)).timestamp() for value in (args.start, args.end))
        return since, until
    end = datetime.combine(date.fromisoformat(args.date) + timedelta(days=1), datetime.min.time(), UTC).timestamp()
    return end - args.days * 86400, end


def costs_report(root: Path, since: float, until: float) -> str:
    prices = load_prices()
    found = sorted(sessions(root, since, until, prices), key=lambda s: -s.usd)
    lines = [f"Сесії {root.name}, {_day(since)} → {_day(until)} (UTC); оцінка за цінами від {prices.get('as_of')}:", ""]
    lines += ["| сесія | вид | вартість | runner записав | повідомлень власника |", "|---|---|---|---|---|"]
    for s in found:
        reported = f"${s.reported:,.2f}" if s.reported else "—"
        lines.append(f"| `{s.sid}` | {s.kind} | {s.money(str(prices.get('as_of')))} | {reported} | {s.owner_messages} |")
    lines += ["", f"Разом: ${sum(s.usd for s in found if s.known):,.2f}; сесій {len(found)}, з них без записів про токени {sum(1 for s in found if not s.known)}."]
    lines += drift_lines(found)
    return "\n".join(lines)


def table(roots: list[Path], since: float, until: float) -> str:
    prices = load_prices()
    head = ["| | " + " | ".join(r.name for r in roots) + " |", "|---|" + "---|" * len(roots)]
    rows = [measure(r, since, until, prices) for r in roots]
    def row(label: str, cell: Any) -> str:
        return f"| {label} | " + " | ".join(cell(m) for m in rows) + " |"
    body = [
        row("закрито задач", lambda m: str(m["closed"])),
        row("без переробки", share),
        row("усього, $", lambda m: f"{m['usd']:,.2f}"),
        row("з них runner / з власником / інші, $", lambda m: " / ".join(f"{m['by_kind'][k]:,.0f}" for k in ("runner", "tui", "other"))),
        row("$ на закриту задачу", lambda m: per_task(m["usd"], m["closed"], "{:,.2f}")),
        row("хвилин власника на задачу", lambda m: per_task(m["owner_minutes"], m["closed"], "{:.0f}")),
        row("todo→done, медіана, год", lambda m: "—" if m["lead_h"] is None else str(m["lead_h"])),
        row("з них у blocked/, медіана, год", lambda m: "—" if m["blocked_h"] is None else str(m["blocked_h"])),
        row("відкати / термінові виправлення", lambda m: f"{m['reverts']} / {m['urgent']}"),
        row("втручання власника (сесії + inbox)", lambda m: f"{m['owner_messages'] + m['inbox']} ({m['owner_messages']} + {m['inbox']})"),
        row("рядків коду", lambda m: trend(m["lines"], m["lines_before"], "code")),
        row("рядків тестів", lambda m: trend(m["lines"], m["lines_before"], "tests")),
        row("рядків записів .engine/", lambda m: trend(m["lines"], m["lines_before"], "records")),
        row("сесій без записів про токени", lambda m: str(m["sessions_unknown"])),
    ]
    drift = [line for m, r in zip(rows, roots, strict=True) for line in [f"{r.name}: {d[2:]}" for d in m["drift"]]]
    return "\n".join([*head, *body, "", f"Оцінка за цінами від {prices.get('as_of')}.", *drift])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    week = sub.add_parser("week")
    week.add_argument("--project", default=None)
    week.add_argument("--date", default=today)
    week.add_argument("--days", type=int, default=7)
    week.add_argument("--json", action="store_true")
    costs = sub.add_parser("costs")
    costs.add_argument("--project", default=None)
    costs.add_argument("--date", default=today)
    costs.add_argument("--days", type=int, default=1)
    costs.add_argument("--from", dest="start")
    costs.add_argument("--to", dest="end")
    tab = sub.add_parser("table")
    tab.add_argument("--from", dest="start", required=True)
    tab.add_argument("--to", dest="end", required=True)
    tab.add_argument("--project", action="append", required=True)
    args = parser.parse_args(argv)
    if args.command == "table":
        since, until = _window(args)
        print(table([Path(p).expanduser().resolve() for p in args.project], since, until))
        return 0
    root = Path(args.project).expanduser().resolve() if args.project else budget.project_root()
    since, until = _window(args)
    if args.command == "costs":
        print(costs_report(root, since, until))
        return 0
    m = measure(root, since, until)
    print(json.dumps(m, ensure_ascii=False, indent=1) if args.json else "\n".join(section(m)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
