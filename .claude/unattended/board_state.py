#!/usr/bin/env python3
"""What the board runner remembers about each task, in .claude/state/board/costs.json.

board-runner.sh is a shell loop; everything it must remember across attempts — and across its
own restarts — is kept here, per task: when the task was started (set once, so the review's
"in work for" is the task's and not the process's), the conversation to continue, how many attempts in
a row made no commit, and what every attempt reported as its cost.

    board_state.py <state-dir> begin  <task>                 make the entry (keeps an existing one)
    board_state.py <state-dir> retry  <task>                 a fresh clock and a fresh count
    board_state.py <state-dir> record <task> <output> <0|1>  book one attempt; 1 = it made a commit.
                                                             prints `limit` when the session only
                                                             answered with a usage-limit notice,
                                                             `auth` when it only said that claude
                                                             is logged out, `outage` when it ended in an
                                                             error with no token (board 424), `failed` when
                                                             it ended in an error within seconds (board 411)
    board_state.py <state-dir> rebudget <task>               what is spent so far no longer counts
                                                             against the cap (the owner answered a
                                                             task parked for its budget)
    board_state.py <state-dir> get    <task> <field> [cap]   session | idle | cost | attempts
                                                             | left (cap minus what was spent since
                                                             the last rebudget, two decimals)
    board_state.py <state-dir> limit-wait <task> <default> <owner-default>
                                                             after a limit notice: `<seconds> until=<UTC>` —
                                                             the notice's reset plus a margin —, else
                                                             `<owner-default> owner-limit` for the limit only
                                                             the owner lifts, else `<default>` (board 417)
    board_state.py <state-dir> outage-wait <task> <pause> <window>
                                                             after `auth` or `outage` (board 424): `<pause> until=<UTC>`,
                                                             or `over <minutes>` once it has lasted <window> seconds
    board_state.py <state-dir> finish <task> <outcome>       done | blocked: close the entry
    board_state.py <state-dir> forget <task>                 the next attempt starts a fresh conversation
    board_state.py <state-dir> restall <task>                the task reached STALL_ATTEMPTS: `retry` (count reset,
                                                             fresh conversation; once) or `park` (board 419)
    board_state.py <state-dir> hollow <output> <seconds>     why the session in <output> did no work —
                                                             `error`, `no-output`, `one-turn`, `seconds` —
                                                             or nothing (board 410)
    board_state.py <state-dir> report                        one line per task, the total, and what every
                                                             UTC day cost: the day in progress and the seven
                                                             before it (BOARD_TODAY=YYYY-MM-DD names "today")

THE EXTRA SESSIONS (board 078). A session of Claude that a tool starts while a task is in hand — an
eval, a measurement — is ordinary work and needs no leave; so that one can see where the limit goes,
every such tool books it with `book_extra` into extra-sessions.jsonl beside costs.json: the time, the
task in doing/ (empty when the tool was started by hand), the tool, what the session reported it
cost. `report` adds the count and the sum to each task's line.

THE WEEKLY SUM (board 110, the owner's decision after 11 October). `extra_week` is what the extra
sessions of the last seven days cost: every booked session of a task, and the own sessions of the
tasks that carry the line «Додаткові сесії: так» (board.py, A TASK WITH EXTRA SESSIONS). A project
names its cap in `.claude/project.env`, EXTRA_SESSIONS_WEEK_USD; `extra_refusal` is what a tool
asks before it starts one more session for the task in hand. With no key there is no cap.

COST. `total_cost_usd` of a continued conversation is taken to be that conversation's running
total (premise PR-board-02: seen in the operator's log, not provable without a paid call), so a
task costs the sum, over its conversations, of the highest figure each one reported. Every
attempt's raw figure is stored next to its session id: the other reading can be recomputed.

THE DAYS (board 106, the owner's answer 5 to board 083: no limit, but show the pace). An attempt
cost what its conversation's running total grew by, and that is put on the UTC day of the attempt's
own `utc`; the days of every task add up to the tasks' costs. A day with nothing spent is shown as
0.00, not left out. An attempt with no time (a record older than the field) is not put on any day:
it is a line of its own. Nothing stops and nothing warns: BOARD_MAX_USD per task stays as it is.

A HOLLOW SESSION (board 410). The runner's turn back for the minimum once lasted 14 seconds and did
nothing, and the task was parked as if the agent had been asked and failed. `hollow` reads what the
session left: no result at all, an error, a single turn (no tool was called), or less time than the
runner allows. A field the output does not carry decides nothing.

A FAILED SESSION IS NOT AN ATTEMPT (board 411). ThinkHow 737 was parked `no-commit` after three attempts,
the second of which ended in 13 seconds with an API error («safeguards flagged this message») and did
nothing. `record` does not count such an attempt — no output at all, or `is_error` within FAILED_MAX_MS —
in `attempts_without_commit`, up to FAILED_RETRIES in a row (`failed_in_row`; the one after counts as
before, so a session that always fails still parks); the second in a row also drops the conversation,
so the next try is a fresh one. A long session that ends in an error did work, and counts.

A SESSION WITH NO TOKEN IS NOT AN ATTEMPT (board 424). On 2026-11-29 from 21:35 to 21:46 UTC every session died in a second:
`is_error`, `usage` all zero, «Failed to authenticate: this login reached its time limit…». The three such errors FAILED_RETRIES
let through were followed by three that counted, and 420, 608 and 213 were parked with the owner's question; at 21:46:51 the
login came back by itself. Over November 11 cards were parked so (tasks/done/424-no-token-failure-is-not-an-attempt/report.md). `record` now judges the class,
not the words: an error in which the model got no token is `auth` (with the words of a login, LOGGED_OUT) or `outage`
(the rest) — never counted, never `failed`; `outage_since` holds the first of the run, and `outage-wait` tells the runner
to sleep and try again or, past the window, to stop once. A session that used tokens and committed nothing counts as before.

A STALL GETS ONE FRESH TRY (board 419). Of the eleven `no-commit` cards since 2026-11-01 ten were not the task's: a session
that failed at once (411), a limit notice the runner did not read (417), and six tasks parked in one night because the runner
was started with a PATH that had no `claude` (`board-runner.sh` now stops the board on that, board 419). The owner answered
every one «повторити». `restall` is what the runner asks when a task reaches STALL_ATTEMPTS: the first time it answers
`retry` — the counter back to 0 and a fresh conversation, the runner writes it to the anomaly journal and goes on; after
that `park`, and the card is asked as before.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

JsonObj = dict[str, Any]
STAMP = "%Y-%m-%dT%H:%M:%SZ"
# The same notice evals/run_audit_scenarios.py looks for. A session that hit the limit answers
# with a short notice and does nothing else; a long reply that merely talks about limits is work.
# Up to two words before «limit» (board 417): «You've hit your monthly spend limit · raise it at … · your 5-hour
# limit resets 8:10pm (UTC)» stopped task 128 for a night when one word was all the pattern allowed. The real
# notices of this server are the fixture tests/fixtures/limit-notices.json.
USAGE_LIMIT = re.compile(r"hit your (?:[\w-]+ ){1,2}limit|usage limit (?:reached|exceeded)", re.IGNORECASE)
# The limit only the owner lifts (board 605): a spend limit, a credit balance. With a reset time in the notice
# (the 5-hour or the weekly limit under it) the runner waits for that time; without one it waits OWNER_LIMIT_WAIT
# and the session watchdog tells the owner once (board 417).
OWNER_LIMIT = re.compile(r"spend limit|raise it at|credit balance|out of (?:extra usage|credits)", re.IGNORECASE)
# «resets 8:10pm (UTC)», «resets 5am (UTC)», «resets Dec 1, 5am (UTC)» — the CLI's own words.
RESET_TEXT = re.compile(
    r"resets\s+(?:(?P<mon>[A-Z][a-z]{2})\s+(?P<day>\d{1,2}),?\s+(?:at\s+)?)?"
    r"(?P<hour>\d{1,2})(?::(?P<min>\d{2}))?\s*(?P<ampm>am|pm)\s*(?:\((?P<tz>[^)]+)\))?",
    re.IGNORECASE)
MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun",
                                       "jul", "aug", "sep", "oct", "nov", "dec"), start=1)}
# What the runner adds to a reset time before it starts again, and the longest it believes a notice: a weekly
# limit resets within seven days.
RESET_MARGIN_SECONDS = 180
RESET_MAX_SECONDS = 8 * 24 * 3600
# What a logged-out claude answers instead of working (premise PR-board-07: the wording is taken
# from the CLI's messages, not from a live logged-out run). Not the task's fault and not an attempt.
# Board 424 adds the words of 2026-11-29 21:35–21:46 UTC (.claude/state/board/logs/420-memory-cleanup-by-runner-8.json):
# «Failed to authenticate: this login reached its time limit and cannot be renewed. Run `claude auth login` …».
LOGGED_OUT = re.compile(r"please run /login|invalid api key|not logged in|authentication_error|OAuth token (?:has expired|has been revoked|revoked)"
                        r"|failed to authenticate|login reached its time limit|run `?claude auth login|claude setup-token",
                        re.IGNORECASE)
NOTICE_MAX_CHARS = 400
# A FAILED SESSION (board 411): an attempt that ended in an error of the API or of the session within this
# time did no work; up to FAILED_RETRIES of them in a row are not the task's attempts (STALL_ATTEMPTS).
FAILED_MAX_MS = 60_000
FAILED_RETRIES = 3
# A STALL GETS ONE FRESH TRY (board 419): how many times a task that reached STALL_ATTEMPTS starts again before it parks.
# BOARD_STALL_RETRIES overrides it (0: the park at once, as before board 419).
STALL_RETRIES = int(os.environ.get("BOARD_STALL_RETRIES", "1")) if os.environ.get("BOARD_STALL_RETRIES", "1").isdigit() else 1


def now() -> str:
    return datetime.now(UTC).strftime(STAMP)


def load(path: Path) -> JsonObj:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"tasks": {}}
    return data if isinstance(data, dict) and isinstance(data.get("tasks"), dict) else {"tasks": {}}


def save(path: Path, data: JsonObj) -> None:
    data["total_cost_usd"] = round(sum(float(t.get("cost_usd", 0.0)) for t in data["tasks"].values()), 4)
    data["updated_utc"] = now()
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = path.with_suffix(".tmp")
    scratch.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    scratch.replace(path)


def entry(data: JsonObj, task: str) -> JsonObj:
    found: JsonObj = data["tasks"].setdefault(task, {})
    found.setdefault("started_utc", now())
    found.setdefault("session_id", "")
    found.setdefault("attempts_without_commit", 0)
    found.setdefault("cost_usd", 0.0)
    found.setdefault("attempts", [])
    return found


def read_output(path: Path) -> tuple[JsonObj | None, str]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None, ""
    try:
        payload = json.loads(text)
    except ValueError:
        return None, text
    return (payload if isinstance(payload, dict) else None), text


def is_limit_notice(payload: JsonObj | None, text: str) -> bool:
    """The session only answered with the CLI's limit notice. The CLI marks it (`api_error`
    `usage_limit_reached`); a short reply in the notice's words counts too. A long reply that talks about
    a limit is work."""
    if payload is None:
        return bool(USAGE_LIMIT.search(text[:2000]))
    if payload.get("api_error") == "usage_limit_reached":
        return True
    reply = str(payload.get("result") or "")
    return len(reply) <= NOTICE_MAX_CHARS and bool(USAGE_LIMIT.search(reply))


def notice_text(payload: JsonObj | None, text: str) -> str:
    return str(payload.get("result") or "") if payload is not None else text[:2000]


def reset_from_text(text: str, said: datetime) -> float | None:
    """The moment (epoch seconds) the notice says the limit resets, read against the time it was said."""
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


def limit_wait(found: JsonObj, default: int, owner_default: int, at: datetime | None = None) -> tuple[int, str]:
    """(seconds to sleep, why) after the task's last attempt, which was a limit notice (board 417): until the
    reset the notice names plus RESET_MARGIN_SECONDS; else OWNER_LIMIT_WAIT for the limit only the owner lifts
    (`owner-limit`); else the runner's LIMIT_WAIT."""
    attempts = found.get("attempts") or [{}]
    last = attempts[-1] if isinstance(attempts[-1], dict) else {}
    current = (at or datetime.now(UTC)).timestamp()
    reset = stamped(last.get("reset_utc"))
    if reset is not None and 0 < reset.timestamp() - current <= RESET_MAX_SECONDS:
        return int(reset.timestamp() - current) + RESET_MARGIN_SECONDS, f"until={reset.strftime(STAMP)}"
    if last.get("owner_limit"):
        return owner_default, "owner-limit"
    return default, ""


# A SESSION WITH NO TOKEN IS NOT AN ATTEMPT (board 424): `usage` of the session's own call, the fields that count tokens.
TOKEN_FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


def no_tokens(payload: JsonObj | None) -> bool:
    """The session ended in an error and the model got not one token: `is_error` and every token field of `usage` zero.
    `usage` is this call's (420-memory-cleanup-by-runner-8.json: usage all 0 beside total_cost_usd 3.59, the
    conversation's running total). No `usage` at all decides nothing — the attempt is judged as before."""
    if payload is None or not payload.get("is_error"):
        return False
    usage = payload.get("usage")
    if not isinstance(usage, dict) or not any(field in usage for field in TOKEN_FIELDS):
        return False
    try:
        return sum(int(usage.get(field) or 0) for field in TOKEN_FIELDS) == 0
    except (TypeError, ValueError):
        return False


def outage_wait(found: JsonObj, pause: int, window: int, at: datetime | None = None) -> str:
    """After an `auth` or `outage` attempt (board 424): `<pause> until=<UTC>` — sleep and try again —, or `over <minutes>`
    once the outage has lasted `window` seconds since its first attempt (`outage_since`): the runner stops as for a
    logged-out claude, with one question."""
    current = at or datetime.now(UTC)
    since = stamped(found.get("outage_since")) or current
    lasted = (current - since).total_seconds()
    if lasted >= window:
        return f"over {int(lasted // 60)}"
    return f"{pause} until={(current + timedelta(seconds=pause)).strftime(STAMP)}"


def is_logged_out(payload: JsonObj | None, text: str) -> bool:
    if payload is None:
        return bool(LOGGED_OUT.search(text[:2000]))
    reply = str(payload.get("result") or "")
    return bool(payload.get("is_error")) and len(reply) <= NOTICE_MAX_CHARS and bool(LOGGED_OUT.search(reply))


def cost_of(attempts: list[JsonObj]) -> float:
    highest: dict[str, float] = {}
    for index, attempt in enumerate(attempts):
        key = str(attempt.get("session_id") or f"(no session {index})")
        highest[key] = max(highest.get(key, 0.0), float(attempt.get("reported_usd", 0.0)))
    return round(sum(highest.values()), 4)


def record(found: JsonObj, output: Path, committed: bool) -> str:
    """Book one attempt. Returns `limit`, `auth`, `outage`, `failed` or "" — all but "" are not the task's attempts."""
    payload, text = read_output(output)
    limit = is_limit_notice(payload, text)
    auth = not limit and is_logged_out(payload, text or read_output(output.with_name(output.name + ".err"))[1])
    # Board 424: an error with no token is not the task's, whatever its words; with words of the login it is `auth`.
    outage = not limit and not auth and no_tokens(payload)
    reported = (payload or {}).get("total_cost_usd", 0.0)
    session = str((payload or {}).get("session_id") or "")
    found["attempts"].append({
        "utc": now(), "session_id": session, "committed": committed, "limit": limit, "auth": auth, "outage": outage,
        "reported_usd": float(reported) if isinstance(reported, (int, float)) else 0.0,
        "output": output.name,
    })
    if limit:   # board 417: when it resets, and whether only the owner lifts it
        said = notice_text(payload, text)
        reset = reset_from_text(said, datetime.now(UTC))
        found["attempts"][-1]["owner_limit"] = bool(OWNER_LIMIT.search(said))
        if reset is not None:
            found["attempts"][-1]["reset_utc"] = datetime.fromtimestamp(reset, UTC).strftime(STAMP)
    # No session id in the output (not JSON, or an error before a session existed): the next
    # attempt starts a fresh conversation rather than resuming one that may not exist.
    found["session_id"] = session
    found["cost_usd"] = cost_of(found["attempts"])
    if auth or outage:   # board 424: the outage's clock starts at its first attempt and ends with any other attempt
        found.setdefault("outage_since", found["attempts"][-1]["utc"])
        retried = int(found.get("outage_in_row", 0))
        found["outage_in_row"] = retried + 1
        if retried:   # a second in a row: the next try is a fresh conversation («No conversation found» has no token either)
            found["session_id"] = ""
        if committed:
            found["attempts_without_commit"] = 0
        return "auth" if auth else "outage"
    found.pop("outage_since", None)
    found.pop("outage_in_row", None)
    failed = not committed and not limit and session_failed(payload, text)
    retried = int(found.get("failed_in_row", 0))
    found["failed_in_row"] = retried + 1 if failed else 0
    found["attempts"][-1]["failed"] = failed
    if committed:
        found["attempts_without_commit"] = 0
    elif failed and retried < FAILED_RETRIES:
        if retried:   # failed twice in a row: the next try is a fresh conversation, not the one that keeps failing
            found["session_id"] = ""
        return "failed"
    elif not limit:
        found["attempts_without_commit"] = int(found["attempts_without_commit"]) + 1
    return "limit" if limit else ""


def session_failed(payload: JsonObj | None, text: str) -> bool:
    """A FAILED SESSION: no result at all, or an error — and, where the output says how long it ran, within
    FAILED_MAX_MS. ThinkHow 737's second attempt: «API Error … safeguards flagged this message», 13 s."""
    if payload is None:
        return not text.strip()
    took = payload.get("duration_ms")
    return bool(payload.get("is_error")) and not (isinstance(took, (int, float)) and took >= FAILED_MAX_MS)


def hollow(output: Path, seconds: float) -> str:
    payload, _ = read_output(output)
    if payload is None:
        return "no-output"
    if payload.get("is_error"):
        return "error"
    turns, took = payload.get("num_turns"), payload.get("duration_ms")
    if isinstance(turns, int) and turns <= 1:
        return "one-turn"
    if isinstance(took, (int, float)) and took < seconds * 1000:
        return "seconds"
    return ""


def get(found: JsonObj, field: str, cap: str) -> str:
    if field == "session":
        return str(found["session_id"])
    if field == "idle":
        return str(int(found["attempts_without_commit"]))
    if field == "cost":
        return f"{float(found['cost_usd']):.4f}"
    if field == "attempts":
        return str(len(found["attempts"]))
    if field == "left":
        return f"{max(0.0, float(cap) - (float(found['cost_usd']) - float(found.get('budget_from', 0.0)))):.2f}"
    raise SystemExit(f"board_state: unknown field {field!r}")


def stamped(text: object) -> datetime | None:
    try:
        return datetime.strptime(str(text), STAMP).replace(tzinfo=UTC)
    except ValueError:
        return None


def growth(found: object) -> list[tuple[datetime | None, float]]:
    """One task's attempts as (when, what the conversation's running total grew by); None — no time."""
    highest: dict[str, float] = {}
    grown: list[tuple[datetime | None, float]] = []
    attempts = found.get("attempts") if isinstance(found, dict) else None
    for index, attempt in enumerate(attempts if isinstance(attempts, list) else []):
        if not isinstance(attempt, dict):
            continue
        key = str(attempt.get("session_id") or f"(no session {index})")
        reported = attempt.get("reported_usd", 0.0)
        figure = float(reported) if isinstance(reported, (int, float)) else 0.0
        grown.append((stamped(attempt.get("utc")), max(0.0, figure - highest.get(key, 0.0))))
        highest[key] = max(highest.get(key, 0.0), figure)
    return grown


def spending(tasks: JsonObj) -> tuple[dict[str, float], float]:
    """(UTC day → what the attempts of that day cost, what attempts with no time cost) — THE DAYS."""
    days: dict[str, float] = {}
    untimed = 0.0
    for found in tasks.values():
        for when, grew in growth(found):
            if when is None:
                untimed += grew
            else:
                days[when.date().isoformat()] = days.get(when.date().isoformat(), 0.0) + grew
    return days, untimed


def daily(tasks: JsonObj, today: date, before: int = 7) -> list[str]:
    """The day in progress and the `before` days before it, newest first, each with what it cost;
    then what was spent earlier, later (a clock ahead) and with no time, when there is any (THE DAYS)."""
    days, untimed = spending(tasks)
    shown = [(today - timedelta(days=n)).isoformat() for n in range(before + 1)]
    lines = [f"доба {day} (UTC{', триває' if day == shown[0] else ''}): {days.get(day, 0.0):.2f} USD" for day in shown]
    earlier = sum(cost for day, cost in days.items() if day < shown[-1])
    later = sum(cost for day, cost in days.items() if day > shown[0])   # a clock that was ahead: said, not lost
    if earlier:
        lines.append(f"раніше за {shown[-1]}: {earlier:.2f} USD")
    if later:
        lines.append(f"пізніше за {shown[0]} (годинник ішов уперед?): {later:.2f} USD")
    if untimed:
        lines.append(f"без часу запису (старий запис), не приписано жодній добі: {untimed:.2f} USD")
    return lines


def today_utc() -> date:
    given = os.environ.get("BOARD_TODAY", "")
    return date.fromisoformat(given) if given else datetime.now(UTC).date()


EXTRA_FILE = "extra-sessions.jsonl"


def note_extra_session(state_dir: Path, task: str, tool: str, cost_usd: float) -> None:
    """Append one extra session to the books; written once, never rewritten."""
    state_dir.mkdir(parents=True, exist_ok=True)
    row = {"utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "task": task, "tool": tool,
           "cost_usd": round(float(cost_usd or 0.0), 4)}
    with (state_dir / EXTRA_FILE).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def book_extra(tasks_dir: Path, tool: str, cost_usd: float) -> None:
    """What every tool that starts a session of Claude calls after it: the session is booked to the
    task this session has in doing/ of `tasks_dir`, in that project's .claude/state/board/
    (BOARD_STATE_DIR names another directory). A board with no project's .claude/ beside it (a test
    fixture, a stray directory) is booked nowhere: no .claude/ is made for it. Best effort: a run
    never fails over its books."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import board

        tasks = Path(os.path.realpath(tasks_dir))
        named = os.environ.get("BOARD_STATE_DIR")
        if not named and not (tasks.parent / ".claude").is_dir():
            return
        state = Path(named or tasks.parent / ".claude" / "state" / "board")
        note_extra_session(state, board.in_hand(tasks), tool, cost_usd)
    except (ImportError, OSError, ValueError, TypeError, AttributeError):
        pass


def extra_rows(state_dir: Path) -> list[tuple[str, float, datetime | None]]:
    """The booked sessions: (task, what it cost, when); a broken line is stepped over."""
    rows: list[tuple[str, float, datetime | None]] = []
    try:
        lines = (state_dir / EXTRA_FILE).read_text(encoding="utf-8").splitlines()
    except OSError:
        return rows
    for line in lines:
        try:
            row = json.loads(line)
            rows.append((str(row.get("task") or ""), float(row.get("cost_usd") or 0.0), stamped(row.get("utc"))))
        except (ValueError, TypeError, AttributeError):
            continue
    return rows


def extra_sessions(state_dir: Path) -> dict[str, tuple[int, float]]:
    """task -> (how many extra sessions, what they cost); "" is the sessions started with no task."""
    found: dict[str, tuple[int, float]] = {}
    for task, cost, _ in extra_rows(state_dir):
        count, spent = found.get(task, (0, 0.0))
        found[task] = (count + 1, spent + cost)
    return found


EXTRA_DAYS = 7


def extra_week(state_dir: Path, marked: Callable[[str], bool], now: datetime | None = None) -> float:
    """THE WEEKLY SUM: the booked sessions of tasks in the last seven days (one started by hand, with
    no task, is the owner's own and is not counted), plus the own sessions of the tasks `marked` names."""
    since = (now or datetime.now(UTC)) - timedelta(days=EXTRA_DAYS)
    spent = sum(cost for task, cost, when in extra_rows(state_dir) if task and when is not None and when > since)
    for name, found in load(state_dir / "costs.json")["tasks"].items():
        if marked(name):
            spent += sum(grew for when, grew in growth(found) if when is not None and when > since)
    return round(spent, 4)


def extra_refusal(tasks_dir: Path) -> str | None:
    """Why a tool may NOT start one more session of Claude: this session has a task in doing/ of
    `tasks_dir` and THE WEEKLY SUM is at the project's cap. None — start it (no cap, under it, or a
    run by hand with no task)."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import board

        tasks = Path(os.path.realpath(tasks_dir))
        return board.extra_refusal(tasks) if board.in_hand(tasks) else None
    except (ImportError, OSError):
        return None


def extra_words(count: int, spent: float) -> str:
    return f"додаткових сесій Claude: {count} ({spent:.2f} USD)"


def report(data: JsonObj, today: date | None = None, extra: dict[str, tuple[int, float]] | None = None) -> list[str]:
    extra = extra or {}
    lines = []
    for name, found in sorted(data["tasks"].items()):
        line = (f"{name}: {float(found.get('cost_usd', 0.0)):.2f} USD, {len(found.get('attempts', []))} attempt(s), "
                f"{found.get('outcome', 'in work')}")
        lines.append(line + (f", {extra_words(*extra[name])}" if name in extra else ""))
    for name in sorted(n for n in extra if n and n not in data["tasks"]):
        lines.append(f"{name}: {extra_words(*extra[name])} (сесія з власником)")
    if "" in extra:
        lines.append(f"без задачі (запуск руками): {extra_words(*extra[''])}")
    lines.append(f"total: {float(data.get('total_cost_usd', 0.0)):.2f} USD")
    return lines + daily(data["tasks"], today or today_utc())


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print((__doc__ or "").strip(), file=sys.stderr)
        return 2
    path, command, rest = Path(argv[1]) / "costs.json", argv[2], argv[3:]
    data = load(path)
    if command == "report":
        save(path, data)
        print("\n".join(report(data, extra=extra_sessions(path.parent))))
        return 0
    if not rest:
        print(f"board_state: {command} needs a task", file=sys.stderr)
        return 2
    if command == "hollow" and len(rest) == 2:
        print(hollow(Path(rest[0]), float(rest[1])))
        return 0
    if command == "retry":
        old = data["tasks"].get(rest[0], {})
        data["tasks"][rest[0]] = {"cost_usd": old.get("cost_usd", 0.0), "attempts": old.get("attempts", []),
                                  "budget_from": old.get("budget_from", 0.0)}
    found = entry(data, rest[0])
    if command in ("begin", "retry"):
        pass
    elif command == "forget":
        found["session_id"] = ""
    elif command == "restall":
        retried = int(found.get("restalls", 0))
        if retried < STALL_RETRIES:
            found.update(restalls=retried + 1, attempts_without_commit=0, session_id="")
        print("retry" if retried < STALL_RETRIES else "park")
    elif command == "rebudget":
        found["budget_from"] = float(found["cost_usd"])
    elif command == "record" and len(rest) == 3:
        note = record(found, Path(rest[1]), rest[2] == "1")
        if note:
            print(note)
    elif command == "get" and len(rest) >= 2:
        print(get(found, rest[1], rest[2] if len(rest) > 2 else "0"))
        return 0
    elif command == "limit-wait" and len(rest) == 3:
        seconds, why = limit_wait(found, int(rest[1]), int(rest[2]))
        print(f"{seconds} {why}".rstrip())
        return 0
    elif command == "outage-wait" and len(rest) == 3:
        print(outage_wait(found, int(rest[1]), int(rest[2])))
        return 0
    elif command == "finish" and len(rest) == 2:
        found["outcome"], found["finished_utc"] = rest[1], now()
    else:
        print(f"board_state: cannot {command} {' '.join(rest)}", file=sys.stderr)
        return 2
    save(path, data)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
