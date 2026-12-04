#!/usr/bin/env python3
"""The morning idle report: how many hours each session, runner and Сонько stood, and why (board 505).

    python3 .claude/unattended/idle_report.py                       # today's report → ~/engine-ops/idle/<date>.md
    python3 .claude/unattended/idle_report.py --date 2026-11-28 --print
    python3 .claude/unattended/idle_report.py --from 2026-11-27T18:00Z --to 2026-11-28T06:00Z --print

Read-only: it reads transcripts, runner journals and the operator's folders and writes one file, the report. Run
from the operator's cron every morning (docs/session-watchdog.md, «The morning idle report»).

WHY. The owner, 2026-11-28, engine session engine-27: «Міряти результат, а не механізм. Щоранку автоматичний звіт:
скільки годин кожна сесія, runner і Сонько стояли і з якої причини … Фікс вважається робочим лише тоді, коли
наступної ночі ці цифри впали.» Fixes 605 and 606 passed their tests and the next night the stalls stayed; the engine
session counted them by hand.

Two windows, both ending at 06:00 UTC of --date: the night (18:00 the day before → 06:00) and the full day
(06:00 the day before → 06:00). For each:

- a TUI session — every `--watch NAME=PROJECT` of the watchdog's line in the crontab, and the engine's own project:
  the project's interactive transcripts (a transcript whose first prompt is the board runner's is not one) merged
  into one timeline, read through `transcript_index.records_since` (never whole). A pause of at least --min-gap-min
  (10) minutes is a stall when the conversation's last word before it is the assistant's and no tool was running.
  When the last word is the owner's interrupt («[Request interrupted by user]») it is owner-notified (the owner
  stopped it) for its first 2 h, the rest no-reason (board 427); a message nobody answered is no-reason. A project
  watched under two names (the cron line's `engine-remote` and the engine itself) is one session.
  Its reason, the first that holds:
    limit            — the last word is the CLI's limit notice, or one seen earlier in the session resets later
                       (the session set itself a reminder); only up to the reset — after it nobody woke the session,
                       and the rest is no-reason;
    sonko            — a request of this project to the operator was open (asked before the pause, no answer yet)
                       and the last turn names it or speaks of Сонько / the operator;
    owner-notified   — the last word waits for the owner (the watchdog's `waits_for_owner`: a halt line, a question,
                       words that wait for an answer) and the owner was told: a `PushNotification` in that turn, or a
                       request to the operator to pass it on (`…-session-waits-…`) written during the pause;
    owner-unnotified — it waits for the owner and nobody told them;
    no-reason        — anything else (the turn ended and the work could have gone on). A pause that a background
                       task's notification ended is work, not a stall.
- a board runner — every project of ~/.config/claude-engine/projects.txt and the engine: its `events.log`. From a
  `stop waiting-owner` to the next `start` is `runner-waiting-owner` — or `runner-missed-limit` when the last
  attempt's output is the limit notice (the runner did not recognise it: 27.11, 19:16; board 417 is the fix, and
  after it the same stall is a `limit-wait`); a `limit-wait` to the next event is `limit`; a
  `stop error` is `no-reason`. A stop with nothing to do (`idle`) or on the owner's word (`stopped`) is not a stall.
- Сонько: every request in --operator-dir and its `done/` (`<name>.request.md` the request, `<name>.md` the answer):
  how long the answer took, the open ones to the window's end.

«Фікси на спостереженні»: a report in `tasks/done/*/report.md` (the engine's and every project's) written in the last
seven days with a line `Спостерігати: <reason>` (a reason code above or its label) — the hours of that reason over
every session and runner in the night before the release that carried the task (the first `v*` tag holding its
commit) and in this night. A fix works only when the second number fell.

«Скарги власника» (board 324): every open record of `.engine/feedback/` in every project, its age in hours from the
owner's words and the repeats of its class (`feedback.py status_lines`); over 48 h it is marked ⚠ and counted at the
top of the section — this report is the notice the operator sends the owner.

«Критики» (board 212): for the full day (or the one window), per project and per kind of critic, how many drafts
its subagents reviewed, how many rounds, and the median and the maximum of rounds a draft. A round is one subagent
transcript (`<session>/subagents/agent-*.jsonl` with its `.meta.json`, `agentType` a critic of CRITIC_KINDS) whose
first record falls in the window; its draft is the first `.md` path its prompt names (with `phase N` when the prompt
names one, as /plan-slice's per-phase loop does), else «без шляху». Measured from the transcripts, not from
critic_rounds.py's ledger: the result, whichever way the rounds were run. The November base: journey-critic a median of
14.5 rounds a draft, at most 63; the fix works when that median stays ≤ 3.

The first line under the heading (board 506): the week's numbers of every project — closed tasks, the share closed
without rework, dollars a closed task, the owner's interventions (`.claude/hooks/weekly_metrics.py`, the full
section is «Цифри тижня» of `/maintain`'s report).

«Вирішено без власника» (board 213): for the full day (or the one window), the AUTONOMOUS entries of
`.engine/overseer/escalations.md` — the engine's and every project's — whose time falls in it: what was decided, the
cost to reverse, how to roll it back. The owner reads it selectively; everything in it can be rolled back.

«Робота без commit-а понад добу» and «Записи «повернутись у час»» (board 427): tracked changes older than a day with
no work commit (the tree now), and the records of `wake_at.py` due in the day with how each was delivered.

`--metric no-reason-night|interrupt-over-night --from --to` prints one number — the most hours one session stood in
one night of the span «без причини» (the interrupt aside), or past the interrupt's 2 h — for the forecasts of board 427
(failures.py). Exit 0 when the report was written, 2 on a usage error, 3 when a metric's span holds no night's end.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ENGINE / ".claude/hooks"))
import cap_exit  # the AUTONOMOUS entries (board 213)
import feedback  # the owner's open complaints (board 324)
import stall_check  # the interrupt's cover and work without a commit (board 427)
import transcript_index  # the one reader of transcripts (board 320)
import wake_at  # the records «come back at a time» (boards 322, 427)
import weekly_metrics  # the week's numbers, one line (board 506)
from board_state import is_limit_notice, no_tokens, read_output
from session_watchdog import (
    REQUEST_PATH,
    is_limit,
    is_owner_limit,
    reset_of,
    text_of,
    tool_names,
    transcripts_dir,
    waits_for_owner,
)

REASONS = {
    "owner-notified": "чекає власника — сповіщено",
    "owner-unnotified": "чекає власника — не сповіщено",
    "sonko": "чекає Сонька",
    "limit": "ліміт",
    "runner-waiting-owner": "runner waiting-owner",
    "runner-missed-limit": "runner waiting-owner через ліміт",
    "no-reason": "без причини",
}
CRITIC_KINDS = ("journey-critic", "slice-planner-critic", "master-critic", "feature-critic", "mvp-critic")
MD_PATH = re.compile(r"[\w~./-]*[\w-]\.md\b")
PHASE = re.compile(r"(?i)\bphase[\s:]*(\d)")
MIN_GAP_MIN = 10.0
LOOKBACK_S = 12 * 3600       # how far before the window a turn's start is looked for
RUNNER_PROMPT = "You are working from the task board"
FORWARDING = re.compile(r"-(?:session|runner)-waits-")
SPEAKS_OF_OPERATOR = re.compile(r"(?i)сонь|оператор|operator|/requests/")
WATCH = re.compile(r"--watch[= ](?P<name>[^=\s]+)=(?P<path>\S+)")
EVENT = re.compile(r"^(?P<ts>\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (?P<event>\S+) ?(?P<rest>.*)$")
OBSERVE = re.compile(r"^[ \t>*-]*Спостерігати\s*:\s*\**\s*(?P<what>.+?)\s*$", re.MULTILINE)
Entry = dict[str, Any]


@dataclass
class Stall:
    who: str
    start: float
    end: float
    reason: str
    line: str
    detail: str = ""

    @property
    def hours(self) -> float:
        return (self.end - self.start) / 3600


@dataclass
class Request:
    name: str
    asked: float
    answered: float | None
    forwarding: bool = field(default=False)


# ------------------------------------------------------------------ time


def stamp(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, UTC).strftime("%d.%m %H:%M")


def parse_when(value: str) -> float:
    text = value.strip().replace("Z", "+00:00")
    when = datetime.fromisoformat(text)
    return (when if when.tzinfo else when.replace(tzinfo=UTC)).timestamp()


def windows(day: datetime) -> list[tuple[str, float, float]]:
    six = day.replace(hour=6, minute=0, second=0, microsecond=0, tzinfo=UTC)
    return [("Ніч", (six - timedelta(hours=12)).timestamp(), six.timestamp()),
            ("Доба", (six - timedelta(hours=24)).timestamp(), six.timestamp())]


# ------------------------------------------------------------------ the operator's requests


def project_of(name: str, projects: list[str]) -> str | None:
    """The project of `<date>-<project>-<what>`: the longest project name that follows the date."""
    rest = name[11:] if re.match(r"\d{4}-\d\d-\d\d-", name) else name
    found = [p for p in projects if rest == p or rest.startswith(p + "-")]
    return max(found, key=len) if found else None


def requests_of(folder: Path | None) -> list[Request]:
    if folder is None:
        return []
    done = folder.parent / "done"
    found: dict[str, Request] = {}
    for path in sorted(done.glob("*.request.md")) if done.is_dir() else []:
        name = path.name[: -len(".request.md")]
        answer = done / f"{name}.md"
        found[name] = Request(name, path.stat().st_mtime, answer.stat().st_mtime if answer.exists() else None)
    for path in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        name = path.name[: -len(".md")]
        if name.endswith(".request") or name.isupper() or not re.match(r"\d{4}-\d\d-\d\d-", name):
            continue
        answer = done / f"{name}.md"
        found.setdefault(name, Request(name, path.stat().st_mtime, answer.stat().st_mtime if answer.exists() else None))
    for request in found.values():
        request.forwarding = bool(FORWARDING.search(request.name))
    return sorted(found.values(), key=lambda r: r.asked)


# ------------------------------------------------------------------ TUI sessions


def is_runner_transcript(path: Path) -> bool:
    first = transcript_index.first_matching(
        path, lambda r: text_of(r) if r.get("type") == "user" and isinstance((r.get("message") or {}).get("content"), str) else None)
    return isinstance(first, str) and first.lstrip().startswith(RUNNER_PROMPT)


def tui_transcripts(project: Path, start: float) -> list[Path]:
    """The interactive transcripts written in the window, and the newest one before it (a session idle all night
    writes nothing, its file is older than the window)."""
    folder = transcripts_dir(project)
    files = sorted(folder.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True) if folder.is_dir() else []
    chosen = []
    for path in files:
        if is_runner_transcript(path):
            continue
        chosen.append(path)
        if path.stat().st_mtime < start:
            break
    return chosen


def is_activity(record: Entry) -> bool:
    kind = record.get("type")
    if kind == "assistant":
        return True
    if kind == "user":
        return not (record.get("isCompactSummary") or record.get("isMeta") or record.get("isVisibleInTranscriptOnly"))
    return kind == "queue-operation" and record.get("operation") == "enqueue"


def is_prompt(record: Entry) -> bool:
    return record.get("type") == "user" and isinstance((record.get("message") or {}).get("content"), str) \
        and not record.get("isCompactSummary") and not str(text_of(record)).lstrip().startswith("<task-notification>")


def runs_tool(record: Entry) -> bool:
    """A tool was called and its result has not come, or a result came and the model is on it: work is going."""
    content = (record.get("message") or {}).get("content")
    parts = content if isinstance(content, list) else []
    if record.get("type") == "assistant":
        return any(isinstance(p, dict) and p.get("type") == "tool_use" for p in parts)
    return record.get("type") == "user" and any(isinstance(p, dict) and p.get("type") == "tool_result" for p in parts)


def is_notification(record: Entry | None) -> bool:
    if record is None:
        return False
    text = str(record.get("content") or "") if record.get("type") == "queue-operation" else text_of(record)
    return text.lstrip().startswith("<task-notification>")


def last_line(entry: Entry) -> str:
    lines = [line.strip() for line in text_of(entry).splitlines() if line.strip()]
    return (lines[-1] if lines else "")[:200]


def named_requests(turn: list[Entry]) -> set[str]:
    names: set[str] = set()
    for entry in turn:
        content = (entry.get("message") or {}).get("content")
        texts = [text_of(entry)] + [str(p.get("input", "")) for p in content if isinstance(p, dict)] \
            if isinstance(content, list) else [text_of(entry)]
        for text in texts:
            names.update(m.group("name") for m in REQUEST_PATH.finditer(text))
    return names


def classify(project: str, before: Entry, turn: list[Entry], after: Entry | None, start: float, end: float,
             requests: list[Request], projects: list[str], reset: float | None) -> tuple[str, str, float | None, str] | None:
    """(reason, detail, until, after-detail) of a pause after `before`, or None when the pause is work. From `until`
    on (the operator answered, the limit reset) nothing held the session any more: that rest is «без причини»,
    `after-detail` says why. `reset` is when a limit notice seen earlier in the session resets, if still ahead.
    The owner comes before Сонько: a turn that asks the owner and also mentions the operator waits for the owner."""
    if is_limit(before):
        reset = reset_of(before)
        owner = "ліміт, який знімає лише власник" if is_owner_limit(before) else ""
        return "limit", owner, reset, f"ліміт скинувся о {stamp(reset)}, сесію ніхто не розбудив" if reset else ""
    mine = [r for r in requests if project_of(r.name, projects) == project]
    if waits_for_owner(before) is not None:
        if "PushNotification" in tool_names(turn):
            return "owner-notified", "PushNotification у тому самому turn-і", None, ""
        told = [r for r in mine if r.forwarding and start <= r.asked <= end]
        if told:
            return "owner-notified", f"запит Сонькові на переслання `{told[0].name}` о {stamp(told[0].asked)}", None, ""
        return "owner-unnotified", "", None, ""
    open_ = [r for r in requests if not r.forwarding and r.asked <= start + 60 and (r.answered is None or r.answered > start + 60)]
    named = named_requests(turn)
    waited = [r for r in open_ if r.name in named]   # named in the turn: whatever project the request is filed under
    if not waited and any(SPEAKS_OF_OPERATOR.search(text_of(e)) for e in turn if e.get("type") == "assistant"):
        waited = [r for r in open_ if r in mine][-1:]
    if waited:
        r = waited[-1]
        took = f"відповів {stamp(r.answered)}, за {hours((r.answered - r.asked) / 3600)} год" if r.answered else "не відповів"
        return "sonko", f"`{r.name}` (запит {stamp(r.asked)}; {took})", r.answered, \
            f"Сонько відповів о {stamp(r.answered)}, сесію ніхто не розбудив" if r.answered else ""
    if reset is not None:
        return "limit", f"чекає скидання ліміту о {stamp(reset)} (повідомлення про ліміт раніше в сесії)", reset, \
            f"ліміт скинувся о {stamp(reset)}, сесію ніхто не розбудив"
    if is_notification(after):
        return None
    return "no-reason", "", None, ""


def pending_reset(activity: list[Entry], upto: int) -> float | None:
    """The reset of the latest limit notice before `activity[upto]`, when it is still ahead of that moment."""
    at = activity[upto]["_t"]
    for entry in reversed(activity[:upto]):
        if at - entry["_t"] > LOOKBACK_S:
            return None
        if is_limit(entry):
            reset = reset_of(entry)
            return reset if reset is not None and reset > at else None
    return None


def tui_stalls(who: str, project: Path, start: float, end: float, requests: list[Request], projects: list[str],
               min_gap: float) -> list[Stall]:
    records: list[Entry] = []
    for path in tui_transcripts(project, start):
        records += [r for r in transcript_index.records_since(path, start - LOOKBACK_S) if r["_t"] <= end]
    records.sort(key=lambda r: r["_t"])
    activity = [r for r in records if is_activity(r)]
    stalls = []
    for i, before in enumerate(activity):
        after = activity[i + 1] if i + 1 < len(activity) else None
        begins, ends = max(before["_t"], start), min(after["_t"] if after else end, end)
        if ends - begins < min_gap or runs_tool(before) or before.get("type") not in ("assistant", "user"):
            continue
        if before.get("type") == "user":   # the last word is a message, not the assistant's
            said = text_of(before).strip()
            if said.startswith("[Request interrupted"):
                # board 427: the owner's interrupt says «the owner knows» only up to the cover; the rest is no-reason
                cut = max(begins, before["_t"] + stall_check.INTERRUPT_COVER_H * 3600)
                if min(cut, ends) > begins:
                    stalls.append(Stall(who, begins, min(cut, ends), "owner-notified", said[:200], "власник сам перервав turn"))
                if ends - cut >= min_gap:
                    stalls.append(Stall(who, cut, ends, "no-reason", said[:200],
                                        f"власник перервав turn о {stamp(before['_t'])}; понад "
                                        f"{stall_check.INTERRUPT_COVER_H:g} год тиші — це вже не «власник знає»"))
            elif is_prompt(before) and not is_notification(before):
                stalls.append(Stall(who, begins, ends, "no-reason", said[:200], "на повідомлення немає відповіді"))
            continue
        turn_start = max((j for j in range(i + 1) if is_prompt(activity[j])), default=0)
        turn = activity[turn_start:i + 1]
        found = classify(project.name, before, turn, after, before["_t"], ends, requests, projects, pending_reset(activity, i))
        if not found:
            continue
        reason, detail, until, rest = found
        if until is not None and until < ends:
            if until - begins >= min_gap:
                stalls.append(Stall(who, begins, until, reason, last_line(before), detail))
            reason, detail, begins = "no-reason", rest, max(begins, until)
        if ends - begins >= min_gap:
            stalls.append(Stall(who, begins, ends, reason, last_line(before), detail))
    return stalls


# ------------------------------------------------------------------ board runners


def events_of(project: Path) -> list[tuple[float, str, str]]:
    path = project / ".claude/state/board/events.log"
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    found = []
    for line in lines:
        m = EVENT.match(line)
        if m:
            found.append((parse_when(m.group("ts")), m.group("event"), m.group("rest")))
    return found


def last_attempt_is_limit(project: Path, events: list[tuple[float, str, str]], upto: int) -> str | None:
    """The limit notice of the last attempt before event `upto`, when that is what it ended with."""
    for when, event, rest in reversed(events[:upto]):
        if event == "attempt-end":
            task, _, number = rest.partition(" ")
            output = project / ".claude/state/board/logs" / f"{task}-{number.split()[0] if number else ''}.json"
            payload, text = read_output(output)
            if is_limit_notice(payload, text):
                said = str((payload or {}).get("result") or text).strip().splitlines()
                return said[0][:200] if said else "limit"
            return None
    return None


def runner_stalls(project: Path, start: float, end: float, requests: list[Request], projects: list[str]) -> list[Stall]:
    who = f"runner {project.name}"
    events = events_of(project)
    stalls: list[Stall] = []
    opened: tuple[float, str, str, str] | None = None   # (since, reason, line, detail)

    def close(at: float) -> None:
        nonlocal opened
        if opened and min(at, end) > max(opened[0], start):
            detail = opened[3]
            if opened[1] == "runner-waiting-owner":
                told = [r for r in requests if r.forwarding and project_of(r.name, projects) == project.name
                        and opened[0] <= r.asked <= at]
                detail = f"сповіщено: `{told[0].name}` о {stamp(told[0].asked)}" if told else "не сповіщено"
            stalls.append(Stall(who, max(opened[0], start), min(at, end), opened[1], opened[2], detail))
        opened = None

    for i, (when, event, rest) in enumerate(events):
        if when > end and opened is None:
            break
        if opened and (event in ("start", "attempt", "stop", "limit-wait") or opened[3] == "limit-wait"):
            close(when)
        if event == "stop":
            state = rest.partition(" ")[0]
            line = f"stop {rest}".strip()
            if state == "waiting-owner":
                notice = last_attempt_is_limit(project, events, i)
                if notice:
                    opened = (when, "runner-missed-limit", notice, "runner не впізнав ліміт і зупинився як waiting-owner")
                else:
                    opened = (when, "runner-waiting-owner", line, "")
            elif state == "waiting-limit":
                opened = (when, "limit", line, "")
            elif state == "error":
                opened = (when, "no-reason", line, "runner зупинився з помилкою")
        elif event == "limit-wait":
            opened = (when, "limit", f"limit-wait {rest}", "limit-wait")
    close(end)
    return stalls


# ------------------------------------------------------------------ the sources


def crontab_text(path: Path | None) -> str:
    if path is not None:
        return path.read_text(encoding="utf-8") if path.exists() else ""
    try:
        return subprocess.run(["crontab", "-l"], capture_output=True, text=True, check=False, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def watches(text: str, extra: list[str]) -> list[tuple[str, Path]]:
    found = [(m.group("name"), Path(m.group("path")).expanduser()) for line in text.splitlines()
             if "session_watchdog" in line and not line.lstrip().startswith("#") for m in WATCH.finditer(line)]
    for item in extra:
        name, _, path = item.partition("=")
        found.append((name, Path(path).expanduser()))
    return found


def projects_of(path: Path | None) -> list[Path]:
    if path is None or not path.exists():
        return []
    return [Path(line.strip()).expanduser() for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")]


@dataclass
class Sources:
    sessions: list[tuple[str, Path]]
    runners: list[Path]
    requests: list[Request]
    names: list[str]


def collect(src: Sources, start: float, end: float, min_gap: float) -> list[Stall]:
    stalls: list[Stall] = []
    for who, project in src.sessions:
        stalls += tui_stalls(who, project, start, end, src.requests, src.names, min_gap)
    for project in src.runners:
        stalls += runner_stalls(project, start, end, src.requests, src.names)
    return stalls


def sonko_rows(requests: list[Request], start: float, end: float) -> list[tuple[Request, float]]:
    """(request, hours of waiting inside the window) for every request the window saw unanswered."""
    rows = []
    for r in requests:
        until = min(r.answered if r.answered is not None else end, end)
        inside = until - max(r.asked, start)
        if r.asked <= end and inside > 0:
            rows.append((r, inside / 3600))
    return rows


# ------------------------------------------------------------------ fixes under observation


def git(root: Path, *args: str) -> str:
    try:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False, timeout=20).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def reason_code(text: str) -> str | None:
    bare = text.strip().strip("`*«»\"").lower()
    for code, label in sorted(REASONS.items(), key=lambda item: -len(item[1])):   # the longest label first
        if bare.startswith(label.lower()) or bare.split()[:1] == [code]:
            return code
    return None


def observed(roots: list[Path], now: float) -> list[tuple[str, str, float | None, str]]:
    """(task, reason code, release time or None, release name or why there is none) of every report of the last
    seven days that names a reason to observe."""
    found = []
    for root in roots:
        for report in sorted((root / "tasks/done").glob("*/report.md")):
            if now - report.stat().st_mtime > 7 * 86400:
                continue
            m = OBSERVE.search(report.read_text(encoding="utf-8", errors="replace"))
            code = reason_code(m.group("what")) if m else None
            if not m:
                continue
            commit = git(root, "log", "-1", "--format=%H", "--", str(report.relative_to(root)))
            tags = [t for t in git(root, "tag", "--contains", commit, "--sort=creatordate").splitlines() if t.startswith("v")] \
                if commit else []
            released = float(git(root, "log", "-1", "--format=%ct", tags[0]) or 0) if tags else None
            label = f"{root.name}/{report.parent.name}"
            found.append((label, code or f"?{m.group('what')}", released or None, tags[0] if tags else
                          ("ще не в релізі" if commit else "звіт не закомічено")))
    return found


def night_before(epoch: float) -> tuple[float, float]:
    """The last night window (18:00 → 06:00 UTC) that ended before `epoch`."""
    at = datetime.fromtimestamp(epoch, UTC)
    six = at.replace(hour=6, minute=0, second=0, microsecond=0)
    if six.timestamp() > epoch:
        six -= timedelta(days=1)
    return (six - timedelta(hours=12)).timestamp(), six.timestamp()


# ------------------------------------------------------------------ critics' rounds (board 212)


def first_record(path: Path) -> Entry | None:
    try:
        with path.open("rb") as handle:
            line = handle.readline()
        record = json.loads(line)
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) else None


def draft_of(prompt: str, project: Path) -> str:
    found = MD_PATH.findall(prompt)
    if not found:
        return "без шляху"
    path = found[0].removeprefix(str(project.resolve()) + "/")
    phase = PHASE.search(prompt)
    return f"{path} phase {phase.group(1)}" if phase else path


def critic_rounds(project: Path, start: float, end: float) -> dict[str, dict[str, int]]:
    """{kind: {draft: rounds}} of the critic subagents that started in the window."""
    found: dict[str, dict[str, int]] = {}
    folder = transcripts_dir(project)
    for meta in folder.glob("*/subagents/agent-*.meta.json") if folder.is_dir() else []:
        try:
            if meta.stat().st_mtime < start:
                continue
            kind = json.loads(meta.read_text(encoding="utf-8")).get("agentType")
        except (OSError, ValueError):
            continue
        if kind not in CRITIC_KINDS:
            continue
        record = first_record(meta.with_name(meta.name.removesuffix(".meta.json") + ".jsonl"))
        if record is None:
            continue
        try:
            at = parse_when(str(record.get("timestamp", "")))
        except ValueError:
            continue
        if not start <= at < end:
            continue
        prompt = text_of(record)
        drafts = found.setdefault(kind, {})
        key = draft_of(prompt, project)
        drafts[key] = drafts.get(key, 0) + 1
    return found


def number(value: float) -> str:
    return f"{value:g}".replace(".", ",")


def critics_section(roots: list[Path], start: float, end: float) -> list[str]:
    out = [f"## Критики: {stamp(start)} → {stamp(end)} UTC", ""]
    rows = []
    for root in roots:
        for kind, drafts in sorted(critic_rounds(root, start, end).items()):
            counts = sorted(drafts.values())
            rows.append(f"| {root.name} | {kind} | {len(counts)} | {sum(counts)} | {number(statistics.median(counts))} "
                        f"| {max(counts)} |")
    if not rows:
        return out + ["Жодного круга критика за цей час.", ""]
    out += ["| Проєкт | Критик | Чернеток | Кругів | Медіана кругів на чернетку | Максимум |", "|---|---|---|---|---|---|",
            *rows, "", ("База листопада 2026: journey-critic — медіана 14,5, максимум 63; slice-planner-critic — медіана 2, "
                        "максимум 15. Фікс задачі 212 робочий, коли медіана journey-critic ≤ 3."), ""]
    return out


def short(text: str, limit: int = 220) -> str:
    text = " ".join(text.replace("|", "/").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def decided_section(roots: list[Path], start: float, end: float) -> list[str]:
    out = [f"## Вирішено без власника: {stamp(start)} → {stamp(end)} UTC", ""]
    found = sorted(((e["when"], root.name, e) for root in roots
                    for e in cap_exit.entries_between(root / cap_exit.ESCALATIONS, start, end)), key=lambda t: t[:2])
    rows = []
    for when, name, e in found:
        f = cap_exit.summary(e)
        rows.append(f"| {name} | {when} | `{short(e['title'], 80)}` — {short(f['decision'])} | {short(f['cost'], 140)} "
                    f"| {short(f['rollback'], 140)} |")
    if not rows:
        return out + ["Жодного запису AUTONOMOUS за цей час.", ""]
    return out + [("Записи AUTONOMOUS у `.engine/overseer/escalations.md` — що агент вирішив сам (задача 213). Відкотити "
                   "можна кожне: як — в останній колонці."), "",
                  "| Проєкт | Коли | Що вирішено | Cost to reverse | Як відкотити |", "|---|---|---|---|---|", *rows, ""]


def tokenless(output: Path) -> bool:
    """The attempt in `output` got not one token: no output at all, or an error with `usage` all zero (board 424)."""
    payload, text = read_output(output)
    return (payload is None and not text.strip()) or no_tokens(payload)


def tokenless_parks(project: Path, start: float, end: float) -> list[tuple[float, str]]:
    """(when, task) of every `task-parked <task> no-commit` in [start, end) whose last three counted attempts got not one
    token (board 424): no output at all (claude was never started, board 419), or an error with `usage` all zero — a
    lost login (424), a limit notice the runner did not read (417). A session that worked and then met the limit used
    tokens and is not one of them (ThinkHow 315, attempt 3: 331 s). The November base: 11 such cards (tasks/done/424-no-token-failure-is-not-an-attempt/report.md)."""
    events = events_of(project)
    logs = project / ".claude/state/board/logs"
    found = []
    for i, (when, event, rest) in enumerate(events):
        task, _, why = rest.partition(" ")
        if event != "task-parked" or why.split()[:1] != ["no-commit"] or not start <= when < end:
            continue
        counted = [r.split()[1] for _, e, r in events[:i] if e == "attempt-end" and r.split()[:1] == [task]
                   and r.split()[-1] == "commit=no" and len(r.split()) > 1][-3:]
        if counted and all(tokenless(logs / f"{task}-{n}.json") for n in counted):
            found.append((when, task))
    return found


def tokenless_section(roots: list[Path], now: float) -> list[str]:
    start = now - 7 * 86400
    out = [f"## Картки, запарковані без жодного токена: {stamp(start)} → {stamp(now)} UTC", ""]
    rows = [(when, root.name, task) for root in roots for when, task in tokenless_parks(root, start, now)]
    out.append(f"Карток `no-commit`, чиї три зараховані спроби не отримали жодного токена (задача 424): {len(rows)}. "
               "Має бути 0: така спроба — не спроба задачі.")
    out += [f"- {name}: {task}, {stamp(when)}" for when, name, task in sorted(rows)]
    return out + [""]


# ------------------------------------------------------------------ the report


def hours(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


def section(title: str, start: float, end: float, stalls: list[Stall], src: Sources) -> list[str]:
    out = [f"## {title}: {stamp(start)} → {stamp(end)} UTC", ""]
    total = sum(s.hours for s in stalls)
    out.append(f"**Разом простою: {hours(total)} год** (сума по всіх сесіях і runner-ах).")
    out.append("")
    whos = [w for w, _ in src.sessions] + [f"runner {p.name}" for p in src.runners]
    out += ["| Хто | " + " | ".join(REASONS.values()) + " | Разом |", "|---" * (len(REASONS) + 2) + "|"]
    for who in whos:
        mine = [s for s in stalls if s.who == who]
        cells = [hours(sum(s.hours for s in mine if s.reason == code)) if any(s.reason == code for s in mine) else "—"
                 for code in REASONS]
        out.append(f"| {who} | " + " | ".join(cells) + f" | {hours(sum(s.hours for s in mine))} |")
    out.append("")
    if stalls:
        out += ["Проміжки (від 10 хв):", ""]
        for s in sorted(stalls, key=lambda s: (s.who, s.start)):
            detail = f" — {s.detail}" if s.detail else ""
            out.append(f"- {s.who}: {stamp(s.start)} → {stamp(s.end)}, {hours(s.hours)} год, **{REASONS[s.reason]}**{detail}. "
                       f"Останній рядок: «{s.line}»")
        out.append("")
    rows = sonko_rows(src.requests, start, end)
    slow = [(r, h) for r, h in rows if h * 60 >= MIN_GAP_MIN]
    out.append(f"Сонько: запитів у вікні {len(rows)}, із них чекали відповіді понад 10 хв — {len(slow)}, "
               f"разом {hours(sum(h for _, h in slow))} год.")
    for r, h in slow:
        took = f"відповів {stamp(r.answered)} (за {hours((r.answered - r.asked) / 3600)} год)" if r.answered else "відповіді немає"
        out.append(f"- `{r.name}`: запит {stamp(r.asked)}, {took}; у вікні {hours(h)} год")
    out.append("")
    return out


def week_line(roots: list[Path], now: float) -> str:
    """The week's numbers of every project in one line (board 506); a failure there never costs the idle report."""
    try:
        return weekly_metrics.morning_line(roots, now)
    except (OSError, ValueError, KeyError, TypeError) as error:  # the line is an extra; the report must still be written
        return f"Цифри тижня: не пораховано ({type(error).__name__}: {error})."


PING_START = "Сторож: ти мовчиш"


def pings(src: Sources, start: float, end: float) -> list[tuple[str, float, float | None]]:
    """(session, when, dollars of the call that answered it or None) of every ping of board 427 in the window — typed
    into the pane or resumed by the operator, it lands in the conversation as a user message."""
    prices = weekly_metrics.load_prices()
    found = []
    watched = {project.resolve() for _, project in src.sessions}
    for who, project in [*src.sessions, *[(p.name, p) for p in src.runners if p.resolve() not in watched]]:
        records: list[Entry] = []
        for path in tui_transcripts(project, start):
            records += [r for r in transcript_index.records_since(path, start) if start <= r["_t"] <= end + 3600]
        records.sort(key=lambda r: r["_t"])
        for i, record in enumerate(records):
            if record["_t"] > end or record.get("type") != "user" or not text_of(record).lstrip().startswith(PING_START):
                continue
            answer = next((r for r in records[i + 1:] if r.get("type") == "assistant"
                           and isinstance((r.get("message") or {}).get("usage"), dict)), None)
            cost = None
            if answer is not None:
                message = answer.get("message") or {}
                cost = weekly_metrics.message_cost(str(message.get("model")), message["usage"], prices)
            found.append((who, record["_t"], cost))
    return found


def pings_section(src: Sources, start: float, end: float) -> list[str]:
    out = [f"## Пінги сторожа: {stamp(start)} → {stamp(end)} UTC", ""]
    found = pings(src, start, end)
    priced = [c for _, _, c in found if c is not None]
    out.append(f"Пінгів «ти мовчиш» (задача 427): {len(found)}; перший виклик моделі у відповідь коштував разом "
               f"${sum(priced):.2f}" + (f" (без ціни: {len(found) - len(priced)})" if len(priced) < len(found) else "") + ".")
    out += [f"- {who}: {stamp(when)}" + (f", ${cost:.2f}" if cost is not None else ", ціна невідома")
            for who, when, cost in sorted(found, key=lambda f: f[1])]
    return out + [""]


def uncommitted_section(roots: list[Path], now: float) -> list[str]:
    """Board 427 item 5: tracked changes older than a day with no commit and no live attempt — as the tree is now."""
    out = ["## Робота без commit-а понад добу", ""]
    rows = []
    for root in roots:
        found = stall_check.uncommitted(root, now, stall_check.events(root, now))
        if found:
            rows.append(f"- {root.name}: робота без commit-а: {found[0]} файлів, найстаріша {stamp(found[1])} "
                        f"({hours((now - found[1]) / 3600)} год тому)")
    return out + (rows or ["Немає: у жодному проєкті зміни відстежуваних файлів не лежать понад добу без commit-а."]) + [""]


def wake_section(roots: list[Path], start: float, end: float) -> list[str]:
    """Board 427 item 3: the records «come back at a time» whose time fell in the window, and how they were delivered."""
    out = [f"## Записи «повернутись у час»: {stamp(start)} → {stamp(end)} UTC", ""]
    rows = []
    for root in roots:
        for record in wake_at.load(root):
            when = wake_at.parse_when(str(record.get("at", "")))
            if when is None or not start <= when.timestamp() < end:
                continue
            how = (f"доставлено {record['done']} ({record.get('via') or 'як — не записано'})" if record.get("done")
                   else "**не доставлено**")
            rows.append(f"- {root.name}: `{record['id']}` на {stamp(when.timestamp())} — «{short(str(record.get('text', '')), 120)}»: {how}")
    return out + (rows or ["Жодного запису на цей час."]) + [""]


def complaints_section(roots: list[Path], now: float) -> list[str]:
    """Board 324: every open complaint of the owner, its age in hours from the owner's words, the repeats of a class;
    one over 48 h is marked ⚠ — the morning report is the notice the operator sends the owner."""
    out = ["## Скарги власника", ""]
    rows = []
    for root in roots:
        try:
            lines = feedback.status_lines(root, datetime.fromtimestamp(now, UTC))
        except (OSError, ValueError):
            continue
        rows += [f"- {root.name}: {line}" for line in lines]
    overdue = sum("⚠" in row for row in rows)
    head = [f"**⚠ {overdue} скарг(и) відкриті понад {feedback.OVERDUE_HOURS} год.**", ""] if overdue else []
    return out + head + (rows or ["Відкритих скарг немає."]) + [""]


def render(day: datetime, src: Sources, now: float, min_gap: float, roots: list[Path], span: tuple[float, float] | None) -> str:
    out = [f"# Простої {day:%Y-%m-%d}", "",
           f"Згенеровано {stamp(now)} UTC скриптом `.claude/unattended/idle_report.py` (задача 505). Сесії: "
           + (", ".join(f"{w} ({p})" for w, p in src.sessions) or "—") + ". Runner-и: "
           + (", ".join(p.name for p in src.runners) or "—") + ".", ""]
    out += [week_line(roots, now), ""]
    spans = [("Вікно", span[0], span[1])] if span else windows(day)
    night: list[Stall] = []
    for index, (title, start, end) in enumerate(spans):
        stalls = collect(src, start, min(end, now), min_gap)
        night = stalls if index == 0 else night   # the first window is the night the fixes are judged by
        out += section(title, start, min(end, now), stalls, src)
    out += critics_section(roots, spans[-1][1], min(spans[-1][2], now))
    out += decided_section(roots, spans[-1][1], min(spans[-1][2], now))
    out += tokenless_section(roots, now)
    out += pings_section(src, spans[-1][1], min(spans[-1][2], now))
    out += complaints_section(roots, now)
    out += uncommitted_section(roots, now)
    out += wake_section(roots, spans[-1][1], min(spans[-1][2], now))
    out += ["## Фікси на спостереженні", ""]
    watched = observed(roots, now)
    if not watched:
        out += ["Немає: жоден звіт задачі за 7 днів не має рядка `Спостерігати:`.", ""]
    for task, code, released, tag in watched:
        if code.startswith("?"):
            out.append(f"- {task}: причину «{code[1:]}» не впізнано (коди: {', '.join(REASONS)}).")
            continue
        after = sum(s.hours for s in night if s.reason == code)
        if released is None:
            out.append(f"- {task} — «{REASONS[code]}»: {tag}; цієї ночі {hours(after)} год.")
            continue
        b0, b1 = night_before(released)
        before = sum(s.hours for s in collect(src, b0, b1, min_gap) if s.reason == code)
        verdict = "впала — фікс працює" if after < before else "не впала — фікс не працює"
        out.append(f"- {task} — «{REASONS[code]}», реліз {tag} ({stamp(released)}): ніч до релізу ({stamp(b0)} → {stamp(b1)}) "
                   f"{hours(before)} год, цієї ночі {hours(after)} год — {verdict}.")
    out.append("")
    return "\n".join(out)


METRICS = {
    "no-reason-night": "the most hours «без причини» one session or runner stood in one night (the owner's interrupt aside)",
    "interrupt-over-night": "the most hours one session stood in one night past the cover of the owner's interrupt",
}


def metric(name: str, src: Sources, start: float, end: float, min_gap: float) -> float | None:
    """Board 427: one number over the nights (18:00 → 06:00 UTC) that end inside (start, end]; None — no such night."""
    six = datetime.fromtimestamp(start, UTC).replace(hour=6, minute=0, second=0, microsecond=0)
    best: float | None = None
    while six.timestamp() <= end:
        if six.timestamp() > start:
            hours_of: dict[str, float] = {}
            for s in collect(src, six.timestamp() - 12 * 3600, six.timestamp(), min_gap):
                over = s.detail.startswith("власник перервав turn")
                if s.reason == "no-reason" and over == (name == "interrupt-over-night"):
                    hours_of[s.who] = hours_of.get(s.who, 0.0) + s.hours
            best = max(best or 0.0, max(hours_of.values(), default=0.0))
        six += timedelta(days=1)
    return best


def parse_args(argv: list[str]) -> argparse.Namespace:
    home = Path.home()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--date", help="the morning of the report, YYYY-MM-DD (default: today, UTC)")
    parser.add_argument("--from", dest="since", help="one window instead of the two: its start (ISO, UTC)")
    parser.add_argument("--to", dest="until", help="its end (ISO, UTC)")
    parser.add_argument("--now", type=float, help="the current time, epoch seconds (tests)")
    parser.add_argument("--watch", action="append", default=[], metavar="NAME=PROJECT", help="a TUI session besides the crontab's")
    parser.add_argument("--crontab", type=Path, help="read the watchdog's line from this file, not `crontab -l`")
    parser.add_argument("--projects", type=Path, default=home / ".config/claude-engine/projects.txt")
    parser.add_argument("--engine", type=Path, default=ENGINE, help="the engine's checkout (its session and runner)")
    parser.add_argument("--operator-dir", type=Path, default=home / "sonko/requests")
    parser.add_argument("--min-gap-min", type=float, default=MIN_GAP_MIN)
    parser.add_argument("--out", type=Path, help="default: ~/engine-ops/idle/<date>.md")
    parser.add_argument("--print", action="store_true", help="print the report instead of writing it")
    parser.add_argument("--metric", choices=sorted(METRICS),
                        help="print one number for the nights of --from/--to (board 427's forecasts, failures.py)")
    args = parser.parse_args(argv)
    if bool(args.since) != bool(args.until):
        parser.error("--from and --to go together")
    if args.metric and not args.since:
        parser.error("--metric needs --from and --to")
    return args


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    now = args.now if args.now is not None else time.time()
    try:
        day = datetime.strptime(args.date, "%Y-%m-%d").replace(tzinfo=UTC) if args.date \
            else datetime.fromtimestamp(now, UTC)
        span = (parse_when(args.since), parse_when(args.until)) if args.since else None
    except ValueError as error:
        print(f"idle_report: {error}", file=sys.stderr)
        return 2
    engine = args.engine.resolve()
    runners = list(dict.fromkeys([*projects_of(args.projects), engine]))
    sessions, seen = [], set()
    for who, path in [*watches(crontab_text(args.crontab), args.watch), ("engine", engine)]:
        if path.resolve() not in seen:  # board 427: one conversation under two names is one row and one count of hours
            seen.add(path.resolve())
            sessions.append((who, path))
    names = sorted({p.name for p in runners} | {p.name for _, p in sessions} | {"engine"}, key=len, reverse=True)
    src = Sources(sessions, runners, requests_of(args.operator_dir), names)
    if args.metric and span is not None:
        value = metric(args.metric, src, span[0], min(span[1], now), args.min_gap_min * 60)
        if value is None:
            print(f"{METRICS[args.metric]}: —")
            return 3
        print(f"{METRICS[args.metric]}: {value:.1f}")
        return 0
    text = render(day, src, now, args.min_gap_min * 60, runners, span)
    if args.print:
        print(text)
        return 0
    out = args.out or Path.home() / "engine-ops/idle" / f"{day:%Y-%m-%d}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"idle_report: wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
