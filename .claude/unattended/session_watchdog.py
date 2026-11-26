#!/usr/bin/env python3
"""A live session that hit the subscription's limit goes on by itself once the limit resets (board 604).

    python3 .claude/unattended/session_watchdog.py --watch proj-remote=~/projects/proj
    python3 .claude/unattended/session_watchdog.py --watch a=/p/a --watch b=/p/b --dry-run

Run from the operator's cron every few minutes (docs/session-watchdog.md). For each `--watch
TMUX=PROJECT` it reads the newest interactive transcript of PROJECT under ~/.claude/projects/ and,
when the last message of the conversation is the CLI's «You've hit your session limit · resets …»,
sends `Продовжуй` into the tmux session TMUX once the reset time plus a margin (3 minutes) has
passed — one `tmux send-keys` per reset, never twice for the same one.

WHY. In mamamemory the live tmux session stood still after the limit four times, about 25 hours,
12.7 of them after the limit had already reset (~/engine-ops/mamamemory-stuck-analysis.md, B2):
Claude Code does not continue by itself, and the board runner, which waits out a limit on its own,
did not run there. The interactive session had nothing.

It does nothing when:
- the conversation went on after the limit (a later message: the owner wrote, a notification
  came, the session is working again) — the limit is no longer the last word;
- the reset time (plus the margin) has not come yet;
- this reset was already answered (the state file remembers the reset per tmux session);
- the reset is older than --max-age-hours (default 24): an old stuck conversation found on the
  first run is not woken up days later;
- the tmux session does not exist.
The reset time is the transcript's own `resetsAt` (epoch seconds); without it, the time in the
notice's text («resets 1:30am (UTC)»), the first such time after the notice.

- the pane runs `claude remote-control` — the conversation is driven from claude.ai, keys typed
  into the pane do not reach it (found on 2026-11-14: mamamemory-remote is such a bridge).
Board 605 — two more states, as the backup of the session's own `PushNotification` (the Stop hook asks for it):
- the owner-only limit («You've hit your monthly spend limit · raise it at …»: only the owner raises it) and a
  real stop (the last word is a halt line `OVERSEER_…` or a question, idle --notify-after-min, default 20,
  and no `PushNotification` in that turn) → ONE request to the owner's operator in --operator-dir
  (`<date>-<project>-session-waits-<reason>.md`): pass the owner the session, the reason and the first line of
  the question. Once per state (the transcript entry's uuid in the state file), never older than --max-age-hours;
  without --operator-dir it is only printed.
- the session's last word waits for the operator (it names `…/requests/<name>.md`) and the answer
  `…/done/<name>.md` has lain there over the margin → `tmux send-keys -t TMUX «Оператор відповів: <path>»`, once per
  answer (not into a remote-control bridge; there the session's own `operator_wait.sh` wakes it).

The newest transcript is taken as the live one: the entrypoint does not tell a live session from a
`claude -p` run (the remote-control child writes "sdk-cli" too), so in a project where the board
runner also works the newest may be the runner's (docs/session-watchdog.md, «Limits»). Exit 0 when every watch was read, 1 when a `tmux send-keys`
failed (the reset is then not marked, the next run tries again), 2 on a usage error.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from board_state import USAGE_LIMIT  # the one definition of the limit notice

MESSAGE = "Продовжуй"
MARGIN_SECONDS = 180
TAIL_BYTES = 2_000_000  # a live transcript grows to tens of megabytes; the last messages are enough
RESET_TEXT = re.compile(
    r"resets\s+(?:(?P<mon>[A-Z][a-z]{2})\s+(?P<day>\d{1,2}),?\s+(?:at\s+)?)?"
    r"(?P<hour>\d{1,2})(?::(?P<min>\d{2}))?\s*(?P<ampm>am|pm)\s*(?:\((?P<tz>[^)]+)\))?",
    re.IGNORECASE)
MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun",
                                       "jul", "aug", "sep", "oct", "nov", "dec"), start=1)}
Entry = dict[str, Any]


def transcripts_dir(project: Path) -> Path:
    """Claude Code keeps a project's transcripts under its path with every other character a dash."""
    base = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    return base / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(project.resolve()))


def tail_entries(path: Path) -> list[Entry]:
    with path.open("rb") as handle:
        size = handle.seek(0, os.SEEK_END)
        start = max(0, size - TAIL_BYTES)
        handle.seek(max(0, start - 1))  # one byte before the window: is its first line whole?
        raw = handle.read()
    lines = raw.split(b"\n")
    if start > 0:
        lines = lines[1:]  # the line cut by the window, or only the newline before a whole one (board 1797)
    entries = []
    for line in lines:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            entries.append(item)
    return entries


def live_transcript(project: Path) -> tuple[Path, list[Entry]] | None:
    """The newest transcript of the project, with its last entries."""
    folder = transcripts_dir(project)
    candidates = sorted(folder.glob("*.jsonl"), key=lambda p: p.stat().st_mtime) if folder.is_dir() else []
    return (candidates[-1], tail_entries(candidates[-1])) if candidates else None


def cmdline(pid: str) -> str:
    try:
        return Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
    except OSError:
        return ""


def runs_remote_control(name: str) -> bool:
    """The pane runs `claude remote-control` (itself or anywhere below its shell): its conversation
    comes from claude.ai, not from the pane's keyboard, so keys typed there never reach it. The
    subcommand is a word of its own; the TUI's flag `claude --remote-control NAME` is not it — that
    session reads the pane's keys (board 1794)."""
    shown = tmux("display-message", "-p", "-t", name, "#{pane_pid}")
    pid = shown.stdout.strip()
    if shown.returncode != 0 or not pid.isdigit():
        return False
    tree, queue = [pid], [pid]
    while queue:  # every descendant: a wrapper (a script, npx) puts the bridge deeper than a child (board 1796)
        for task in Path(f"/proc/{queue.pop()}/task").glob("*/children"):
            try:
                found = [c for c in task.read_text().split() if c not in tree]
            except OSError:
                continue
            tree += found
            queue += found
    return any("remote-control" in cmdline(p).split() for p in tree)


def conversation(entries: list[Entry]) -> list[Entry]:
    return [e for e in entries if e.get("type") in ("user", "assistant") and not e.get("isSidechain")]


def text_of(entry: Entry) -> str:
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return ""


def is_limit(entry: Entry) -> bool:
    if entry.get("type") != "assistant":
        return False
    if entry.get("apiError") == "usage_limit_reached":
        return True
    text = text_of(entry)
    return bool(entry.get("isApiErrorMessage")) and len(text) <= 400 and bool(USAGE_LIMIT.search(text))


def parse_stamp(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value)
    except (ValueError, AttributeError):
        return None


def reset_from_text(text: str, said: datetime) -> float | None:
    found = RESET_TEXT.search(text)
    if not found:
        return None
    try:
        zone = ZoneInfo(found["tz"].strip()) if found["tz"] else ZoneInfo("UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return None
    hour = int(found["hour"]) % 12 + (12 if found["ampm"].lower() == "pm" else 0)
    local = said.astimezone(zone)
    when = local.replace(hour=hour, minute=int(found["min"] or 0), second=0, microsecond=0)
    if found["mon"]:
        month = MONTHS.get(found["mon"].lower())
        if not month:
            return None
        when = when.replace(month=month, day=int(found["day"]))
        if when < local - timedelta(days=1):
            when = when.replace(year=when.year + 1)
    elif when <= local:
        when += timedelta(days=1)
    return when.timestamp()


def reset_of(entry: Entry) -> float | None:
    for holder in (entry.get("quotaLimits"), (entry.get("apiErrorParams") or {}).get("rate_limit_info")):
        if isinstance(holder, dict) and isinstance(holder.get("resetsAt"), (int, float)):
            return float(holder["resetsAt"])
    said = parse_stamp(str(entry.get("timestamp", "")))
    return reset_from_text(text_of(entry), said) if said else None


def load_state(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_state(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = path.with_suffix(".tmp")
    scratch.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    scratch.replace(path)


# --- board 605: the owner-only limit, a real stop, the operator's answer ------------------------

OWNER_LIMIT = re.compile(r"spend limit|raise it at|credit balance|out of (?:extra usage|credits)", re.IGNORECASE)
HALT_LINE = re.compile(r"^[ \t]*OVERSEER_(?:BLOCK|ESCALATE|ADR_REQUIRED|SLICE_AWAITING_OWNER|SLICE_COMPLETE)\b:?[ \t]*(?P<why>.*)$",
                       re.MULTILINE)
REQUEST_PATH = re.compile(r"(?P<path>(?:~|/)[^\s`'\"«»()]*?/requests/(?P<name>[\w.-]+?)(?:\.request)?\.md)")
WAKE_MESSAGE = "Оператор відповів: {path}"
NOTIFY_AFTER_MIN = 20.0
OWNER_WORDS = ("Власник, 2026-11-26, сесія двигуна engine-27, дослівно: «якщо вони мають якийсь критичний імпас, "
               "то треба, щоб вони мене таки дістали з ним.» (tasks/done/605-sessions-reach-owner-on-real-stop/task.md)")


def is_owner_limit(entry: Entry) -> bool:
    return is_limit(entry) and bool(OWNER_LIMIT.search(text_of(entry)))


def last_turn(talk: list[Entry]) -> list[Entry]:
    """The entries after the last genuine user message (a string content)."""
    start = max((i for i, e in enumerate(talk) if e.get("type") == "user" and isinstance((e.get("message") or {}).get("content"), str)),
                default=-1)
    return talk[start + 1:]


def tool_names(entries: list[Entry]) -> set[str]:
    names = set()
    for entry in entries:
        content = (entry.get("message") or {}).get("content")
        for part in content if isinstance(content, list) else []:
            if isinstance(part, dict) and part.get("type") == "tool_use":
                names.add(str(part.get("name", "")))
    return names


def waits_for_owner(entry: Entry) -> str | None:
    """The first line of what a stopped session asks of the owner, or None: a halt line, else a last line ending «?»."""
    if entry.get("type") != "assistant" or entry.get("isApiErrorMessage"):
        return None
    text = text_of(entry)
    halt = HALT_LINE.search(text)
    if halt:
        return halt.group("why").strip() or halt.group(0).strip()
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines and lines[-1].endswith("?") else None


def age_of(entry: Entry, now: float) -> float | None:
    said = parse_stamp(str(entry.get("timestamp", "")))
    return None if said is None else now - said.timestamp()


def notice(project: Path, talk: list[Entry], now: float, after: float, max_age: float) -> tuple[str, str, str] | None:
    """(key, reason, first line) when the owner must be told, else None."""
    if not talk:
        return None
    last = talk[-1]
    age = age_of(last, now)
    if age is None or age > max_age:
        return None
    key = str(last.get("uuid") or last.get("timestamp"))
    if is_owner_limit(last):
        return key, "owner-limit", text_of(last).strip().splitlines()[0][:200]
    asked = waits_for_owner(last)
    if asked is None or age < after or "PushNotification" in tool_names(last_turn(talk)):
        return None
    return key, "question", asked[:200]


def request_text(name: str, project: Path, reason: str, line: str, now: float) -> str:
    what = ("сесія стоїть на ліміті, який знімає лише власник: «" + line + "». Підняти ліміт — https://claude.ai/settings/usage; "
            "після цього сесія продовжить сама або на «Продовжуй».") if reason == "owner-limit" else (
            "сесія зупинилась і чекає відповіді власника: «" + line + "». Відповісти — у самій сесії (Remote Control чи tmux).")
    return (f"# Переслати власникові: сесія {name} чекає власника\n\n"
            f"Що зробити: одним повідомленням переслати власникові — «{name} ({project}): {what}»\n\n"
            f"За чим: transcript сесії tmux `{name}`, проєкт `{project}`; запит написав "
            f"`{Path(__file__).resolve()}` о {stamp(now)}.\n\n"
            "Успіх: повідомлення дійшло власникові; у відповіді (done/ під тією самою назвою) — коли й яким каналом.\n\n"
            f"Слова власника: {OWNER_WORDS}\n")


def write_request(folder: Path, name: str, project: Path, reason: str, line: str, now: float) -> Path:
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    slug = re.sub(r"[^A-Za-z0-9-]+", "-", project.name).strip("-") or "project"
    path = folder / f"{day}-{slug}-session-waits-{reason}-{re.sub(r'[^A-Za-z0-9-]+', '-', name)}.md"
    scratch = path.with_suffix(".tmp")
    scratch.write_text(request_text(name, project, reason, line, now), encoding="utf-8")
    scratch.replace(path)
    return path


def answered_request(talk: list[Entry], now: float) -> Path | None:
    """The operator's answer the idle session waits for: a request named in its last word, answered over the margin ago."""
    if not talk or talk[-1].get("type") != "assistant" or talk[-1].get("isApiErrorMessage"):
        return None
    for found in REQUEST_PATH.finditer(text_of(talk[-1])):
        requests = Path(found["path"]).expanduser().parent
        for tail in (".md", ".request.md"):
            answer = requests.parent / "done" / f"{found['name']}{tail}"
            try:
                if answer.is_file() and now - answer.stat().st_mtime >= MARGIN_SECONDS:
                    return answer
            except OSError:
                continue
    return None


def tmux(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["tmux", *args], capture_output=True, text=True, check=False)


def decide(name: str, project: Path, now: float, state: dict[str, Any], max_age: float) -> tuple[str, float | None]:
    """What to do for one watch: ("send", reset) or (a reason to do nothing, None)."""
    found = live_transcript(project)
    if found is None:
        return f"no transcript in {transcripts_dir(project)}", None
    path, entries = found
    talk = conversation(entries)
    if not talk or not is_limit(talk[-1]):
        return f"working: the last message of {path.name} is not the limit notice", None
    reset = reset_of(talk[-1])
    if reset is None:
        return f"the limit notice in {path.name} names no reset time it can read", None
    if now < reset + MARGIN_SECONDS:
        return f"waiting: the limit resets at {stamp(reset)}, sends after {stamp(reset + MARGIN_SECONDS)}", None
    if now > reset + max_age:
        return f"too old: the limit reset at {stamp(reset)}, more than {max_age / 3600:g} h ago", None
    if state.get(name, {}).get("reset") == reset:
        return f"already sent for the reset at {stamp(reset)}", None
    if tmux("has-session", "-t", name).returncode != 0:
        return "no such tmux session", None
    if runs_remote_control(name):
        return "skipped: the pane runs `claude remote-control`; typed keys do not reach its conversation", None
    return "send", reset


def stamp(epoch: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


def default_state_file() -> Path:
    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    return base / "claude-engine" / "session-watchdog.json"


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Send «Продовжуй» into a live tmux session once its usage limit resets.")
    parser.add_argument("--watch", action="append", default=[], metavar="TMUX=PROJECT", help="a tmux session and the project it runs in")
    parser.add_argument("--state", type=Path, default=default_state_file(), help="which resets were answered")
    parser.add_argument("--max-age-hours", type=float, default=24.0)
    parser.add_argument("--now", type=float, default=None, help="epoch seconds (tests)")
    parser.add_argument("--dry-run", action="store_true", help="say what would be sent, send nothing")
    parser.add_argument("--operator-dir", type=Path, default=None, metavar="DIR",
                        help="the owner's operator's requests folder: a notice to the owner is written there (board 605)")
    parser.add_argument("--notify-after-min", type=float, default=NOTIFY_AFTER_MIN,
                        help="a stopped session's question is passed on after this many idle minutes")
    args = parser.parse_args(argv)
    if not args.watch or any("=" not in w or w.startswith("=") or w.endswith("=") for w in args.watch):
        parser.error("give at least one --watch TMUX=PROJECT")
    return args


def owner_side(args: argparse.Namespace, name: str, project: Path, now: float, state: dict[str, Any]) -> bool:
    """Board 605: tell the owner of a stop only the owner ends; wake a session whose operator answered. True on a failure."""
    found = live_transcript(project)
    if found is None:
        return False
    talk = conversation(found[1])
    memory = state.get(name, {})
    told = notice(project, talk, now, args.notify_after_min * 60, args.max_age_hours * 3600)
    failed = False
    if told is not None and memory.get("notified") != told[0]:
        key, reason, line = told
        if args.dry_run or args.operator_dir is None:
            print(f"{name}: would tell the owner ({reason}): {line}" + ("" if args.dry_run else " — no --operator-dir, nothing written"))
        else:
            try:
                written = write_request(args.operator_dir.expanduser(), name, project, reason, line, now)
            except OSError as exc:
                print(f"{name}: the request to the operator was not written: {exc}", file=sys.stderr)
                failed = True
            else:
                memory = state[name] = memory | {"notified": key, "notified_utc": stamp(now)}
                save_state(args.state, state)
                print(f"{name}: told the owner ({reason}) through {written}")
    answer = answered_request(talk, now)
    if answer is not None and memory.get("woken") != str(answer):
        message = WAKE_MESSAGE.format(path=answer)
        if args.dry_run:
            print(f"{name}: would send «{message}»")
        elif tmux("has-session", "-t", name).returncode != 0:
            print(f"{name}: the operator answered ({answer}), but there is no such tmux session")
        elif runs_remote_control(name):
            print(f"{name}: the operator answered ({answer}); the pane runs `claude remote-control`, keys do not reach it")
        elif tmux("send-keys", "-t", name, message, "Enter").returncode != 0:
            print(f"{name}: tmux send-keys failed for the operator's answer", file=sys.stderr)
            failed = True
        else:
            state[name] = memory | {"woken": str(answer), "woken_utc": stamp(now)}
            save_state(args.state, state)
            print(f"{name}: sent «{message}»")
    return failed


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    now = time.time() if args.now is None else args.now
    state = load_state(args.state)
    failed = False
    for watch in args.watch:
        name, _, project = watch.partition("=")
        failed = owner_side(args, name, Path(project).expanduser(), now, state) or failed
        verdict, reset = decide(name, Path(project).expanduser(), now, state, args.max_age_hours * 3600)
        if verdict != "send" or reset is None:
            print(f"{name}: {verdict}")
            continue
        if args.dry_run:
            print(f"{name}: would send «{MESSAGE}» (the limit reset at {stamp(reset)})")
            continue
        sent = tmux("send-keys", "-t", name, MESSAGE, "Enter")
        if sent.returncode != 0:
            print(f"{name}: tmux send-keys failed: {sent.stderr.strip()}", file=sys.stderr)
            failed = True
            continue
        state[name] = state.get(name, {}) | {"reset": reset, "sent_utc": stamp(now)}
        save_state(args.state, state)
        print(f"{name}: sent «{MESSAGE}» (the limit reset at {stamp(reset)})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
