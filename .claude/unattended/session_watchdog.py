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

Board 606 — the owner is reached without the halt marker, and nothing waits silently:
- a question to the owner with no halt line (a last line ending «?», or words that wait for the owner's answer:
  «Відповідь на ці питання…», «Після твоєї відповіді…», «чекаю твого…» — `ASKS_OWNER`), idle --notify-after-min,
  no `PushNotification` in its turn → the session ITSELF is woken: one `send-keys` «Ти стоїш N хв, чекаючи
  власника — надішли йому PushNotification…» per question (the entry's uuid, `asked`). A session already woken
  this way that still did not notify, a remote-control bridge or no tmux session → the 605 request to the operator.
- a request to the operator of this project (`<date>-<project>-…md` in --operator-dir, or named in the session's
  transcript) with no answer `done/<name>.md` after its `Дедлайн:` line (no line: written + --operator-deadline-hours,
  default 4) → one `send-keys` «Сонько не відповів на <name> за N год…» into the idle session (`overdue`).
  Only `done/<name>.md` is the answer: `done/<name>.request.md` is the request the operator took (the dead run of
  2026-11-26 left exactly that).
- a board runner of a project in --projects (default ~/.config/claude-engine/projects.txt) `state=waiting-owner`
  over --runner-after-min (30) → one `send-keys` «runner чекає відповіді на <номер — назва>…» into the idle
  session watched for that project, once per card (`cards`); no served session → one request to the operator.
A wake is typed only into an idle session: the last word is the assistant's, at least 3 minutes old.

Board 607 — what is typed must arrive, and it is checked where it arrives. On 2026-11-27 three wakes lay unsent in
upwork-remote's input box: one `send-keys <text> Enter` call reaches Claude Code's TUI as a paste, its Enter a new
line. Every line typed now goes through `deliver`: the input box is read first (`capture-pane -e`; the dim
suggestion Claude Code draws there is not text) and text already lying there is left alone — logged, the owner's
notice goes to the operator instead; then `send-keys -l <text>`, a pause, a separate `Enter`, one more `Enter` when the
text still lies in the box; delivered only when the newest transcript holds the prompt as a new user message within
--deliver-seconds (20), else «не дійшло» and the fallback. The same question is said once by its text's digest, not by
the entry, so a question repeated after a compaction is not a new wake. A wake that asks for `PushNotification` asks
for it after a background `sleep 70`: for 60 s after a keystroke Claude Code counts the terminal as attended and the
tool answers «Not sent because you're active in this terminal» (seen live in the run of board 607).

Board 423 — under all the named reasons, one check that does not care about the reason (stall_check.py): for the
engine and every project, work that can move and no movement for --stall-after-min (30) → a wake, then a request to
the operator with the exact restart command, then one line to the owner; once each per stall.
Board 427 — the conversation's silence is that work too: one ping per silence; the owner's interrupt past 2 h, work
without a commit for a day and the records «come back at a time» (stall_check.py, docs/session-watchdog.md).

The newest transcript is taken as the live one: the entrypoint does not tell a live session from a
`claude -p` run (the remote-control child writes "sdk-cli" too), so in a project where the board
runner also works the newest may be the runner's (docs/session-watchdog.md, «Limits»). Exit 0 when every watch was read, 1 when a `tmux send-keys`
failed (the reset is then not marked, the next run tries again), 2 on a usage error.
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
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
# the one definition of the limit notice, of its reset time and of the limit only the owner lifts (board 417)
from board_state import OWNER_LIMIT, USAGE_LIMIT, reset_from_text

MESSAGE = "Продовжуй"
MARGIN_SECONDS = 180
TAIL_BYTES = 2_000_000  # a live transcript grows to tens of megabytes; the last messages are enough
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

HALT_LINE = re.compile(r"^[ \t]*OVERSEER_(?:BLOCK|ESCALATE|ADR_REQUIRED|SLICE_AWAITING_OWNER|SLICE_COMPLETE)\b:?[ \t]*(?P<why>.*)$",
                       re.MULTILINE)
REQUEST_PATH = re.compile(r"(?P<path>(?:~|/)[^\s`'\"«»()]*?/requests/(?P<name>[\w.-]+?)(?:\.request)?\.md)")
WAKE_MESSAGE = "Оператор відповів: {path}"
# Board 606: the owner's question without a halt marker. Read from the real endings of upwork-sales-engine on
# 2026-11-25…27 (tasks/done/606-owner-reached-without-halt-marker/report.md): «Відповідь на ці питання — це й
# затвердження», «Після твоєї відповіді запечатаю J-3», «Згоден?». A promise of work («Підготую ці зміни…») is not it.
ASK_LINES = 4
ASKS_OWNER = re.compile(
    r"(?i)(?:\bвідповідь на (?:ці|це|питання|рішення|уточнення)|\b(?:твоя|ваша) відповідь|\bпісля (?:твоєї|вашої) відповіді"
    r"|\bпісля (?:твого|вашого) (?:«так»|слова|рішення)|\bчекаю (?:на )?(?:твою|вашу|твого|вашого|твоєї|вашої|відповід|рішенн|власник)"
    r"|\bчека(?:є|ють) (?:печатки|власника|твоєї|вашої|твого|вашого|твоє|рішення власника)|\bawait(?:s|ing)? (?:the )?owner"
    r"|\bwaiting for (?:the )?owner)")
# Claude Code drops a PushNotification for 60 s after the last keystroke («you're active in this terminal», board 607),
# and the wake is a keystroke: the session waits that out in the background first.
PUSH_LATER = "запусти в Bash з run_in_background `sleep 70`, а коли він закінчиться, надішли власнику PushNotification"
ASK_WAKE = "Ти стоїш {minutes} хв, чекаючи власника: " + PUSH_LATER + " з питанням одним рядком і стій далі"
ASK_WAKE_START = "Ти стоїш "
OVERDUE_WAKE = ("Сонько не відповів на {name} за {hours} год (дедлайн {deadline}) — перевір ~/sonko/ "
                "(запит, done/, лог прогону), потім " + PUSH_LATER + " одним рядком")
RUNNER_WAKE = "runner чекає відповіді на {cards}: " + PUSH_LATER + " одним рядком і стій далі"
DEADLINE_LINE = re.compile(r"^[ \t*-]*(?:Дедлайн|Deadline)\s*[:：]\s*\**\s*`?(?P<when>[0-9][0-9T:.+\-Z ]+?)`?\s*\**\s*$",
                           re.MULTILINE | re.IGNORECASE)
DEADLINE_HOURS = 4.0
RUNNER_AFTER_MIN = 30.0
RUNNER_STATUS = re.compile(r"^state=(?P<state>\S+).*?\bsince=(?P<since>\S+)", re.MULTILINE)
RUNNER_CARD = re.compile(r"^чекає відповіді власника: (?P<file>\S+?\.md)\b", re.MULTILINE)
NOTIFY_AFTER_MIN = 20.0
OWNER_WORDS = ("Власник, 2026-11-26, сесія двигуна engine-27, дослівно: «якщо вони мають якийсь критичний імпас, "
               "то треба, щоб вони мене таки дістали з ним.» (tasks/done/605-sessions-reach-owner-on-real-stop/task.md); "
               "2026-11-27, там само: «Так, скажи мені, чому у нас простоювали наші всі клієнти?» "
               "(tasks/done/606-owner-reached-without-halt-marker/task.md)")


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
    for line in reversed(lines[-ASK_LINES:]):
        bare = line.rstrip("*_`»)\" ").strip()
        if bare.endswith("?") or ASKS_OWNER.search(bare):
            return line
    return None


def age_of(entry: Entry, now: float) -> float | None:
    said = parse_stamp(str(entry.get("timestamp", "")))
    return None if said is None else now - said.timestamp()


def notice(project: Path, talk: list[Entry], now: float, after: float, max_age: float) -> tuple[str, str, str] | None:
    """(key, reason, first line) when the owner must be told, else None. Reason «owner-limit», «question»
    (a question nobody was told of) or «question-unheard» (the session was woken for it and still did not notify)."""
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
    reason = "question-unheard" if text_of(last_prompt(talk) or {}).startswith(ASK_WAKE_START) else "question"
    return f"{reason}:{digest(asked)}:{owner_anchor(talk)}", reason, asked[:200]


# User messages that are not the owner speaking: the CLI's compaction notice, a background task's or another
# session's message, and every line this watchdog types. A stop is the owner's last word plus what came after it.
MACHINE_PROMPTS = ("This session is being continued", "<task-notification>", "Another Claude session sent", "<",
                   ASK_WAKE_START, MESSAGE, "Оператор відповів: ", "Сонько не відповів на ", "runner ", "Сторож: ")


def owner_anchor(talk: list[Entry]) -> str:
    """The stamp of the owner's last message: the same question asked again before the owner spoke again is the same
    stop (a compaction repeats it); after the owner spoke it is a new stop, said again (overseer BLOCK, board 607)."""
    for entry in reversed(talk):
        content = (entry.get("message") or {}).get("content")
        if entry.get("type") == "user" and isinstance(content, str) and not content.lstrip().startswith(MACHINE_PROMPTS):
            return str(entry.get("timestamp") or entry.get("uuid") or "")
    return ""


def digest(line: str) -> str:
    """The same question in other whitespace or markup is the same question within one stop (board 607)."""
    bare = re.sub(r"[\s*_`»«\"]+", " ", line).strip().lower()
    return hashlib.sha256(bare.encode()).hexdigest()[:16]


def last_prompt(talk: list[Entry]) -> Entry | None:
    """The last genuine user message (a string content): the owner's — or a line the watchdog typed."""
    return next((e for e in reversed(talk) if e.get("type") == "user" and isinstance((e.get("message") or {}).get("content"), str)),
                None)


def idle_for(talk: list[Entry], now: float) -> float | None:
    """Seconds the session has stood after its own last word; None while it works or the owner just wrote."""
    if not talk or talk[-1].get("type") != "assistant" or not text_of(talk[-1]).strip():
        return None
    age = age_of(talk[-1], now)
    return age if age is not None and age >= MARGIN_SECONDS else None


def request_text(name: str, project: Path, reason: str, line: str, now: float) -> str:
    if reason == "owner-limit":
        what = ("сесія стоїть на ліміті, який знімає лише власник: «" + line + "». Підняти ліміт — https://claude.ai/settings/usage; "
                "після цього сесія продовжить сама або на «Продовжуй».")
    elif reason == "interrupted":  # board 427: the line is said as it is, the owner took the wheel
        what = line + ". Сесію сторож не будить: розмову перервали ви."
    elif reason == "runner-waits":
        what = ("board runner проєкту стоїть і чекає відповіді власника на " + line + ". Відповісти — під `Відповідь:` у "
                "картці в `tasks/blocked/` проєкту або файлом в inbox.")
    else:
        what = "сесія зупинилась і чекає відповіді власника: «" + line + "». Відповісти — у самій сесії (Remote Control чи tmux)."
    source = (f"`{project}/.claude/unattended/board-runner.sh --status`" if reason == "runner-waits"
              else f"transcript сесії tmux `{name}`, проєкт `{project}`")
    return (f"# Переслати власникові: {name} чекає власника\n\n"
            f"Що зробити: одним повідомленням переслати власникові — «{name} ({project}): {what}»\n\n"
            f"За чим: {source}; запит написав `{Path(__file__).resolve()}` о {stamp(now)}.\n\n"
            "Успіх: повідомлення дійшло власникові; у відповіді (done/ під тією самою назвою) — коли й яким каналом.\n\n"
            f"Слова власника: {OWNER_WORDS}\n")


def write_request(folder: Path, name: str, project: Path, reason: str, line: str, now: float) -> Path:
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    slug = re.sub(r"[^A-Za-z0-9-]+", "-", project.name).strip("-") or "project"
    what = "runner-waits-owner" if reason == "runner-waits" else f"session-waits-{reason}-{re.sub(r'[^A-Za-z0-9-]+', '-', name)}"
    path = folder / f"{day}-{slug}-{what}.md"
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
        answer = requests.parent / "done" / f"{found['name']}.md"  # `<name>.request.md` there is the request taken (606)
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


def default_projects() -> Path | None:
    path = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "claude-engine" / "projects.txt"
    return path if path.is_file() else None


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
    parser.add_argument("--operator-deadline-hours", type=float, default=DEADLINE_HOURS,
                        help="a request to the operator with no `Дедлайн:` line is overdue this long after it was written (board 606)")
    parser.add_argument("--projects", type=Path, default=default_projects(), metavar="FILE",
                        help="one project path a line: their board runners waiting for the owner are said (board 606)")
    parser.add_argument("--runner-after-min", type=float, default=RUNNER_AFTER_MIN)
    parser.add_argument("--stall-after-min", type=float, default=30.0,
                        help="work that can move and no movement this long: the general check's first rung (board 423)")
    parser.add_argument("--stall-wake-min", type=float, default=10.0,
                        help="after a wake with no movement this long, the operator is asked to restart (board 423)")
    parser.add_argument("--stall-owner-min", type=float, default=30.0,
                        help="after the operator's request with no movement this long, the owner is told (board 423)")
    parser.add_argument("--deliver-seconds", type=float, default=DELIVER_SECONDS,
                        help="how long a typed line may take to appear in the transcript before it counts as not arrived (board 607)")
    args = parser.parse_args(argv)
    if not args.watch or any("=" not in w or w.startswith("=") or w.endswith("=") for w in args.watch):
        parser.error("give at least one --watch TMUX=PROJECT")
    return args


def served(name: str) -> str | None:
    """None when keys typed into the tmux session reach its conversation, else why not."""
    if tmux("has-session", "-t", name).returncode != 0:
        return "there is no such tmux session"
    if runs_remote_control(name):
        return "the pane runs `claude remote-control`, keys do not reach it"
    return None


RULE = re.compile(r"^[ \t]*─{8,}[ \t]*$")
ANSI = re.compile(r"\x1b\[([0-9;]*)m")
PROMPT_MARK = "❯"
DELIVER_SECONDS = 20.0
KEY_PAUSE = 0.4


def visible(line: str) -> str:
    """A captured line without its escapes and without what is drawn dim (Claude Code's suggestion in the input box)."""
    out, dim, at = [], False, 0
    for code in ANSI.finditer(line):
        if not dim:
            out.append(line[at:code.start()])
        params = code.group(1).split(";") if code.group(1) else ["0"]
        dim = (dim or "2" in params) and not any(p in ("0", "22") for p in params)
        at = code.end()
    if not dim:
        out.append(line[at:])
    return "".join(out)


def input_box(name: str) -> str | None:
    """The text lying unsent in the Claude Code input box of the pane ("" when empty); None when no input box shows."""
    shown = tmux("capture-pane", "-e", "-p", "-t", name)
    if shown.returncode != 0:
        return None
    lines = shown.stdout.rstrip("\n").splitlines()
    rules = [i for i, line in enumerate(lines) if RULE.match(visible(line))]
    if len(rules) < 2 or not visible(lines[rules[-2] + 1]).lstrip().startswith(PROMPT_MARK):
        return None
    box = " ".join(visible(line) for line in lines[rules[-2] + 1:rules[-1]])
    return box.replace(PROMPT_MARK, "", 1).replace("\xa0", " ").strip()


def prompts(project: Path, message: str) -> int:
    """How many times the newest transcript holds `message` as a user message."""
    found = live_transcript(project)
    if found is None:
        return 0
    return sum(1 for e in conversation(found[1]) if e.get("type") == "user" and text_of(e).strip() == message)


def deliver(name: str, project: Path, message: str, wait: float) -> tuple[str, str]:
    """Type one line into a Claude Code TUI and see it arrive (board 607). ("sent", "") — a new user message in the
    newest transcript; ("occupied", text) — unsent text lay in the input box, nothing typed; ("no-box", "") — no input
    box on the screen; ("failed", why) — tmux refused; ("undelivered", what the box holds) — typed, never arrived."""
    lying = input_box(name)
    if lying is None:
        return "no-box", ""
    if lying:
        return "occupied", lying
    before = prompts(project, message)
    for keys in (("-l", message), ("Enter",)):
        done = tmux("send-keys", "-t", name, *keys)
        if done.returncode != 0:
            return "failed", done.stderr.strip()
        time.sleep(KEY_PAUSE)
    start, again = time.monotonic(), False
    while True:
        if prompts(project, message) > before:
            return "sent", ""
        if time.monotonic() - start >= wait:
            return "undelivered", input_box(name) or ""
        if not again and input_box(name):  # still in the box: the Enter became a new line
            again = True
            if tmux("send-keys", "-t", name, "Enter").returncode != 0:
                return "failed", "the second Enter"
        time.sleep(0.5)


def type_into(args: argparse.Namespace, name: str, project: Path, message: str, why: str) -> bool | None:
    """Type one line into the session: True arrived, False failed (not sent or not arrived), None not typed (dry run,
    not served, the input box holds unsent text or is not shown)."""
    if args.dry_run:
        print(f"{name}: would send «{message}»")
        return None
    blocked = served(name)
    if blocked is not None:
        print(f"{name}: {why}, but {blocked}")
        return None
    outcome, detail = deliver(name, project, message, args.deliver_seconds)
    if outcome == "sent":
        print(f"{name}: sent «{message}»")
        return True
    if outcome == "occupied":
        print(f"{name}: {why}, but unsent text lies in the input box, nothing typed over it: «{detail[:200]}»")
        return None
    if outcome == "no-box":
        print(f"{name}: {why}, but the pane shows no Claude Code input box, nothing typed")
        return None
    if outcome == "failed":
        print(f"{name}: tmux send-keys failed ({why}): {detail}", file=sys.stderr)
    else:
        print(f"{name}: не дійшло — «{message[:80]}…» is not in the transcript after {args.deliver_seconds:g} s; "
              f"the input box holds «{detail[:200]}» ({why})", file=sys.stderr)
    return False


def tell_operator(args: argparse.Namespace, name: str, project: Path, reason: str, line: str, now: float) -> bool | None:
    """One request to the owner's operator: True written, False failed, None not written (dry run, no folder)."""
    if args.dry_run or args.operator_dir is None:
        print(f"{name}: would tell the owner ({reason}): {line}" + ("" if args.dry_run else " — no --operator-dir, nothing written"))
        return None
    try:
        written = write_request(args.operator_dir.expanduser(), name, project, reason, line, now)
    except OSError as exc:
        print(f"{name}: the request to the operator was not written: {exc}", file=sys.stderr)
        return False
    print(f"{name}: told the owner ({reason}) through {written}")
    return True


def remember(args: argparse.Namespace, state: dict[str, Any], key: str, now: float, **fields: Any) -> None:
    state[key] = state.get(key, {}) | fields | {f"{next(iter(fields))}_utc": stamp(now)}
    save_state(args.state, state)


def owner_side(args: argparse.Namespace, name: str, project: Path, now: float, state: dict[str, Any]) -> bool:
    """Boards 605/606: reach the owner when the session waits for them; wake a session whose operator answered or
    is overdue. True on a failure."""
    found = live_transcript(project)
    if found is None:
        return False
    talk = conversation(found[1])
    memory = state.get(name, {})
    told = notice(project, talk, now, args.notify_after_min * 60, args.max_age_hours * 3600)
    failed = False
    said = memory.get("said", [])
    if told is not None and told[0] not in (memory.get("notified"), memory.get("asked"), *said):
        key, reason, line = told
        woke, typed = None, reason == "question" and served(name) is None
        if typed:  # the owner asked for the notice in the session itself (606)
            minutes = int((age_of(talk[-1], now) or 0) // 60)
            woke = type_into(args, name, project, ASK_WAKE.format(minutes=minutes), "the session waits for the owner")
            if woke:
                remember(args, state, name, now, asked=key, said=(said + [key])[-50:])
            failed = woke is False
        if not woke and not (typed and args.dry_run):
            # not served, or the wake did not arrive (board 607): the operator passes the question on
            wrote = tell_operator(args, name, project, reason, line, now)
            if wrote:
                remember(args, state, name, now, notified=key, said=(said + [key])[-50:])
            failed = failed or wrote is False
    memory = state.get(name, {})
    answer = answered_request(talk, now)
    if answer is not None and memory.get("woken") != str(answer):
        sent = type_into(args, name, project, WAKE_MESSAGE.format(path=answer), f"the operator answered ({answer})")
        if sent:
            remember(args, state, name, now, woken=str(answer))
        failed = failed or sent is False
    if args.operator_dir is not None and idle_for(talk, now) is not None:
        for request, deadline, since in overdue_requests(args, project, found[1], now):
            if request in state.get(name, {}).get("overdue", []):
                continue
            message = OVERDUE_WAKE.format(name=request, hours=f"{(now - since) / 3600:.1f}", deadline=stamp(deadline))
            sent = type_into(args, name, project, message, f"the operator is overdue on {request}")
            if sent:
                remember(args, state, name, now, overdue=state.get(name, {}).get("overdue", []) + [request])
            failed = failed or sent is False
    return failed


def deadline_of(text: str, written: float, hours: float) -> float:
    found = DEADLINE_LINE.search(text)
    when = parse_stamp(found["when"].strip().replace(" ", "T")) if found else None
    if when is not None and when.tzinfo is None:
        when = when.replace(tzinfo=ZoneInfo("UTC"))
    return when.timestamp() if when is not None else written + hours * 3600


def overdue_requests(args: argparse.Namespace, project: Path, entries: list[Entry], now: float) -> list[tuple[str, float, float]]:
    """(name, deadline, written) of this project's requests to the operator past their deadline with no `done/<name>.md`:
    named `<date>-<project>-…`, or named anywhere in the session's transcript tail. The request lies in requests/ until
    the operator takes it, then as done/<name>.request.md; a deadline older than --max-age-hours is let go."""
    requests = args.operator_dir.expanduser()
    done = requests.parent / "done"
    seen = " ".join(text_of(e) for e in conversation(entries))
    mine = re.compile(r"^\d{4}-\d{2}-\d{2}-" + re.escape(project.name) + r"-")
    found: dict[str, Path] = {}
    for folder, tail in ((requests, ".md"), (done, ".request.md")):
        for path in folder.glob(f"*{tail}") if folder.is_dir() else []:
            stem = path.name[: -len(tail)]
            if folder == requests and stem.endswith(".request"):
                stem = stem[: -len(".request")]
            if mine.match(stem) or stem in seen:
                found.setdefault(stem, path)
    late = []
    for stem, path in sorted(found.items()):
        if (done / f"{stem}.md").exists():
            continue
        try:
            written, text = path.stat().st_mtime, path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        deadline = deadline_of(text, written, args.operator_deadline_hours)
        if deadline <= now <= deadline + args.max_age_hours * 3600:
            late.append((stem, deadline, written))
    return late


STATUS: dict[str, str] = {}  # the runner's `--status` of this run, per project (board 427: stall_check reads its limit)


def runner_status(project: Path) -> str:
    STATUS[str(project.resolve())] = shown = _runner_status(project)
    return shown


def _runner_status(project: Path) -> str:
    script = project / ".claude/unattended/board-runner.sh"
    if not script.is_file():
        return ""
    try:
        done = subprocess.run(["bash", str(script), "--status"], cwd=project, capture_output=True, text=True, timeout=120,
                              check=False, env={**os.environ, "CLAUDE_PROJECT_DIR": str(project),
                                                # cron's PATH holds only an older python3, on which the board's summary fails
                                                "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ.get('PATH', '')}"})
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout


def card_label(project: Path, card: str) -> str:
    """«314 — <the card's title>»: the number and the first heading of tasks/blocked/<card>."""
    number, _, rest = card.removesuffix(".md").partition("-")
    try:
        heads = [l[2:].strip() for l in (project / "tasks/blocked" / card).read_text(encoding="utf-8").splitlines() if l.startswith("# ")]
    except OSError:
        heads = []
    title = (heads[0] if heads else rest)[:120]
    return title if title.startswith((f"{number} ", f"{number}:")) else f"{number} — {title}"


def runner_side(args: argparse.Namespace, watches: dict[Path, str], now: float, state: dict[str, Any]) -> bool:
    """Board 606: a project's board runner that waits for the owner is said once per card. True on a failure."""
    failed = False
    for project in projects_of(args.projects):
        status = runner_status(project)
        head = RUNNER_STATUS.search(status)
        since = parse_stamp(head["since"]) if head else None
        limited = runner_owner_limit(args, project, watches, status, now, state)
        failed = failed or limited is False
        if head is None or head["state"] != "waiting-owner" or since is None or now - since.timestamp() < args.runner_after_min * 60:
            continue
        key = f"runner:{project}"
        listed = RUNNER_CARD.findall(status) or sorted(c.name for c in (project / "tasks/blocked").glob("[0-9]*.md"))
        cards = [c for c in listed if c not in state.get(key, {}).get("cards", [])]
        if not cards:
            continue
        labels = card_label(project, cards[0]) + (f" (і ще {len(cards) - 1})" if len(cards) > 1 else "")
        name = watches.get(project.resolve())
        sent = None
        if name is not None and served(name) is None:
            found = live_transcript(project)
            if found is None or idle_for(conversation(found[1]), now) is None:
                print(f"{name}: the runner waits for the owner ({labels}); the session is busy, next run")
                continue
            sent = type_into(args, name, project, RUNNER_WAKE.format(cards=labels), "the runner waits for the owner")
        else:  # no session the keys reach: the operator tells the owner
            sent = tell_operator(args, f"runner {project.name}", project, "runner-waits", labels, now)
        if sent:
            remember(args, state, key, now, cards=state.get(key, {}).get("cards", []) + cards)
        failed = failed or sent is False
    return failed


RUNNER_OWNER_LIMIT = re.compile(r"^state=waiting-limit task=(?P<task>\S+) .*\breason=owner-limit\b", re.MULTILINE)
RUNNER_LIMIT_WAKE = ("runner {project} стоїть на ліміті, який знімає лише власник (задача {task}): " + PUSH_LATER +
                     " одним рядком — підняти ліміт на https://claude.ai/settings/usage — і стій далі")


def runner_owner_limit(args: argparse.Namespace, project: Path, watches: dict[Path, str], status: str, now: float,
                       state: dict[str, Any]) -> bool | None:
    """Board 417: the runner waits on a limit only the owner lifts (status reason `owner-limit`). Said once
    per such wait; the memory is cleared when the runner stops waiting on it. True told, False failed."""
    key = f"runner-limit:{project}"
    found = RUNNER_OWNER_LIMIT.search(status)
    if found is None:
        if state.get(key, {}).get("told"):
            remember(args, state, key, now, told=False)
        return None
    if state.get(key, {}).get("told"):
        return None
    name = watches.get(project.resolve())
    line = RUNNER_LIMIT_WAKE.format(project=project.name, task=found["task"])
    if name is not None and served(name) is None:
        talk = live_transcript(project)
        if talk is None or idle_for(conversation(talk[1]), now) is None:
            print(f"{name}: the runner waits on the owner's limit; the session is busy, next run")
            return None
        sent = type_into(args, name, project, line, "the runner waits on the owner's limit")
    else:
        sent = tell_operator(args, f"runner {project.name}", project, "runner-owner-limit", line, now)
    if sent:
        remember(args, state, key, now, told=True)
    return sent


def projects_of(path: Path | None) -> list[Path]:
    if path is None:
        return []
    try:
        lines = path.expanduser().read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [Path(line.strip()).expanduser() for line in lines if line.strip() and not line.lstrip().startswith("#")]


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
        sent = type_into(args, name, Path(project).expanduser(), MESSAGE, f"the limit reset at {stamp(reset)}")
        if sent is False:
            failed = True
        if not sent:
            continue
        state[name] = state.get(name, {}) | {"reset": reset, "sent_utc": stamp(now)}
        save_state(args.state, state)
    watches = {Path(p).expanduser().resolve(): n for n, _, p in (w.partition("=") for w in args.watch)}
    failed = runner_side(args, watches, now, state) or failed
    import stall_check  # board 423: under the named reasons, one check that does not care about the reason
    stall_check.RUNNER_STATUS = STATUS  # this run's `--status` (run as __main__, this module is not stall_check's `sw`)
    failed = stall_check.stall_side(args, watches, now, state) or failed
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
