#!/usr/bin/env python3
"""One check of life that does not care about the reason: there is work that can move, and nobody moves it (board 423).

Called by session_watchdog.py once per run, after the named reasons (604–607). For the engine and every project of
--projects it asks two things at the time `now` (the run's time, or `--now` for a replay):

- **Is there work that can move?** A task in tasks/doing/ that is not the owner's attended one; a card the runner
  parked in tasks/blocked/ without the session ever working (`task-blocked <task> cost=0.0000` after
  `task-parked … no-commit` — the launch failure of 2026-11-29, before board 419 stopped parking it); a task
  `board.py next` would start; a conversation whose last word is an API error (the limit notice after its reset, too)
  — it stopped in the middle, not by itself. The tasks are read from git at the last commit not later than `now`, so a
  replay sees the board as it was. Board 427: the conversation's silence of any kind is such work too (`silent_work`,
  which folds the API-error stop in): one ping per silence, «Сторож: ти мовчиш N хв…», when there is no board work or
  it is covered; no ping where nobody is to answer (the limit, an open request to the operator, a word that waits for
  the owner, the owner's interrupt, a session the runner started).
- **When did it last move?** A commit that is not the runner's bookkeeping (`board:`, `journal`); a line of the
  runner's events.log that is not the end of a failed attempt or what follows it (the attempt line of a failed
  attempt, a park, a stop, a push, a bookkeeping commit); a new entry in any transcript of the project, subagents'
  included, other than a line the watchdog typed. A process, a tmux session or a card in doing/ is not movement —
  but an open attempt's processes using the CPU are (board 426, live runs only: `live_attempt`); a request for an open
  attempt whose runner is alive asks for the state and never restarts it.

Silent while a named reason covers the stall (the session's limit before its reset, the owner-only limit, the
runner's limit-wait and outage-wait (board 424), a runner waiting-owner the watchdog already told the owner of, an open request to the operator
before its deadline): the quiet is counted from the end of the cover. Past --stall-after-min (30) of quiet, the
reaction goes up in rungs, once each per stall (the state key `stall:<project>`, the work's own key):

  (a) a wake typed into the project's watched session, when its pane takes keys;
  (b) when it does not (a `claude remote-control` bridge, no session, text lies in the input box), or --stall-wake-min
      (10) after (a) with no movement: a request to the operator with the exact restart command and a `Дедлайн:` line;
  (c) --stall-owner-min (30) after (b) with no movement: one line to the owner through the operator (the 605 path):
      what stands, how long, what was tried.

Other work (a new key) is a new stall and a new count; the same stall is said no more. Movement after a rung only
puts the next rung off: the quiet must again last its step. WHY: 2026-11-29 the engine's runner stood 4.1 h with
`claude` missing from its PATH and the mamamemory bridge 4.5 h after its limit reset, and none of the named reasons
fired (tasks/done/423-work-can-move-nobody-moves-it/report.md).

Board 427, after the rungs, per project: the owner's interrupt silent past INTERRUPT_COVER_H (2 h) → one line to the owner
(the 605 path), the session not woken; tracked changes older than a day with no work commit and no live attempt → the
idle conversation woken once (live only); a record of `wake_at.py` whose time came → said into the conversation once and
marked delivered, through the operator when the pane takes no keys or the session did not answer in --stall-wake-min.
WHY: the morning report showed 12 h «без причини» a night that none of the named endings caught, 94 h of an interrupt
counted as «власник знає», 43 files 11 days without a commit (tasks/done/427-watchdog-acts-on-idle-without-reason/).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import session_watchdog as sw  # the one reading of transcripts, of the limit and of the typing

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hooks"))
import design_stage as ds  # board 218: the design's next step on record, one reading of it
import slice_queue  # board 314: the DAG's slices that can start

STALL_AFTER_MIN = 30.0
WAKE_STEP_MIN = 10.0
OWNER_STEP_MIN = 30.0
ENGINE = Path(__file__).resolve().parents[2]
BOOKKEEPING = re.compile(r"^(?:board:|journal\b)")
EVENT = re.compile(r"^(?P<at>\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (?P<kind>\S+)(?: (?P<task>\S+))?(?P<rest>.*)$")
# events.log lines that are not movement: what a failed attempt leaves behind (the attempt itself is judged by its end)
NOT_MOVEMENT = {"attempt-end", "attempt", "task-parked", "task-blocked", "stop", "stop-requested", "pushed", "push-failed",
                "commit", "dirty-tree", "dirty-tree-cleaned", "dirty-tree-left", "limit-wait", "outage-wait", "outage-over", "anomaly", "wip-pushed",
                "fetch-failed", "lock-reclaimed", "killed", "minimum-missing", "foreign-kept", "protected-leftover"}
WATCHDOG_LINES = (sw.ASK_WAKE_START, sw.MESSAGE, "Оператор відповів: ", "Сонько не відповів на ", "runner чекає відповіді",
                  "runner ", "Сторож: ")
STALL_WAKE = ("Сторож: у {project} є робота, яку можна рухати ({what}), а руху немає {minutes} хв (останній рух: {last}). "
              "З'ясуй причину й зрушити її сам; якщо потрібен перезапуск runner-а чи сесії — запит Сонькові з точною "
              "командою і рядком Дедлайн:. Це технічне: власника не питай.")
TRANSCRIPT_AGE_HOURS = 24.0
HEAD_BYTES = 4096
# Board 427: the conversation's silence is the general reason. One ping per silence, in the owner's words (2026-12-02):
# «раз в півгодини зайшов, подивився, що робиться. Як нічого не робиться, ну то пінганув». The watchdog does not guess
# the cause from the text: the session decides what comes next.
PING = ("Сторож: ти мовчиш {minutes} хв. Є робота, яку можеш рухати, — роби її зараз. Немає — одним рядком назви, "
        "чого чекаєш і хто про це знає.")
RESUME = "Продовжуй"       # what a conversation stopped on an API error is resumed with (board 423)
WORK_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}  # a reply to the ping with these (or a commit) is new work
RUNNER_PROMPT = "You are working from the task board"  # a session the runner started: 423 watches it, not the ping
INTERRUPTED = "[Request interrupted"
INTERRUPT_COVER_H = 2.0    # an owner's interrupt covers the silence this long (board 427: 44 of 45 November interrupts
                           # were followed by the next entry within 2 h; the 45th is upwork's 28.11, 94 h)
UNCOMMITTED_H = 24.0       # tracked changes older than this, with no commit and no live attempt since: said (board 427)
NOT_WORK_COMMIT = re.compile(r"^(?:board:|journal\b|engine: update\b)")
INTERRUPT_LINE = ("{project}: розмову перервано {when}, відтоді тиша {hours} год; останній рядок сесії до того: «{line}»; "
                  "у дереві {files} файлів без commit-а")
UNCOMMITTED_WAKE = ("Сторож: у дереві {files} файлів без commit-а, найстаріша зміна {oldest}. Заверши commit через "
                    "`.claude/unattended/commit_checkpoint.sh` або одним рядком назви, чому ні. Чужих файлів не чіпай.")
DESIGN_WAKE = ("Сторож: у {project} дошка порожня, а дизайн не закінчено — {what}. Берись за цей етап зараз "
               "(`python3 .claude/hooks/design_stage.py next`); коли його запечатано — `design_stage.py close`.")
WAKE_RECORD = "Сторож: настав час запису {id} ({at}), який ти лишила собі: {text}"
# Board 426: an open attempt whose processes use the CPU is movement. The session's own `claude` is left out — idle, it
# still burns ~0.1–0.6 s a minute (measured on this server's idle sessions); a waiter loop (`until …; sleep 30`) burns
# ~0.03 s a minute. A command at work — an audit's `claude -p` children, a test run — burns far more.
PROC = Path("/proc")
LIVE_SECONDS = 600.0      # `now` this close to the clock: a live run, /proc tells the truth; further — a replay
MIN_CPU_PER_MIN = 0.2     # CPU seconds per minute of the attempt's processes that count as work


@dataclass
class Work:
    key: str          # the same key — the same stall
    kind: str         # doing | parked | next | design (board 218) | silent (the conversation, board 427)
    what: str         # one line for people
    cover: float      # until when a named reason covers it (0 — nothing)
    cover_why: str = ""
    session: str = ""  # the conversation's id (kind session)
    attempt: str = ""  # «<task> <n>» — an attempt the runner began and did not end (kind doing)
    procs: dict[int, tuple[float, str]] | None = None  # live: the attempt's processes, pid → (CPU s, command); None — unknown
    prompt: str = ""   # kind silent: what the conversation is resumed with (rung b)
    last: str = ""     # kind silent: the uuid of the conversation's last word


def utc(epoch: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


def at(value: str) -> float | None:
    stamp = sw.parse_stamp(value.replace("Z", "+00:00"))
    return stamp.timestamp() if stamp else None


# --- the runner's events -----------------------------------------------------------------------------------------

def events(project: Path, now: float) -> list[tuple[float, str, str, str]]:
    """(time, kind, task, rest) of the project's events.log up to `now`."""
    try:
        lines = (project / ".claude/state/board/events.log").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        found = EVENT.match(line)
        if found is None:
            continue
        when = at(found["at"])
        if when is not None and when <= now:
            out.append((when, found["kind"], found["task"] or "", found["rest"].strip()))
    return out


def failed_end(rest: str) -> bool:
    return "commit=yes" not in rest.split()


def event_movement(log: list[tuple[float, str, str, str]]) -> float:
    """The newest line that is movement: anything but a failed attempt and what follows it; an attempt counts when it
    ended with a commit or has not ended yet."""
    best = 0.0
    for i, (when, kind, task, rest) in enumerate(log):
        if kind == "attempt-end":
            if not failed_end(rest):
                best = max(best, when)
            continue
        if kind == "attempt":
            end = next((r for _, k, t, r in log[i + 1:] if k == "attempt-end" and t == task), None)
            if end is None or not failed_end(end):
                best = max(best, when)
            continue
        if kind not in NOT_MOVEMENT:
            best = max(best, when)
    return best


def runner_cover(log: list[tuple[float, str, str, str]], now: float) -> tuple[float, str]:
    """The runner's limit-wait or outage-wait still running at `now`: (its end, why). Board 424: the tries between the
    waits of an outage — an `attempt` and its end noted `auth` or `outage` — do not end the cover."""
    in_outage = False
    for when, kind, task, rest in reversed(log):
        if kind in ("limit-wait", "outage-wait"):
            until = re.search(r"until=(\S+)", rest)
            end = at(until.group(1)) if until else None
            name = "runner чекає, поки мине збій без токенів" if kind == "outage-wait" else "runner limit-wait"
            return (end + sw.MARGIN_SECONDS, f"{name} до {utc(end)}") if end else (0.0, "")
        if kind == "attempt-end" and rest.split()[-1:] in (["auth"], ["outage"]):
            in_outage = True
            continue
        if kind == "attempt" and (in_outage or log[-1][1] == "attempt"):
            continue
        if kind in ("attempt", "start", "stop", "attempt-end"):
            return 0.0, ""
    return 0.0, ""


def runner_stop(log: list[tuple[float, str, str, str]]) -> tuple[float, str] | None:
    """(time, state) of the runner's last stop when no start came after it."""
    for when, kind, state, _rest in reversed(log):
        if kind == "start":
            return None
        if kind == "stop":
            return when, state  # «stop waiting-owner owner -»: the state is the line's second word
    return None


def launch_parked(log: list[tuple[float, str, str, str]], blocked: set[str]) -> list[str]:
    """The cards of blocked/ the runner parked without the session ever working: no-commit, cost 0."""
    parked: dict[str, bool] = {}
    for _when, kind, task, rest in log:
        if kind == "task-parked":
            parked[task] = "no-commit" in rest
        elif kind == "task-blocked" and task in parked:
            parked[task] = parked[task] and bool(re.search(r"\bcost=0(?:\.0+)?\b", rest))
        elif kind in ("attempt",) and task in parked:
            parked.pop(task)
    return sorted(t for t, cheap in parked.items() if cheap and t in blocked)


# --- the open attempt and its processes (board 426) ----------------------------------------------------------------

def wall_clock() -> float:
    return time.time()


def open_attempt(log: list[tuple[float, str, str, str]]) -> tuple[str, str] | None:
    """(task, n) of the attempt the runner began and has not ended; a stop or a new start after it ends it too."""
    for _when, kind, task, rest in reversed(log):
        if kind == "attempt":
            return task, (rest.split() or ["?"])[0]
        if kind in ("attempt-end", "stop", "start"):
            return None
    return None


def runner_pid(log: list[tuple[float, str, str, str]]) -> int | None:
    for _when, kind, task, rest in reversed(log):
        if kind == "start":
            found = re.search(r"\bpid=(\d+)", f"{task} {rest}")
            return int(found.group(1)) if found else None
    return None


def proc_table() -> dict[int, tuple[int, float, list[str], str]]:
    """pid → (ppid, CPU seconds with reaped children, argv, CLAUDE_PID of its environment) of every readable process."""
    tick = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
    out: dict[int, tuple[int, float, list[str], str]] = {}
    for folder in PROC.iterdir() if PROC.is_dir() else []:
        if not folder.name.isdigit():
            continue
        try:
            stat = (folder / "stat").read_text(encoding="utf-8", errors="replace")
            fields = stat[stat.rfind(")") + 2:].split()
            cpu = sum(int(fields[i]) for i in (11, 12, 13, 14)) / tick  # utime stime cutime cstime
            argv = [a.decode("utf-8", "replace") for a in (folder / "cmdline").read_bytes().split(b"\0") if a]
        except (OSError, ValueError, IndexError):
            continue
        try:
            env = (folder / "environ").read_bytes()
            found = re.search(rb"(?:^|\0)CLAUDE_PID=(\d+)", env)
            claude = found.group(1).decode() if found else ""
        except OSError:
            claude = ""
        out[int(folder.name)] = (int(fields[1]), cpu, argv, claude)
    return out


def is_claude(argv: list[str]) -> bool:
    return bool(argv) and Path(argv[0]).name in ("claude", "claude.exe")


def attempt_processes(table: dict[int, tuple[int, float, list[str], str]], runner: int) -> dict[int, tuple[float, str]]:
    """The attempt's processes under the runner, its own `claude` session left out: the runner's descendants, and what a
    session's command started detached (`nohup … &`, adopted by init) — it keeps the session's CLAUDE_PID."""
    children: dict[int, list[int]] = {}
    for pid, (ppid, _cpu, _argv, _env) in table.items():
        children.setdefault(ppid, []).append(pid)

    def below(roots: list[int]) -> set[int]:
        seen: set[int] = set()
        stack = [c for r in roots for c in children.get(r, [])]
        while stack:
            pid = stack.pop()
            if pid not in seen:
                seen.add(pid)
                stack.extend(children.get(pid, []))
        return seen

    tree = below([runner])
    sessions, stack = set(), list(children.get(runner, []))
    while stack:  # the first `claude` on each path down from the runner is a session; what is under it is its work
        pid = stack.pop()
        if is_claude(table[pid][2]):
            sessions.add(pid)
        else:
            stack.extend(children.get(pid, []))
    ids = {str(pid) for pid in sessions}
    adopted = {pid for pid, (_p, _c, _a, env) in table.items() if env in ids and pid not in tree and pid != runner}
    members = (tree | adopted | below(sorted(adopted))) - sessions
    return {pid: (table[pid][1], " ".join(table[pid][2])[:160]) for pid in members if pid in table}


def live_attempt(project: Path, log: list[tuple[float, str, str, str]], now: float,
                 state: dict[str, Any]) -> tuple[float, dict[int, tuple[float, str]] | None, bool]:
    """(the last time the open attempt's processes worked, those processes, the runner is gone). Live only: a replay
    cannot see /proc — (0, None, False). The runner gone — (0, None, True). The CPU is compared with the previous run's sample in the state
    (`alive:<project>`); the first sample of an attempt proves nothing."""
    key = f"alive:{project.resolve()}"
    attempt, pid = open_attempt(log), runner_pid(log)
    if abs(wall_clock() - now) > LIVE_SECONDS or attempt is None:
        if attempt is None:
            state.pop(key, None)
        return 0.0, None, False
    if pid is None or not (PROC / str(pid)).is_dir():
        state.pop(key, None)
        return 0.0, None, True
    procs = attempt_processes(proc_table(), pid)
    tag = f"{attempt[0]} {attempt[1]} pid={pid}"
    before = state.get(key) if isinstance(state.get(key), dict) else None
    moved = 0.0
    if before and before.get("attempt") == tag:
        then = at(str(before.get("at", ""))) or now
        grown = sum(max(0.0, cpu - float(before.get("cpu", {}).get(str(p), 0.0))) for p, (cpu, _c) in procs.items())
        if then < now and grown / ((now - then) / 60) >= MIN_CPU_PER_MIN:
            moved = now
        else:
            moved = at(str(before.get("moved", ""))) or 0.0
    state[key] = {"attempt": tag, "at": utc(now), "moved": utc(moved) if moved else "",
                  "cpu": {str(p): round(cpu, 2) for p, (cpu, _c) in procs.items()}}
    return moved, procs, False


# --- the board in git ------------------------------------------------------------------------------------------

def git(project: Path, *args: str) -> str:
    try:
        done = subprocess.run(["git", "-C", str(project), *args], capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout if done.returncode == 0 else ""


def git_when(now: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S +0000", time.gmtime(now))


def board_commit(project: Path, now: float) -> str:
    return git(project, "rev-list", "-1", f"--until={git_when(now)}", "HEAD").strip()


def commit_movement(project: Path, now: float) -> float:
    """The newest commit up to `now` that is not the runner's bookkeeping."""
    for line in git(project, "log", "HEAD", "-n", "400", f"--until={git_when(now)}", "--format=%ct\t%s").splitlines():
        stamp, _, subject = line.partition("\t")
        if stamp.isdigit() and not BOOKKEEPING.match(subject):
            return float(stamp)
    return 0.0


def columns(project: Path, commit: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"todo": [], "doing": [], "blocked": [], "done": []}
    for path in git(project, "ls-tree", "-r", "--name-only", commit, "--", "tasks/").splitlines():
        parts = path.split("/")
        if len(parts) == 3 and parts[1] in ("todo", "doing", "blocked") and parts[2].endswith(".md") and parts[2][:1].isdigit():
            out[parts[1]].append(parts[2])
        elif len(parts) == 4 and parts[1] == "done" and parts[3] == "task.md":
            out["done"].append(parts[2])
    return out


def attended(project: Path, commit: str, path: str) -> bool:
    text = git(project, "show", f"{commit}:{path}")
    return bool(re.search(r"(?im)^Потрібна присутність власника:\s*так\b", text))


def next_task(project: Path, commit: str, cols: dict[str, list[str]]) -> str | None:
    """What `board.py next` would start at that commit: the board's own judgement on a copy of tasks/."""
    board = project / ".claude/unattended/board.py"
    if not cols["todo"] or not board.is_file():
        return None
    paths = [f"tasks/todo/{n}" for n in cols["todo"]] + [f"tasks/done/{n}/task.md" for n in cols["done"]]
    if git(project, "ls-tree", commit, "tasks/.first"):
        paths.append("tasks/.first")
    with tempfile.TemporaryDirectory(prefix="stall-board-") as scratch:
        try:
            archive = subprocess.run(["git", "-C", str(project), "archive", commit, "--", *paths], capture_output=True,
                                     timeout=60, check=False)
            if archive.returncode != 0:
                return None
            subprocess.run(["tar", "-x", "-C", scratch], input=archive.stdout, capture_output=True, timeout=60, check=True)
            for column in ("doing", "blocked"):
                (Path(scratch) / "tasks" / column).mkdir(parents=True, exist_ok=True)
            done = subprocess.run([sys.executable, str(board), "--root", scratch, "next"], capture_output=True, text=True,
                                  timeout=60, check=False,
                                  env={**os.environ, "CLAUDE_UNATTENDED_SESSION": "1", "CLAUDE_PROJECT_DIR": scratch})
        except (OSError, subprocess.SubprocessError):
            return None
    shown = done.stdout.strip().splitlines()
    return Path(shown[0]).name if done.returncode == 0 and shown else None


# --- the transcripts ---------------------------------------------------------------------------------------------

KEPT = ("type", "timestamp", "uuid", "sessionId", "isSidechain", "isApiErrorMessage", "apiError", "quotaLimits",
        "apiErrorParams")
_READ: dict[tuple[str, float, int], list[sw.Entry]] = {}


def ends(text: str) -> str:
    """The head and the tail of a long text: the last lines are what a turn ends with (board 427 reads them)."""
    return text if len(text) <= 1000 else text[:400] + "\n…\n" + text[-600:]


def slim(entry: sw.Entry) -> sw.Entry:
    """What the check reads of an entry: a replay holds many days of transcripts at once (evals/stall_baseline.py)."""
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, list):
        content = [{"type": "text", "text": ends(str(part.get("text", "")))} if part.get("type") == "text"
                   else {"type": str(part.get("type", "")), "name": str(part.get("name", ""))}
                   for part in content if isinstance(part, dict)]
    elif isinstance(content, str):
        content = ends(content)
    return {k: entry[k] for k in KEPT if k in entry} | {"message": {"content": content}}


def entries_until(path: Path, now: float) -> list[sw.Entry]:
    """The entries of a transcript up to `now`; a file written after `now` (a replay) is read whole, once per run."""
    try:
        info = path.stat()
        if info.st_mtime <= now:
            entries = sw.tail_entries(path)
        elif (str(path), info.st_mtime, info.st_size) in _READ:
            entries = _READ[(str(path), info.st_mtime, info.st_size)]
        else:
            with path.open("rb") as handle:
                first = handle.read(HEAD_BYTES).split(b"\n", 1)[0]
            try:
                born = at(str(json.loads(first).get("timestamp", "")))
            except ValueError:
                born = None
            if born is not None and born > now:
                return []
            entries = []
            with path.open("rb") as handle:
                for line in handle:
                    if line.strip().startswith(b"{"):
                        try:
                            entries.append(slim(json.loads(line)))
                        except ValueError:
                            continue
            _READ[(str(path), info.st_mtime, info.st_size)] = entries
    except (OSError, ValueError):
        return []
    return [e for e in entries if isinstance(e, dict) and (at(str(e.get("timestamp", ""))) or now + 1) <= now]


def typed_by_watchdog(entry: sw.Entry) -> bool:
    content = (entry.get("message") or {}).get("content")
    return entry.get("type") == "user" and isinstance(content, str) and content.lstrip().startswith(WATCHDOG_LINES)


_RUNNER_FILE: dict[str, bool] = {}
SEEN: dict[str, tuple[float, list[sw.Entry], list[tuple[float, str, str, str]]]] = {}  # movable's reading, per project
DESIGN: dict[str, tuple[dict[str, str] | None, bool]] = {}  # board 218: the design record and «the board has work», per project


def is_runner_file(path: Path) -> bool:
    """The transcript's first prompt is the board runner's: a session the runner started (board 427 leaves it to 423)."""
    if str(path) not in _RUNNER_FILE:
        first = ""
        try:
            with path.open("rb") as handle:
                for _ in range(200):
                    line = handle.readline()
                    if not line:
                        break
                    if b'"user"' not in line:
                        continue
                    try:
                        entry = json.loads(line)
                    except ValueError:
                        continue
                    content = (entry.get("message") or {}).get("content") if isinstance(entry, dict) else None
                    if entry.get("type") == "user" and isinstance(content, str):
                        first = content
                        break
        except OSError:
            return False
        _RUNNER_FILE[str(path)] = first.lstrip().startswith(RUNNER_PROMPT)
    return _RUNNER_FILE[str(path)]


def transcripts(project: Path, now: float) -> tuple[float, list[sw.Entry]]:
    """(the newest movement in any transcript of the project, the conversation of the newest interactive main
    transcript — not one the board runner started, board 427)."""
    folder = sw.transcripts_dir(project)
    if not folder.is_dir():
        return 0.0, []
    since = now - TRANSCRIPT_AGE_HOURS * 3600
    files = []
    for path in [*folder.glob("*.jsonl"), *folder.glob("*/subagents/*.jsonl")]:
        try:
            if path.stat().st_mtime >= since:
                files.append(path)
        except OSError:
            continue
    moved, talk, newest = 0.0, [], 0.0
    for path in files:
        entries = [e for e in entries_until(path, now) if e.get("timestamp")]
        stamps = [at(str(e["timestamp"])) or 0.0 for e in entries if not typed_by_watchdog(e)]
        if stamps:
            moved = max(moved, max(stamps))
        if path.parent == folder and entries and not is_runner_file(path):
            last = at(str(entries[-1]["timestamp"])) or 0.0
            if last > newest:
                newest, talk = last, sw.conversation(entries)
    return moved, talk


def parts_of(entry: sw.Entry) -> list[dict[str, Any]]:
    content = (entry.get("message") or {}).get("content")
    return [part for part in content if isinstance(part, dict)] if isinstance(content, list) else []


def interrupted(entry: sw.Entry) -> bool:
    return entry.get("type") == "user" and sw.text_of(entry).lstrip().startswith(INTERRUPTED)


def new_work_since(talk: list[sw.Entry], since: float) -> bool:
    """The session changed files after `since`: an Edit/Write tool call in its turns (a commit is checked by the caller)."""
    for entry in talk:
        if entry.get("type") == "assistant" and (at(str(entry.get("timestamp", ""))) or 0.0) > since and any(
                p.get("type") == "tool_use" and p.get("name") in WORK_TOOLS for p in parts_of(entry)):
            return True
    return False


def silent_work(talk: list[sw.Entry]) -> Work | None:
    """Board 427 — the conversation is silent after its own last word. Replaces board 423's `session_work` (a stop on
    an API error), which is now one case of it: the limit covers it until the reset (605: the owner's limit, for ever);
    any other end of a turn is silence from the word on. Not silence: a tool still running (the last word is a call or
    a result), the owner's message not answered yet, the owner's interrupt (board 427 item 4), a word that waits for the
    owner (605/606 say it to the owner). The key is the conversation's last word; the caller keeps one ping per silence."""
    real = [e for e in talk if not typed_by_watchdog(e)]
    if not real or real[-1].get("type") != "assistant":
        return None
    last = real[-1]
    if any(p.get("type") == "tool_use" for p in parts_of(last)):
        return None
    session = str(last.get("sessionId") or "")
    uuid = str(last.get("uuid") or last.get("timestamp"))
    said = at(str(last.get("timestamp", ""))) or 0.0
    line = sw.text_of(last).strip().splitlines()
    first = line[0][:160] if line else "API error"
    if last.get("isApiErrorMessage"):
        key = f"session:{uuid}"
        if sw.is_owner_limit(last):
            return Work(key, "silent", f"розмова {session} стоїть на ліміті власника", float("inf"),
                        "ліміт, який знімає лише власник (605)", session, prompt=RESUME, last=uuid)
        if sw.is_limit(last):
            reset = sw.reset_of(last)
            cover = (reset + sw.MARGIN_SECONDS) if reset else said
            return Work(key, "silent", f"розмова {session} зупинилась на «{first}», ліміт скинувся о {utc(reset or said)}",
                        cover, f"ліміт до {utc(reset or said)}", session, prompt=RESUME, last=uuid)
        return Work(key, "silent", f"розмова {session} зупинилась на «{first}»", said, "", session, prompt=RESUME, last=uuid)
    if sw.waits_for_owner(last) is not None:
        return None
    tail = line[-1][:160] if line else ""
    return Work(f"silent:{session}:{sw.owner_anchor(talk)}:{uuid}", "silent", f"розмова {session} мовчить після «{tail}»",
                0.0, "", session, prompt=PING, last=uuid)


# --- the cover of named reasons ------------------------------------------------------------------------------------

def operator_open(args: argparse.Namespace, project: Path, now: float) -> float:
    """The latest deadline of this project's open requests to the operator at `now` (not the watchdog's own notices)."""
    if args.operator_dir is None:
        return 0.0
    requests = args.operator_dir.expanduser()
    done = requests.parent / "done"
    mine = re.compile(r"^\d{4}-\d{2}-\d{2}-" + re.escape(project.name) + r"-(?!session-waits-|runner-waits-owner|stall-)")
    latest = 0.0
    for folder, tail in ((requests, ".md"), (done, ".request.md")):
        for path in folder.glob(f"*{tail}") if folder.is_dir() else []:
            stem = path.name[: -len(tail)].removesuffix(".request")
            if not mine.match(stem):
                continue
            try:
                written, text = path.stat().st_mtime, path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            answer = done / f"{stem}.md"
            if written > now or (answer.exists() and answer.stat().st_mtime <= now):
                continue
            latest = max(latest, sw.deadline_of(text, written, args.operator_deadline_hours))
    return latest


def movable(args: argparse.Namespace, project: Path, now: float, state: dict[str, Any]) -> tuple[Work | None, float]:
    """(the work that can move, its newest movement) at `now`."""
    log = events(project, now)
    moved_talk, talk = transcripts(project, now)
    SEEN[str(project.resolve())] = (max(moved_talk, 0.0), talk, log)
    alive, procs, gone = live_attempt(project, log, now, state)
    moved = max(event_movement(log), commit_movement(project, now), moved_talk, alive)
    commit = board_commit(project, now)
    cols = columns(project, commit) if commit else {"todo": [], "doing": [], "blocked": [], "done": []}
    limit_end, limit_why = runner_cover(log, now)
    work: Work | None = None
    doing = [n for n in cols["doing"] if not attended(project, commit, f"tasks/doing/{n}")]
    if doing:
        stem = doing[0].removesuffix(".md")
        tries = [r for _, k, t, r in log if k == "attempt" and t == stem]
        work = Work(f"doing:{stem}:{len(tries)}", "doing", f"задача {stem} у doing/", limit_end, limit_why)
        attempt = open_attempt(log)
        if attempt is not None and not gone:  # board 426: open, and its runner is there (or a replay cannot tell)
            work.attempt, work.procs = f"{attempt[0]} {attempt[1]}", procs
            work.what += f", спроба {attempt[1]} відкрита" + (", runner живий" if procs is not None else "")
    else:
        parked = launch_parked(log, {n.removesuffix(".md") for n in cols["blocked"]})
        if parked:
            work = Work("parked:" + ",".join(parked), "parked",
                        f"runner запаркував {', '.join(parked)} без жодної роботи сесії (cost 0)", limit_end, limit_why)
        else:
            ready = next_task(project, commit, cols) if commit else None
            if ready:
                work = Work(f"next:{ready}", "next", f"board.py next дає {ready.removesuffix('.md')}", limit_end, limit_why)
    DESIGN[str(project.resolve())] = (record := design_record(project, commit, now), work is not None)
    if work is None:
        work = design_work(project, record, now, limit_end, limit_why)
        if work is not None:
            work.session = next((str(e.get("sessionId")) for e in reversed(talk) if e.get("sessionId")), "")
    stop = runner_stop(log)
    told = state.get(f"runner:{project}", {}).get("cards_utc")
    if work is not None and stop and stop[1] == "waiting-owner" and told and (at(told) or 0) >= stop[0]:
        work.cover, work.cover_why = float("inf"), "runner waiting-owner, власника сповіщено (606)"
    asked = operator_open(args, project, now)
    silent = silent_work(talk)
    if silent is not None and silent.prompt == PING:
        once_per_silence(project, silent, talk, now, state)
        limited = account_limit(project, limit_end, now)
        if limited[0] > silent.cover:  # the runner waits on a limit: the session is on the same account
            silent.cover, silent.cover_why = limited
    for item in (work, silent):
        if item is not None and asked > item.cover:
            item.cover, item.cover_why = asked, f"чекає Сонька до {utc(asked)}"
    # Board 427: board work nobody moves comes first (423); the conversation's silence when there is none or it is covered
    if work is None or (work.cover > now and silent is not None and silent.cover <= now):
        work = silent
    return work, moved


def design_record(project: Path, commit: str, now: float) -> dict[str, str] | None:
    """Board 218: the line «Design next:» of the project's .engine/PROGRESS.md — the working tree in a live run (on
    `main` the record is staged, not committed), the board's commit in a replay."""
    if abs(wall_clock() - now) <= LIVE_SECONDS:
        try:
            text = (project / ds.PROGRESS_REL).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
    else:
        text = git(project, "show", f"{commit}:{ds.PROGRESS_REL.as_posix()}") if commit else ""
    return ds.read_record(text)


def design_pending(project: Path, record: dict[str, str] | None) -> bool:
    """The design is not finished and no slice of the DAG can start: when one can, board 314's path works, not this."""
    return record is not None and record["next"] != "done" and not slice_queue.startable(project)


def design_work(project: Path, record: dict[str, str] | None, now: float, limit_end: float, limit_why: str) -> Work | None:
    """Board 218: an empty board, and the design's next step is the session's — work that can move. A «not before» not
    reached covers it until then (design_side writes the record «come back at a time»); the owner's turn is not the
    session's work (design_side tells the owner once)."""
    if not design_pending(project, record) or record is None or record["turn"] != "session":
        return None
    what = f"дизайн: наступний етап {record['next']} — хід сесії (після {record['after']}, запис {record['at']})"
    work = Work(f"design:{record['next']}:{record['at']}", "design", what, limit_end, limit_why,
                prompt=DESIGN_WAKE.format(project=project.name, what=what))
    when = ds.parse_when(record["not_before"]) if record["not_before"] != "—" else None
    if when is not None and when > work.cover:
        work.cover, work.cover_why = when, f"дизайн: не раніше {record['not_before']}"
    return work


RUNNER_STATUS: dict[str, str] = sw.STATUS  # session_watchdog.main sets its own: the `--status` of this run, per project
RUNNER_LIMIT = re.compile(r"^state=waiting-limit\b(?:[^\n]*?\breason=(?P<reason>\S+))?", re.MULTILINE)


def account_limit(project: Path, limit_end: float, now: float) -> tuple[float, str]:
    """Board 427: until when the project's runner waits on a limit — its `limit-wait` in events.log, or `waiting-limit`
    in this run's `--status` (the owner's limit: for ever) — and why; (0, "") when it does not."""
    if limit_end > now:
        return limit_end, f"runner чекає ліміту до {utc(limit_end)}: сесія на тому самому рахунку"
    found = RUNNER_LIMIT.search(RUNNER_STATUS.get(str(project.resolve()), ""))
    if found is None:
        return 0.0, ""
    reason = found["reason"] or "без причини в --status"  # board-runner.sh writes no reason= when it has none
    until = at(reason.removeprefix("until=")) if reason.startswith("until=") else None
    return (until or float("inf")), "runner на ліміті (" + reason + "): сесія на тому самому рахунку"


def once_per_silence(project: Path, work: Work, talk: list[sw.Entry], now: float, state: dict[str, Any]) -> None:
    """One ping per silence (board 427). The ping's memory `pinged:<project>` holds the silence it was said for. The same
    owner's word and a later last word of the session: it answered — covered, unless it did new work since the ping
    (an Edit/Write, a commit), which starts a new count. A new word of the owner is a new silence."""
    memory = state.get(f"pinged:{project.resolve()}")
    if not isinstance(memory, dict) or memory.get("key") == work.key:
        return
    if memory.get("prefix") != work.key.rsplit(":", 1)[0]:
        return
    since = at(str(memory.get("at", ""))) or 0.0
    if new_work_since(talk, since) or work_commit(project, now) > since:
        return
    work.cover, work.cover_why = float("inf"), (f"сесія відповіла на пінг {memory.get('at')}; новий відлік — після слова "
                                                "власника чи нової роботи сесії")


def work_commit(project: Path, now: float) -> float:
    """The newest commit up to `now` that is work: not the runner's bookkeeping, not an engine update."""
    for line in git(project, "log", "HEAD", "-n", "400", f"--until={git_when(now)}", "--format=%ct\t%s").splitlines():
        stamp, _, subject = line.partition("\t")
        if stamp.isdigit() and not NOT_WORK_COMMIT.match(subject):
            return float(stamp)
    return 0.0


# --- the rungs ---------------------------------------------------------------------------------------------------

def claude_path() -> str:
    home = Path.home()
    found = shutil.which("claude", path=os.pathsep.join([str(home / ".npm-global/bin"), str(home / ".local/bin"),
                                                         os.environ.get("PATH", "")]))
    return str(Path(found).parent) if found else str(home / ".npm-global/bin")


def restart_command(project: Path, work: Work, request: str, args: argparse.Namespace) -> str:
    slug = re.sub(r"[^A-Za-z0-9-]+", "-", project.name).strip("-") or "project"
    env = (f'export PATH="{claude_path()}:$HOME/.local/bin:$PATH" && command -v claude && '
           "unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN CLAUDE_CODE_OAUTH_TOKEN GEMINI_API_KEY")
    if work.kind in ("silent", "design"):  # board 218: the design's next step is the conversation's, not the runner's
        done = args.operator_dir.expanduser().parent / "done" / f"{request}.md"
        log = args.operator_dir.expanduser().parent / f"{request}.log"
        prompt = work.prompt or RESUME
        said = prompt if prompt == RESUME else '"' + re.sub(r"[\"'`$\\]", "", prompt) + '"'
        resume = f"--resume {work.session} " if work.session else ""
        inner = f"cd {project} && {env} && claude -p {resume}{said}"
        return (f"bash {ENGINE}/.claude/unattended/operator_long_run.sh --detach {done} {log} -- bash -c '{inner}'")
    log = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "claude-engine" / f"{slug}-board-runner.log"
    return (f"tmux has-session -t {slug}-board 2>/dev/null && echo 'runner session exists' || "
            f"tmux new -d -s {slug}-board \"cd {project} && {env.replace(chr(34), chr(92) + chr(34))} && "
            f"bash .claude/unattended/board-runner.sh >> {log} 2>&1\"")


def write_file(folder: Path, name: str, text: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.md"
    scratch = path.with_suffix(".tmp")
    scratch.write_text(text, encoding="utf-8")
    scratch.replace(path)
    return path


def operator_request(args: argparse.Namespace, project: Path, work: Work, quiet: float, last: float, tried: str,
                     now: float) -> str:
    slug = re.sub(r"[^A-Za-z0-9-]+", "-", project.name).strip("-") or "project"
    name = f"{time.strftime('%Y-%m-%d', time.gmtime(now))}-watchdog-{slug}-stall-restart-{time.strftime('%H%M', time.gmtime(now))}"
    command = restart_command(project, work, name, args)
    if work.kind == "design":
        what = (f"продовжити дизайн проєкту `{project}`: {work.what}; дошка порожня, runner тут не допоможе. Команда "
                + (f"продовжує розмову `{work.session}`" if work.session else "починає нову розмову в проєкті")
                + " з рядком про наступний етап і сама пише відповідь у done/ під цією назвою; bridge не чіпати.")
        success = "у transcript-і проєкту з'явилась нова відповідь асистента протягом 10 хв після запуску."
    elif work.kind == "silent":
        what = (f"продовжити розмову `{work.session}` проєкту `{project}` з сервера: її pane не приймає клавіш "
                "(`claude remote-control`) або в полі вводу лежить текст. Команда продовжує ту саму розмову з її "
                "transcript-а і сама пише відповідь у done/ під цією назвою; bridge не чіпати.")
        success = f"у transcript-і `{work.session}` з'явилась нова відповідь асистента протягом 10 хв після запуску."
    elif work.attempt:
        # board 426: the attempt is open and its process is there (or a replay cannot tell) — never a restart
        command = (f"cd {project} && bash .claude/unattended/board-runner.sh --status; "
                   f"tmux capture-pane -p -t {slug}-board | tail -20; pstree -apl $(cat .claude/state/board/lock)")
        what = (f"НЕ перезапускати й не вбивати runner чи сесію: {work.what}, а руху немає — ні нового запису в "
                "transcript-і, ні commit-а" + (", ні роботи процесів спроби (їхній CPU не росте)" if work.procs is not None
                                              else "") + ". Лише надіслати у відповіді "
                "стан: вивід команди нижче і на яку команду чекає сесія (її рядок у дереві процесів).")
        success = ("у відповіді — `--status`, останні 20 рядків pane, дерево процесів runner-а і команда, на яку чекає "
                   "сесія; runner і сесію не чіпали.")
    else:
        what = (f"перезапустити board runner проєкту `{project}`: {work.what}, а руху немає. Спершу "
                f"`cd {project} && bash .claude/unattended/board-runner.sh --status`; якщо tmux-сесія runner-а вже є — "
                "не вбивати її, а надіслати у відповіді її `--status` і останні 20 рядків `tmux capture-pane -p`.")
        success = (f"у `{project}/.claude/state/board/events.log` після запуску — `start` і `attempt`, і через три хвилини "
                   "немає `attempt-end … failed`; у відповіді — останні десять рядків events.log і `tmux ls`.")
    seen = ""
    if work.procs:
        top = sorted(work.procs.items(), key=lambda item: -item[1][0])[:8]
        seen = "\n\nПроцеси спроби, як їх бачить сторож (pid, CPU с від старту, команда):\n" + "".join(
            f"- {pid}, {cpu:.1f} с: `{cmd}`\n" for pid, (cpu, cmd) in top)
    text = (f"# {project.name} — є робота, яку можна рухати, і її ніхто не рухає {int(quiet // 60)} хв\n\n"
            f"Дедлайн: {utc(now + args.stall_owner_min * 60)}\n\n"
            f"## Що сталося\n{work.what}; останній рух — {utc(last) if last else 'немає за добу'}. Уже пробували: {tried}.{seen}\n\n"
            f"## Що зробити\n{what}\n\n    {command}\n\n"
            f"## Що вважати успіхом\n{success}\n\n"
            f"## На яких словах власника стоїть\nЗапит написав `{Path(__file__).resolve()}` о {utc(now)} (задача 423). "
            "Технічне й поправне — перезапуск runner-а чи сесії; власника не питали: " + sw.OWNER_WORDS + "\n")
    return str(write_file(args.operator_dir.expanduser(), name, text))


def owner_line(args: argparse.Namespace, project: Path, work: Work, quiet: float, tried: str, now: float) -> str:
    slug = re.sub(r"[^A-Za-z0-9-]+", "-", project.name).strip("-") or "project"
    name = f"{time.strftime('%Y-%m-%d', time.gmtime(now))}-watchdog-{slug}-stall-owner-{time.strftime('%H%M', time.gmtime(now))}"
    idle = ", але нічого не робить: ні transcript-а, ні commit-а, ні роботи процесів" if work.attempt else ""
    line = f"{project.name} стоїть {quiet / 3600:.1f} год: {work.what}{idle}; уже пробували: {tried}."
    text = (f"# Переслати власникові: {project.name} стоїть, і сторож не зміг його зрушити\n\n"
            f"Що зробити: одним повідомленням переслати власникові — «{line}»\n\n"
            f"За чим: `{Path(__file__).resolve()}` (задача 423) о {utc(now)}.\n\n"
            "Успіх: повідомлення дійшло власникові; у відповіді (done/ під тією самою назвою) — коли й яким каналом.\n\n"
            f"Слова власника: {sw.OWNER_WORDS}\n")
    return str(write_file(args.operator_dir.expanduser(), name, text))


def project_list(args: argparse.Namespace) -> list[Path]:
    """--projects, and the engine itself beside the operator's default list (board 423)."""
    listed = sw.projects_of(args.projects)
    if args.projects is not None and args.projects == sw.default_projects() and (ENGINE / "tasks").is_dir():
        listed.append(ENGINE)
    seen, out = set(), []
    for project in listed:
        real = project.resolve()
        if real not in seen:
            seen.add(real)
            out.append(project)
    return out


def keeps_ladder(args: argparse.Namespace) -> bool:
    """A dry run keeps the rungs only in a state file of its own (a replay): never in the live one."""
    return not args.dry_run or args.state != sw.default_state_file()


def stall_side(args: argparse.Namespace, watches: dict[Path, str], now: float, state: dict[str, Any]) -> bool:
    """Board 423: for each project, work that can move and no movement goes up the rungs; then board 427's checks of
    the conversation (an interrupt, work without a commit, the records «come back at a time»). True on a failure."""
    failed = ladder_side(args, watches, now, state)
    for project in project_list(args):
        _moved, talk, log = SEEN.get(str(project.resolve()), (0.0, [], []))
        name = watches.get(project.resolve())
        failed = interrupt_side(args, project, name, talk, now, state) or failed
        failed = uncommitted_side(args, project, name, talk, log, now, state) or failed
        failed = wake_side(args, project, name, talk, now, state) or failed
        failed = design_side(args, project, name, now, state) or failed
    return failed


# --- board 427: the owner's interrupt, work without a commit, the records «come back at a time» --------------------

def real_talk(talk: list[sw.Entry]) -> list[sw.Entry]:
    return [e for e in talk if not typed_by_watchdog(e)]


def last_said(talk: list[sw.Entry]) -> str:
    """The last line of the session's last word that has text."""
    for entry in reversed(talk):
        if entry.get("type") == "assistant" and not entry.get("isApiErrorMessage"):
            lines = [line.strip() for line in sw.text_of(entry).splitlines() if line.strip()]
            if lines:
                return lines[-1][:200]
    return "—"


def tracked_changes(project: Path, now: float) -> list[tuple[str, float]]:
    """(path, mtime) of every tracked file changed in the tree, staged or not; a deleted file counts from `now`."""
    raw = git(project, "status", "--porcelain", "-z", "--untracked-files=no").split("\0")
    out, skip = [], False
    for item in raw:
        if skip:
            skip = False
            continue
        if len(item) < 4:
            continue
        status, path = item[:2], item[3:]
        skip = status[0] in "RC"   # a rename's second field is the old path
        try:
            out.append((path, (project / path).stat().st_mtime))
        except OSError:
            out.append((path, now))
    return out


def uncommitted(project: Path, now: float, log: list[tuple[float, str, str, str]]) -> tuple[int, float] | None:
    """(files, the oldest change) when tracked changes older than UNCOMMITTED_H lie in the tree with no work commit after
    the oldest and no open attempt of the runner; else None. Live only: git status has no past (board 427)."""
    if abs(wall_clock() - now) > LIVE_SECONDS or open_attempt(log) is not None:
        return None
    changes = tracked_changes(project, now)
    if not changes:
        return None
    oldest = min(when for _path, when in changes)
    if now - oldest < UNCOMMITTED_H * 3600 or work_commit(project, now) > oldest:
        return None
    return len(changes), oldest


def say_to_conversation(args: argparse.Namespace, project: Path, name: str | None, talk: list[sw.Entry], text: str,
                        what: str, now: float, why: str) -> tuple[str, bool | None]:
    """Type `text` into the watched session when its pane takes keys, else ask the operator to resume the conversation
    with it (423's rung b). ("typed"|"operator"|"", True done / False failed / None not now)."""
    if name is not None and sw.served(name) is None:
        if sw.idle_for(real_talk(talk), now) is None:
            print(f"{name}: {why}; the session is busy, next run")
            return "", None
        typed = sw.type_into(args, name, project, text, why)
        return "typed", typed if typed is not None else (True if args.dry_run else None)
    session = next((str(e.get("sessionId")) for e in reversed(talk) if e.get("sessionId")), "")
    if not session:
        print(f"stall {project.name}: {why}, but no conversation to resume")
        return "", None
    if args.dry_run or args.operator_dir is None:
        print(f"stall {project.name}: would ask the operator to resume {session} with «{text[:80]}…» ({why})")
        return "operator", True if args.dry_run else None
    work = Work(f"say:{session}", "silent", what, 0.0, session=session, prompt=text)
    try:
        path = operator_request(args, project, work, 0.0, 0.0, "нічого", now)
    except OSError as exc:
        print(f"stall {project.name}: the request to the operator was not written: {exc}", file=sys.stderr)
        return "operator", False
    print(f"stall {project.name}: asked the operator to resume the conversation through {path} ({why})")
    return "operator", True


def interrupt_side(args: argparse.Namespace, project: Path, name: str | None, talk: list[sw.Entry], now: float,
                   state: dict[str, Any]) -> bool:
    """Board 427 item 4: the owner interrupted the turn and the conversation is silent past INTERRUPT_COVER_H — one line
    to the owner (the 605 path), once per interrupt; the session is not woken: the owner took the wheel."""
    real = real_talk(talk)
    if not real or not interrupted(real[-1]):
        return False
    key, said = str(real[-1].get("uuid") or real[-1].get("timestamp")), at(str(real[-1].get("timestamp", ""))) or now
    memory = f"interrupt:{project.resolve()}"
    if now - said < INTERRUPT_COVER_H * 3600 or now - said > args.max_age_hours * 3600 or state.get(memory) == key:
        return False
    line = INTERRUPT_LINE.format(project=project.name, when=utc(said), hours=f"{(now - said) / 3600:.1f}",
                                 line=last_said(real[:-1]), files=len(tracked_changes(project, now)))
    wrote = sw.tell_operator(args, name or f"conversation {project.name}", project, "interrupted", line, now)
    if wrote or (args.dry_run and keeps_ladder(args)):
        state[memory] = key
        if keeps_ladder(args):
            sw.save_state(args.state, state)
    return wrote is False


def uncommitted_side(args: argparse.Namespace, project: Path, name: str | None, talk: list[sw.Entry],
                     log: list[tuple[float, str, str, str]], now: float, state: dict[str, Any]) -> bool:
    """Board 427 item 5: tracked changes older than a day, no commit, no live attempt → the live conversation is woken
    once per oldest change (the morning report shows the line, idle_report.py). Nothing is committed or touched here."""
    found = uncommitted(project, now, log)
    real = real_talk(talk)
    if found is None or not real or interrupted(real[-1]):
        return False
    files, oldest = found
    memory = f"uncommitted:{project.resolve()}"
    if state.get(memory) == utc(oldest):
        return False
    text = UNCOMMITTED_WAKE.format(files=files, oldest=utc(oldest))
    _how, done = say_to_conversation(args, project, name, talk, text, f"у дереві {files} файлів без commit-а з {utc(oldest)}",
                                    now, "work lies without a commit")
    if done and keeps_ladder(args):
        state[memory] = utc(oldest)
        sw.save_state(args.state, state)
    return done is False


def wake_side(args: argparse.Namespace, project: Path, name: str | None, talk: list[sw.Entry], now: float,
              state: dict[str, Any]) -> bool:
    """Board 427 item 3: a record of `wake_at.py` whose time came is said into the conversation once and marked
    delivered; a typed one the session did not answer in --stall-wake-min goes to the operator too."""
    from datetime import UTC, datetime

    import wake_at
    memory = state.setdefault(f"wake:{project.resolve()}", {})
    failed = False
    for record in wake_at.load(project):
        ident, when = record["id"], wake_at.parse_when(str(record.get("at", "")))
        if when is None or when.timestamp() > now or now - when.timestamp() > args.max_age_hours * 3600:
            continue
        text = WAKE_RECORD.format(id=ident, at=record.get("at"), text=record.get("text", ""))
        seen = memory.get(ident, {})
        if not record.get("done") and not seen:
            how, done = say_to_conversation(args, project, name, talk, text, f"настав час запису {ident} ({record.get('at')})",
                                            now, f"the record {ident} is due")
            failed = failed or done is False
            if done:
                memory[ident] = {how: utc(now)}
                if not args.dry_run:
                    wake_at.done(project, ident, datetime.fromtimestamp(now, UTC), via=how + (f" {name}" if how == "typed" else ""))
        elif "typed" in seen and "operator" not in seen:
            typed = at(seen["typed"]) or now
            answered = any(e.get("type") == "assistant" and (at(str(e.get("timestamp", ""))) or 0) > typed for e in talk)
            if answered or now - typed < args.stall_wake_min * 60:
                continue
            how, done = say_to_conversation(args, project, None, talk, text, f"запис {ident} надруковано о {seen['typed']}, "
                                            "відповіді немає", now, f"the record {ident} was not answered")
            failed = failed or done is False
            if done:
                seen["operator"] = utc(now)
                if not args.dry_run:
                    wake_at.mark(project, ident, via=f"typed {name}, no answer; operator {utc(now)}")
        else:
            continue
        if keeps_ladder(args):
            sw.save_state(args.state, state)
    if not memory:
        state.pop(f"wake:{project.resolve()}", None)
    return failed


def design_side(args: argparse.Namespace, project: Path, name: str | None, now: float, state: dict[str, Any]) -> bool:
    """Board 218 item 5: a «not before» in the future has its record «come back at a time» (board 322; live runs only);
    the owner's turn, the board empty, the owner not told by the session (`notified: —`) → one line to the owner (the
    605 path), once per record. True on a failure."""
    record, board_work = DESIGN.get(str(project.resolve()), (None, True))
    if record is None or not design_pending(project, record):
        return False
    when = ds.parse_when(record["not_before"]) if record["not_before"] != "—" else None
    if when is not None and when > now:
        if abs(wall_clock() - now) <= LIVE_SECONDS and not args.dry_run:
            import wake_at
            text = f"design: {record['next']} — not before {record['not_before']} (after {record['after']})"
            if not any(r.get("text") == " ".join(text.split()) for r in wake_at.load(project)):
                from datetime import UTC, datetime
                try:
                    added = wake_at.add(project, record["not_before"], text, datetime.fromtimestamp(now, UTC))
                except (OSError, ValueError) as exc:
                    print(f"design {project.name}: the record «come back at a time» was not written: {exc}", file=sys.stderr)
                    return True
                print(f"design {project.name}: come back at {record['not_before']} — wake_at record {added['id']}")
        return False
    if record["turn"] != "owner" or record["notified"] != "—" or board_work:
        return False
    memory, key = f"design-owner:{project.resolve()}", f"{record['next']}:{record['at']}"
    if state.get(memory) == key:
        return False
    needs = "" if record["needs"] == "—" else f"; потрібно: {record['needs']}"
    line = (f"{project.name}: дизайн чекає на твій хід — {record['next']}{needs} (після {record['after']}, "
            f"запис {record['at']}); дошка порожня, сесія сама далі не піде.")
    wrote = sw.tell_operator(args, name or f"design {project.name}", project, "design", line, now)
    if wrote or (args.dry_run and keeps_ladder(args)):
        state[memory] = key
        if keeps_ladder(args):
            sw.save_state(args.state, state)
    return wrote is False


def ladder_side(args: argparse.Namespace, watches: dict[Path, str], now: float, state: dict[str, Any]) -> bool:
    """Board 423: for each project, work that can move and no movement goes up the rungs. True on a failure."""
    failed = False
    for project in project_list(args):
        key = f"stall:{project.resolve()}"
        alive_before = state.get(f"alive:{project.resolve()}")
        work, moved = movable(args, project, now, state)
        if state.get(f"alive:{project.resolve()}") != alive_before and keeps_ladder(args):
            sw.save_state(args.state, state)  # board 426: the next run compares the CPU with this sample
        ladder = state.get(key)
        tag = f"stall {project.name}"
        if work is None:
            if ladder:
                state.pop(key, None)
                if keeps_ladder(args):
                    sw.save_state(args.state, state)
            print(f"{tag}: nothing can move")
            continue
        if ladder and ladder.get("key") != work.key:
            ladder = None
        if work.cover > now:
            print(f"{tag}: covered — {work.cover_why} ({work.what})")
            continue
        quiet_from = max(moved, work.cover if work.cover != float("inf") else 0.0)
        quiet = now - quiet_from
        last = moved
        if ladder is None:
            if quiet < args.stall_after_min * 60:
                print(f"{tag}: moving — {work.what}; last movement {utc(moved) if moved else '—'}")
                continue
            rung = "a"
        else:
            step = {"a": args.stall_wake_min, "b": args.stall_owner_min}.get(ladder.get("rung", ""))
            if step is None:
                print(f"{tag}: already told the owner of this stall ({work.what})")
                continue
            if now - (at(ladder.get("at", "")) or now) < step * 60 or quiet < step * 60:
                print(f"{tag}: rung {ladder['rung']} done at {ladder.get('at')}; the next after {step:g} min of quiet")
                continue
            rung = "b" if ladder["rung"] == "a" else "c"
        tried = (ladder or {}).get("tried", "нічого")
        name = watches.get(project.resolve())
        done_rung, note = None, ""
        if rung == "a":
            minutes = int(quiet // 60)
            message = (PING.format(minutes=minutes) if work.prompt == PING else work.prompt if work.kind == "design" else
                       STALL_WAKE.format(project=project.name, what=work.what, minutes=minutes,
                                         last=utc(last) if last else "немає за добу"))
            if name is not None and sw.served(name) is None:
                typed = sw.type_into(args, name, project, message, "work can move and nobody moves it")
                if typed or args.dry_run:
                    done_rung, note = "a", f"розбудив сесію {name} о {utc(now)}"
                failed = failed or typed is False
                if typed is False:
                    continue
            if done_rung is None:
                rung = "b"
                why = "не приймає клавіш" if name is not None else "сесії для проєкту не названо"
                tried = f"сесія {name or '—'} {why}"
        if rung == "b":
            if args.dry_run or args.operator_dir is None:
                ask = "for the state, no restart" if work.attempt else "to restart"
                print(f"{tag}: would ask the operator {ask} ({work.what}; quiet {quiet / 60:.0f} min)"
                      + ("" if args.dry_run else " — no --operator-dir, nothing written"))
                done_rung, note = ("b", f"{tried}; запит Сонькові о {utc(now)}") if args.dry_run else (None, "")
            else:
                try:
                    path = operator_request(args, project, work, quiet, last, tried, now)
                except OSError as exc:
                    print(f"{tag}: the request to the operator was not written: {exc}", file=sys.stderr)
                    failed = True
                    continue
                print(f"{tag}: asked the operator to restart through {path}")
                done_rung, note = "b", f"{tried}; запит Сонькові {Path(path).name} о {utc(now)}"
        elif rung == "c":
            if args.dry_run or args.operator_dir is None:
                print(f"{tag}: would tell the owner (stall, {quiet / 3600:.1f} h): {work.what}; tried: {tried}"
                      + ("" if args.dry_run else " — no --operator-dir, nothing written"))
                done_rung, note = ("c", tried) if args.dry_run else (None, "")
            else:
                try:
                    path = owner_line(args, project, work, quiet, tried, now)
                except OSError as exc:
                    print(f"{tag}: the line to the owner was not written: {exc}", file=sys.stderr)
                    failed = True
                    continue
                print(f"{tag}: told the owner through {path}")
                done_rung, note = "c", tried
        if done_rung is not None:
            state[key] = {"key": work.key, "rung": done_rung, "at": utc(now), "tried": note or tried,
                          "started": (ladder or {}).get("started", utc(now))}
            if work.prompt == PING and done_rung in ("a", "b"):  # board 427: the silence this ping was said for
                state[f"pinged:{project.resolve()}"] = {"key": work.key, "prefix": work.key.rsplit(":", 1)[0], "at": utc(now)}
            if keeps_ladder(args):
                sw.save_state(args.state, state)
    return failed
