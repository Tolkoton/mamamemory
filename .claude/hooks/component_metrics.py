#!/usr/bin/env python3
"""component_metrics.py — what every hook, gate check, critic and tester costs and what it catches, no model (board 507).

    python3 .claude/hooks/component_metrics.py table [--project DIR ...] (--days 30 | --from DATE --to DATE) [--json]
    python3 .claude/hooks/component_metrics.py proposal [--project DIR ...] (--days 30 | --from DATE --to DATE)

WHY. The owner, 2026-11-29, engine session engine-27, took the research's advice into the board: every component of a
harness has a switch, a rule no sensor fired on for 30 days is a candidate to go, a component without which the result
is no worse is removed («build to delete»), and a sensor's message must say how to fix — or the agent steps on it again.
Before this nobody counted what fires: only one-off measurements (710 critic rounds, 78 % REVISE; the tester and the
test-manager 53 % of mamamemory's working time). This is the standing counter, with a price and with what was caught.

THE RECORD is what is already written — no new ledger: the project's session transcripts (the session's own file and
its subagents', `<session>/subagents/agent-*.jsonl` with `agent-*.meta.json` naming the agent's type), read for the
window [since, until):
  - a HOOK fired: a Stop / SubagentStop block (`hook_blocking_error`, the command named), a PreToolUse refusal (a tool
    result `PreToolUse:<Tool> hook error: [command]: …`). Its runs and time where the CLI records them: every Stop
    attempt lists each Stop hook with its `durationMs` (`stop_hook_summary`); elsewhere the runs are «—».
  - a GATE CHECK fired: its heading (`TESTS FAILED` …) or its `[kind/code]` stands in a block of verify-on-stop.
  - an AGENT ran: one subagent transcript whose type is an engine agent (`.claude/agents/*.md`); its time is its first
    to its last record, its dollars its messages' usage at `prices.json` (weekly_metrics.py, board 506).
    Its answer — the last text, or the `SubagentHandback` message — FOUND something when it is not a pass:
    overseer / reader `"verdict": "BLOCK" | "ADR_REQUIRED" | "ESCALATE"`; a critic `…CRITIC_REVISE | BLOCK | ESCALATE`;
    the simplifier a non-empty JSON list; the slice-tester a ruling `test_right` (the builder's objection fails: the
    code must change); the user-walker `GAVE_UP`. The test-manager and the business-analyst decide, they do not sense:
    their «спіймано» is «—».

CAUGHT, for a gate check, a Stop hook and an agent: after its block or its finding the session wrote an ARTIFACT —
for a hook or a gate check before the session's next stop attempt (and before its own next block), for an agent before
its own next run started after it returned (the overseer's re-audit, the critic's next round; a critic run in
parallel does not close the window) or the second stop attempt after it returned,
whichever comes first: the protocol ends the turn on a verdict and the Stop hook relays it, so the fix comes after
that first stop. An artifact is a file that is not an explanation; an explanation is a task card or report, a ledger, a journal, PROGRESS, the lesson queue, `.claude/state/`
or a file outside the project; for the reader the report and the documents it read are the artifact. Writes are the
Edit / Write / MultiEdit / NotebookEdit calls and a Bash command's evident targets (`>`/`>>`, `tee`, `sed -i`, the
destination of `cp`/`mv`, and — when inline code writes (`open(…, "w")`, `write_text`) — every quoted path in it, read
from the directory a leading `cd` moves to). A path built at run time is not seen. A refusal (PreToolUse, a SubagentStop record) is itself the catch: the act did
not happen. overseer_stop.py and format-on-edit.sh are plumbing — the overseer's verdict is the overseer's catch — and so is `gate:crashed` (the gate itself failed).

A REPEAT: the same hook or gate check blocked one session three times or more in a row — no stop attempt it let
through and no call of the same tool it let through in between. Two in a row is not a repeat. The message is shown:
a message that does not teach is a candidate for a new text.

NOTHING IS SWITCHED OFF OR REMOVED (Article 7: a check firing often is no reason to weaken it, and its silence is no
proof it is idle). A component with nothing caught in the window is a CANDIDATE, shown to the owner as one item in
`tasks/proposed/` with its numbers; the perimeter — block-dangerous.sh, protect-paths.sh, park-ask-gated.py,
auto-approve-web.py, the gate's protected-file checks — is in the table and never a candidate: it stands against
rare events. Where it is read: `/maintain`'s report once a month (`maintain.py report` calls `section`). Read-only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import weekly_metrics

SECTION = "## Компоненти за 30 днів"
MANUAL = "python3 .claude/hooks/component_metrics.py"
REPEAT = 3
PERIMETER = frozenset({"block-dangerous.sh", "protect-paths.sh", "park-ask-gated.py", "auto-approve-web.py",
                       "gate:GUARDED FILE", "gate:protected/changed", "gate:protected/reverted"})
PLUMBING = frozenset({"overseer_stop.py", "format-on-edit.sh", "gate:crashed"})
DECIDERS = frozenset({"test-manager", "business-analyst"})
HEADINGS = ("TESTS FAILED", "LINT FAILED", "TYPECHECK FAILED", "GATE ESCALATION", "CONVERSATION MODEL",
            "SHARED TREE NOT SPLIT", "INSTALL NOT YET COMMITTED", "GUARDED FILE", "TOOL VERSION", "BYPASS GUARD",
            "DELETE GUARD")
CODE = re.compile(r"\[((?:baseline|bypass|delete|docs|protected|simplify|sketch|tests|tools)/[a-z][a-z-]+)\]")
CODE_IN_SOURCE = re.compile(r'"((?:baseline|bypass|delete|docs|protected|simplify|sketch|tests|tools)/[a-z][a-z-]+)"')
TOOL_ERROR = re.compile(r"^PreToolUse:(\w+) hook error: (?:\[(.*?)\]: )?")
SCRIPT = re.compile(r"hooks/([\w.-]+\.(?:py|sh))\"?(?:\s+([a-z][\w-]*))?")
REQUEST_GUARDS = {"TESTING_REQUEST": "testing.py guard", "OVERSEER_REQUEST": "overseer_verdict.py guard",
                  "READER_REQUEST": "reader.py guard"}    # a refusal of an agent's start that names no command
NUMBERED = re.compile(r"^command hook (\d+)$")
EDITORS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})
EXPLANATION = re.compile(r"^(tasks/|\.claude/state/|\.engine/(overseer|journal|reader|testing|maintain)/"
                         r"|\.engine/(PROGRESS|lesson-queue|engine-feedback|rule-proposals)\.md$)|(^|/)report\.md$")
READER_RECORDS = re.compile(r"^(\.claude/state/|\.engine/(overseer|journal|reader|testing)/)")
PATHLIKE = re.compile(r"^(?:[\w.~+-]+/)*[\w.+-]+\.\w+$|^(?:[\w.~+-]+/)+[\w.+-]+$")
BASH_TARGETS = (re.compile(r"(?<![-=>])>>?\s*['\"]?([^\s'\"|;&<>()]+)"), re.compile(r"\btee\s+(?:-a\s+)?['\"]?([^\s'\"|;&]+)"),
                re.compile(r"\bsed\s+-i\S*\s+(?:-e\s+)?(?:'[^']*'|\"[^\"]*\"|\S+)\s+([^\s|;&]+)"),
                re.compile(r"Path\(\s*['\"]([^'\"]+)['\"]\s*\)\s*\.\s*write_(?:text|bytes)"),
                re.compile(r"open\(\s*['\"]([^'\"]+)['\"]\s*,\s*['\"][wa]"),
                re.compile(r"\b(?:cp|mv|install)\s+(?:-\w+\s+)*['\"]?[^\s'\"|;&]+['\"]?\s+['\"]?([^\s'\"|;&]+)"))
INLINE_WRITE = re.compile(r"open\([^)]*,\s*['\"][wa]['\"]|\.write_text\(|\.write_bytes\(|os\.replace\(")
QUOTED = re.compile(r"['\"]([^'\"\s]+)['\"]")
LEADING_CD = re.compile(r"^\s*cd\s+['\"]?([^\s'\";&]+)['\"]?\s*&&")
VERDICT = re.compile(r'"verdict"\s*:\s*"([A-Z_]+)"|\b(?:OVERSEER|READER)_(PASS|BLOCK|ADR_REQUIRED|ESCALATE)\b')
CRITIC = re.compile(r"\b(?:[A-Z]+_)?CRITIC_(PASS|REVISE|BLOCK|ESCALATE)\b|\bVerdict:\W*([A-Z_]+)")


# ------------------------------------------------------------------ what an agent found


def answer_found(agent: str, text: str) -> bool | None:
    """Did the agent's answer find something? None: the agent decides, it does not sense."""
    if agent in DECIDERS:
        return None
    if agent in ("overseer", "reader"):
        hit = VERDICT.search(text)
        return hit is not None and (hit.group(1) or hit.group(2)) != "PASS"
    if agent.endswith("critic"):
        hit = CRITIC.search(text)
        return hit is not None and "PASS" not in (hit.group(1) or hit.group(2) or "")
    if agent == "simplifier":
        return listed(text)
    if agent == "slice-tester":
        return '"test_right"' in text or "verdict: test_right" in text
    if agent == "user-walker":
        return "GAVE_UP" in text
    return False


def listed(text: str) -> bool:
    """The simplifier's answer is a JSON list of findings: a non-empty one found something."""
    body = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        found = json.loads(body)
    except ValueError:
        return False
    return isinstance(found, list) and bool(found)


def is_artifact(path: str, component: str) -> bool:
    """A written file that is the work, not its explanation (relative to the project; '' — outside it)."""
    if not path or path.startswith("/"):
        return False
    if component == "reader":                         # what it read: the report and the documents, never a new card
        return not READER_RECORDS.match(path) and (not path.startswith("tasks/") or path.endswith("report.md"))
    return not EXPLANATION.search(path)


def bash_writes(command: str) -> list[str]:
    """The evident targets of a shell command's writes; a path in a variable is not seen."""
    found = []
    for pattern in BASH_TARGETS:
        found += [m.group(1) for m in pattern.finditer(command) if PATHLIKE.match(m.group(1)) and not m.group(1).startswith("/dev/")]
    if INLINE_WRITE.search(command):                  # inline code that writes: its path is often in a variable
        found += [q for q in QUOTED.findall(command) if PATHLIKE.match(q) and q not in found]
    return found


# ------------------------------------------------------------------ one session


@dataclass
class Event:
    at: int                          # the record's place in the session's own file
    when: float
    names: set[str]                  # a Stop attempt can be blocked by several hooks and gate checks at once
    text: str = ""
    tool: str = ""                   # a PreToolUse refusal: the tool refused
    stop: bool = False               # a block at a Stop attempt


@dataclass
class Row:
    name: str
    kind: str                        # perimeter | check | guard | plumbing | decider
    runs: int = 0
    runs_known: bool = False
    fired: int = 0
    seconds: float = 0.0
    seconds_known: bool = False
    usd: float = 0.0
    caught: int | None = 0

    def price(self) -> str:
        if self.caught is None or not self.caught:
            return "—"
        return f"${self.usd / self.caught:,.2f}"


@dataclass
class Found:
    rows: dict[str, Row] = field(default_factory=dict)
    repeats: list[dict[str, Any]] = field(default_factory=list)
    sessions: int = 0

    def row(self, name: str, kind: str) -> Row:
        if name not in self.rows:
            self.rows[name] = Row(name, kind)
        return self.rows[name]


def hook_name(command: str, body: str = "") -> str:
    hit = SCRIPT.search(command) or SCRIPT.search(body)
    if not hit:
        return "(unattributed)"
    sub = hit.group(2) if hit.group(2) in ("guard", "record", "hook", "stuck") else ""
    return f"{hit.group(1)} {sub}".strip()


def hook_kind(name: str, event: str) -> str:
    script = name.split()[0]
    if script in PERIMETER or name in PERIMETER:
        return "perimeter"
    if script in PLUMBING:
        return "plumbing"
    return "check" if event == "Stop" or name.startswith("gate:") else "guard"


def gate_codes(body: str) -> set[str]:
    crashed = {"gate:crashed"} if "gate.py crashed" in body else set()
    return crashed | {f"gate:{h}" for h in HEADINGS if h in body} | {f"gate:{c}" for c in CODE.findall(body)}


def text_of(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(text_of(c.get("text", c.get("content", ""))) if isinstance(c, dict) else str(c) for c in content)
    return ""


def parse(line: bytes) -> dict[str, Any] | None:
    try:
        record = json.loads(line)
    except ValueError:
        return None
    return record if isinstance(record, dict) else None


def records(path: Path) -> list[dict[str, Any]]:
    try:
        with path.open("rb") as handle:
            return [r for r in map(parse, handle) if r is not None]
    except OSError:
        return []


@dataclass
class Session:
    blocks: list[Event] = field(default_factory=list)       # hook blocks and refusals
    stops: list[tuple[int, bool]] = field(default_factory=list)   # (place, blocked) of every Stop attempt
    allowed: list[tuple[int, str]] = field(default_factory=list)  # (place, tool) of a call no hook refused
    writes: list[tuple[int, str]] = field(default_factory=list)   # (place, project-relative path or '')
    times: list[float] = field(default_factory=list)


def relative_dir(target: str, cwd: str) -> str:
    """The directory a leading `cd` moves to."""
    return str(Path(cwd) / Path(target).expanduser())


def relative(root: Path, raw: str, cwd: str) -> str:
    raw = str(Path(raw).expanduser()) if raw.startswith("~") else raw
    path = Path(raw) if raw.startswith("/") else Path(cwd or root) / raw
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except (ValueError, OSError):
        return ""


class Reader:
    """The session's own file: blocks, Stop attempts, allowed calls and writes, in order. `stop_hooks`: the Stop hooks
    of settings.json in order — some CLI versions name a hook in the summary only «command hook N»."""

    def __init__(self, root: Path, since: float, until: float, found: Found, stop_hooks: list[str]) -> None:
        self.root, self.since, self.until, self.found, self.stop_hooks = root, since, until, found, stop_hooks
        self.session = Session()
        self.tools: dict[str, str] = {}
        self.pending: list[Event] = []

    def read(self, path: Path) -> Session:
        for at, record in enumerate(records(path)):
            times = self.session.times
            when = weekly_metrics.epoch(record.get("timestamp")) or (times[-1] if times else 0.0)
            times.append(when)
            inside = self.since <= when < self.until
            attachment = record.get("attachment")
            if isinstance(attachment, dict) and attachment.get("type") == "hook_blocking_error":
                self.on_block(at, when, attachment, inside)
            elif record.get("subtype") == "stop_hook_summary":
                self.on_stop(at, record, inside)
            else:
                self.flush()
                self.on_message(at, when, record, inside)
        self.flush()
        return self.session

    def flush(self) -> None:
        self.session.blocks += self.pending
        self.pending = []

    def on_block(self, at: int, when: float, attachment: dict[str, Any], inside: bool) -> None:
        raw = attachment.get("blockingError")
        block: dict[str, Any] = raw if isinstance(raw, dict) else {}
        body = str(block.get("blockingError", ""))
        event = str(attachment.get("hookEvent", ""))
        command = str(attachment.get("command") or block.get("command") or "")
        name = self.numbered(command) if event == "Stop" and NUMBERED.match(command) else hook_name(command, body)
        names = {name} | (gate_codes(body) if name.startswith("verify-on-stop") else set())
        if not inside:
            return
        self.pending.append(Event(at, when, names, body, stop=event == "Stop"))
        for n in names:
            self.found.row(n, hook_kind(n, event)).fired += 1

    def on_stop(self, at: int, record: dict[str, Any], inside: bool) -> None:
        stop_events = [e for e in self.pending if e.stop]
        if stop_events:                                   # one Stop attempt blocked by several hooks: one event
            self.session.blocks.append(Event(stop_events[0].at, stop_events[0].when, set().union(*(e.names for e in stop_events)),
                                             "\n".join(e.text for e in stop_events), stop=True))
        self.pending = [e for e in self.pending if not e.stop]
        self.flush()
        self.session.stops.append((at, bool(record.get("hookErrors"))))
        for info in record.get("hookInfos") or [] if inside else []:
            self.count_run(info)

    def numbered(self, command: str) -> str:
        """«command hook N»: the N-th Stop hook of settings.json."""
        hit = NUMBERED.match(command)
        n = int(hit.group(1)) if hit else 0
        return self.stop_hooks[n - 1] if 0 < n <= len(self.stop_hooks) else "(unattributed)"

    def count_run(self, info: dict[str, Any]) -> None:
        command = str(info.get("command", ""))
        name = self.numbered(command) if NUMBERED.match(command) else hook_name(command)
        if name == "(unattributed)":
            return
        row = self.found.row(name, hook_kind(name, "Stop"))
        row.runs, row.runs_known = row.runs + 1, True
        if isinstance(info.get("durationMs"), (int, float)):
            row.seconds, row.seconds_known = row.seconds + info["durationMs"] / 1000, True

    def on_message(self, at: int, when: float, record: dict[str, Any], inside: bool) -> None:
        cwd = str(record.get("cwd") or "")
        for part in parts(record):
            if part.get("type") == "tool_use":
                self.on_use(at, part, cwd)
            elif part.get("type") == "tool_result":
                self.on_result(at, when, part, inside)

    def on_use(self, at: int, part: dict[str, Any], cwd: str) -> None:
        tool, data = str(part.get("name")), part.get("input") or {}
        self.tools[str(part.get("id"))] = tool
        if tool in EDITORS:
            raw = str(data.get("file_path") or data.get("notebook_path") or "")
            self.session.writes.append((at, relative(self.root, raw, cwd)))
        elif tool == "Bash":
            command = str(data.get("command", ""))
            moved = LEADING_CD.match(command)
            here = relative_dir(moved.group(1), cwd or str(self.root)) if moved else cwd
            self.session.writes += [(at, relative(self.root, t, here)) for t in bash_writes(command)]

    def on_result(self, at: int, when: float, part: dict[str, Any], inside: bool) -> None:
        body = text_of(part.get("content"))
        hit = TOOL_ERROR.match(body)
        tool = self.tools.get(str(part.get("tool_use_id")), "")
        if hit and inside:
            name = hook_name(hit.group(2) or "", body)
            if name == "(unattributed)":
                name = next((n for word, n in REQUEST_GUARDS.items() if word in body), name)
            elif f"{name} guard" in self.found.rows:            # the script named in the text: its PreToolUse guard
                name = f"{name} guard"
            self.session.blocks.append(Event(at, when, {name}, body[hit.end():], tool=hit.group(1)))
            self.found.row(name, hook_kind(name, "PreToolUse")).fired += 1
        elif not hit and tool:
            self.session.allowed.append((at, tool))


def window_end(session: Session, at: int, after_own_stop: bool) -> int:
    """The place of the next Stop attempt after `at` (a Stop block: after its own attempt's summary)."""
    later = [s for s, _ in session.stops if s > at]
    if after_own_stop:
        later = later[1:]
    return later[0] if later else len(session.times)


def wrote_artifact(session: Session, start: int, end: int, component: str) -> bool:
    return any(start < at < end and is_artifact(path, component) for at, path in session.writes)


def count_block_catches(session: Session, found: Found) -> None:
    for i, event in enumerate(session.blocks):
        end = window_end(session, event.at, event.stop)
        for name in event.names:
            row = found.rows[name]
            nxt = next((e.at for e in session.blocks[i + 1:] if name in e.names), end)
            if row.kind in ("perimeter", "guard") or (row.kind == "check" and wrote_artifact(session, event.at, min(end, nxt), name)):
                row.caught = (row.caught or 0) + 1


class Streaks:
    """Runs of blocks of one hook or gate check in one session; a run ends where the component let something through."""

    def __init__(self, sid: str, found: Found) -> None:
        self.sid, self.found = sid, found
        self.streak: dict[str, list[Event]] = {}
        self.tool_of: dict[str, str] = {}

    def close(self, names: list[str]) -> None:
        for name in names:
            run = self.streak.pop(name, [])
            if len(run) >= REPEAT:
                self.found.repeats.append({"component": name, "session": self.sid, "times": len(run), "day": day(run[0].when),
                                           "text": usual(run)})

    def block(self, item: Event) -> None:
        if item.stop:                                   # a Stop attempt each Stop hook not in it let through
            self.close([n for n in self.streak if n not in item.names and n not in self.tool_of])
        for name in (n for n in item.names if hook_kind(n, "Stop") != "plumbing"):
            self.streak.setdefault(name, []).append(item)
            if item.tool:
                self.tool_of[name] = item.tool

    def clean_stop(self) -> None:
        self.close([n for n in self.streak if n not in self.tool_of])

    def call(self, tool: str) -> None:
        self.close([n for n, t in self.tool_of.items() if t == tool and n in self.streak])


def find_repeats(session: Session, sid: str, found: Found) -> None:
    """Three or more blocks in a row of one hook or gate check, nothing of the same kind let through between them."""
    timeline: list[tuple[int, int, Any]] = [(e.at, 0, e) for e in session.blocks]
    timeline += [(at, 1, None) for at, blocked in session.stops if not blocked]
    timeline += [(at, 2, tool) for at, tool in session.allowed]
    streaks = Streaks(sid, found)
    for _, what, item in sorted(timeline, key=lambda t: (t[0], t[1])):
        if what == 0:
            streaks.block(item)
        elif what == 1:
            streaks.clean_stop()
        else:
            streaks.call(item)
    streaks.close(list(streaks.streak))


def usual(run: list[Event]) -> str:
    """The message the run repeated most often (its last one may be the one that finally changed)."""
    said = [first_lines(e.text) for e in run]
    return max(dict.fromkeys(said), key=said.count)


def first_lines(text: str, limit: int = 300) -> str:
    """The message as the agent read it: its first line and the lines that say what failed (a suite's «ok» lines
    say nothing)."""
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    told = lines[:1] + [line for line in lines[1:] if not line.startswith("ok ")][:3]
    flat = " ".join(told)
    return flat[:limit] + ("…" if len(flat) > limit else "")


# ------------------------------------------------------------------ agents


def parts(record: dict[str, Any]) -> list[dict[str, Any]]:
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    return [p for p in content if isinstance(p, dict)] if isinstance(content, list) else []


def agent_answer(recs: list[dict[str, Any]]) -> str:
    """The agent's last text, or the message of its `SubagentHandback`."""
    last = ""
    for part in (p for r in recs if r.get("type") == "assistant" for p in parts(r)):
        if part.get("type") == "text" and str(part.get("text", "")).strip():
            last = str(part["text"])
        elif part.get("type") == "tool_use" and part.get("name") == "SubagentHandback":
            last = str((part.get("input") or {}).get("message", ""))
    return last


def agent_cost(path: Path, prices: dict[str, Any]) -> float:
    messages: dict[tuple[str, str], tuple[float, str, Any]] = {}
    try:
        with path.open("rb") as handle:
            for line in (x for x in handle if b'"usage"' in x):
                weekly_metrics._keep_usage(line, messages)
    except OSError:
        return 0.0
    return sum(weekly_metrics.message_cost(model, usage, prices) or 0.0 for _, model, usage in messages.values()
               if not model.startswith("<"))


@dataclass
class Run:
    agent: str
    path: Path
    answer: str
    first: float
    last: float
    back: int = 0                    # the place in the session's own file where the run returned
    start: int = 0                   # … and where it started


def place(session: Session, when: float) -> int:
    return next((i for i, t in enumerate(session.times) if t >= when), len(session.times))


def agent_runs(main: Path, session: Session, engine_agents: set[str]) -> list[Run]:
    """Every run of an engine agent in the session, wherever it fell; placed where it returned."""
    runs = []
    for meta_path in sorted((main.parent / main.stem / "subagents").glob("*.meta.json")):
        try:
            agent = str(json.loads(meta_path.read_text(encoding="utf-8")).get("agentType", ""))
        except (OSError, ValueError):
            continue
        if agent not in engine_agents:
            continue
        path = meta_path.with_name(meta_path.name.removesuffix(".meta.json") + ".jsonl")
        recs = records(path)
        stamps = [t for t in (weekly_metrics.epoch(r.get("timestamp")) for r in recs) if t is not None]
        if stamps:
            run = Run(agent, path, agent_answer(recs), min(stamps), max(stamps))
            run.back = place(session, run.last)
            run.start = place(session, run.first)
            runs.append(run)
    return runs


def read_agents(runs: list[Run], session: Session, since: float, until: float, prices: dict[str, Any],
                found: Found) -> None:
    for run in runs:
        if not since <= run.last < until:
            continue
        row = found.row(run.agent, "decider" if run.agent in DECIDERS else "check")
        row.runs, row.runs_known = row.runs + 1, True
        row.seconds, row.seconds_known = row.seconds + run.last - run.first, True
        row.usd += agent_cost(run.path, prices)
        if not answer_found(run.agent, run.answer):
            continue
        row.fired += 1
        again = min((r.start for r in runs if r.agent == run.agent and r.first > run.last), default=len(session.times))
        relayed = window_end(session, run.back - 1, True)       # the stop that relays the verdict, then the next one
        if wrote_artifact(session, run.back - 1, min(again, relayed), run.agent):
            row.caught = (row.caught or 0) + 1


# ------------------------------------------------------------------ a project


def engine_agent_names(root: Path) -> set[str]:
    return {p.stem for p in (root / ".claude/agents").glob("*.md")} - {"critic-core"}


def wired_hooks(root: Path) -> list[tuple[str, str]]:
    """(name, event) of every hook in the project's settings.json; SessionStart runs every session and is left out."""
    try:
        hooks = json.loads((root / ".claude/settings.json").read_text(encoding="utf-8")).get("hooks", {})
    except (OSError, ValueError):
        return []
    out: list[tuple[str, str]] = []
    for event, groups in ((e, g) for e, g in hooks.items() if e != "SessionStart"):
        named = [hook_name(str(h.get("command", ""))) for group in groups for h in group.get("hooks", [])]
        out += [(n, event) for n in dict.fromkeys(named)]
    return out


def gate_universe(root: Path) -> set[str]:
    codes = {f"gate:{h}" for h in HEADINGS}
    for path in (root / ".claude/hooks").glob("*.py"):
        try:
            codes |= {f"gate:{c}" for c in CODE_IN_SOURCE.findall(path.read_text(encoding="utf-8", errors="replace"))}
        except OSError:
            continue
    return codes


def every_component(root: Path, found: Found, wired: list[tuple[str, str]], agents: set[str]) -> None:
    """A row for everything that could fire, so that silence shows: wired hooks, the gate's checks, engine agents."""
    for name, event in wired:
        if name != "(unattributed)":
            found.row(name, hook_kind(name, event))
    for code in gate_universe(root) if any(n.startswith("verify-on-stop") for n in found.rows) else set():
        found.row(code, hook_kind(code, "Stop"))
    for agent in sorted(agents):
        found.row(agent, "decider" if agent in DECIDERS else "check")


def measure(root: Path, since: float, until: float, prices: dict[str, Any] | None = None) -> Found:
    prices = prices or weekly_metrics.load_prices()
    found = Found()
    agents = engine_agent_names(root)
    wired = wired_hooks(root)
    every_component(root, found, wired, agents)
    stop_hooks = [name for name, event in wired if event == "Stop"]
    folder = weekly_metrics.transcripts_dir(root)
    for main in sorted(folder.glob("*.jsonl")) if folder.is_dir() else []:
        if not weekly_metrics._has_record_in(main, since, until) and not _subagent_in(main, since, until):
            continue
        found.sessions += 1
        session = Reader(root, since, until, found, stop_hooks).read(main)
        count_block_catches(session, found)
        find_repeats(session, main.stem, found)
        read_agents(agent_runs(main, session, agents), session, since, until, prices, found)
    for row in found.rows.values():
        if row.kind in ("plumbing", "decider"):
            row.caught = None
    return found


def _subagent_in(main: Path, since: float, until: float) -> bool:
    return any(weekly_metrics._has_record_in(p, since, until) for p in (main.parent / main.stem / "subagents").glob("*.jsonl"))


def candidates(found: Found) -> list[Row]:
    """Nothing caught in the window; never the perimeter, the plumbing or a decider."""
    return [r for r in found.rows.values() if r.kind in ("check", "guard") and not r.caught]


# ------------------------------------------------------------------ text


KIND_WORDS = {"perimeter": "периметр", "check": "перевірка", "guard": "запобіжник", "plumbing": "службовий", "decider": "рішення"}


def hours(row: Row) -> str:
    return f"{row.seconds / 3600:.1f}" if row.seconds_known else "—"


def table_lines(found: Found) -> list[str]:
    head = ["| компонент | вид | запуски | спрацювань | години | долари | спіймано | ціна одного спійманого |",
            "|---|---|---|---|---|---|---|---|"]
    order = {"check": 0, "decider": 1, "guard": 2, "plumbing": 3, "perimeter": 4}
    rows = sorted((r for r in found.rows.values() if r.runs or r.fired), key=lambda r: (order[r.kind], -r.usd, -r.fired, r.name))
    return head + [f"| `{r.name}` | {KIND_WORDS[r.kind]} | {r.runs if r.runs_known else '—'} | {r.fired} | {hours(r)} | "
                   f"${r.usd:,.2f} | {'—' if r.caught is None else r.caught} | {r.price()} |" for r in rows]


def day(stamp: float) -> str:
    return datetime.fromtimestamp(stamp, UTC).strftime("%Y-%m-%d")


def section(found: Found, since: float, until: float) -> list[str]:
    silent = candidates(found)
    lines = [(f"Вікно {day(since)} → {day(until)}, сесій: {found.sessions}. Написано `{MANUAL} table`; моделі не кличе. "
              "«Спіймано» — після блоку чи знахідки сесія змінила артефакт (код, тест, контракт), не лише пояснення; "
              "відмова запобіжника — сама по собі спіймане. Долари — оцінка за `prices.json`."), "", *table_lines(found), "",
             "Компонент, що не запускався і не спрацював жодного разу, у таблиці не стоїть — він у списку нижче.", "",
             "**0 спійманого за вікно** (кандидати для власника; периметр сюди не потрапляє ніколи):", ""]
    lines += [f"- `{r.name}` — {KIND_WORDS[r.kind]}, спрацювань {r.fired}, ${r.usd:,.2f}" for r in silent] or ["- немає"]
    lines += ["", f"**Повторні блоки** (той самий hook чи перевірка gate {REPEAT}+ рази поспіль в одній сесії):", ""]
    lines += [f"- `{r['component']}` ×{r['times']}, сесія {r['session'][:8]}, {r['day']}: «{r['text']}»" for r in found.repeats] or ["- немає"]
    lines += ["", ("Нічого не вимкнено і не прибрано (Article 7): кандидати й нові тексти повідомлень — одним пунктом у "
                   f"`tasks/proposed/` (`{MANUAL} proposal`), вирішує власник.")]
    return lines


def numbers(row: Row) -> str:
    return f"`{row.name}` (запусків {row.runs if row.runs_known else '—'}, спрацювань {row.fired}, ${row.usd:,.2f})"


def proposal_text(projects: list[tuple[str, Found]], since: float, until: float) -> str:
    """One item for the owner: what fired and caught nothing (the costly ones first), what never fired, the repeats."""
    out = [f"Лічильник компонентів (board 507), вікно {day(since)} → {day(until)}. Нічого не вимкнено: вирішуєте ви."]
    for name, found in projects:
        silent = candidates(found)
        idle = sorted((r for r in silent if r.fired or r.runs), key=lambda r: -r.usd)
        never = [r.name for r in silent if not (r.fired or r.runs)]
        out.append(f"\n{name}, працювали й нічого не спіймали: " + ("; ".join(map(numbers, idle)) or "немає") + ".")
        out.append(f"{name}, жодного запуску чи спрацювання ({len(never)}): " + (", ".join(f"`{n}`" for n in never) or "немає") + ".")
        out += [f"{name}: повтор `{r['component']}` ×{r['times']} в одній сесії ({r['session'][:8]}, {r['day']}) — повідомлення «{r['text'][:200]}» не вчить; "
                "новий текст має казати, що зробити." for r in found.repeats]
    return "\n".join(out)


def window(args: argparse.Namespace) -> tuple[float, float]:
    if args.since:
        start = datetime.combine(date.fromisoformat(args.since), datetime.min.time(), UTC)
        end = datetime.combine(date.fromisoformat(args.until), datetime.min.time(), UTC)
        return start.timestamp(), end.timestamp()
    end = datetime.combine(datetime.now(UTC).date() + timedelta(days=1), datetime.min.time(), UTC)
    return (end - timedelta(days=args.days)).timestamp(), end.timestamp()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("command", choices=("table", "proposal"))
    parser.add_argument("--project", action="append", default=[])
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--from", dest="since")
    parser.add_argument("--to", dest="until")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if bool(args.since) != bool(args.until):
        parser.error("--from and --to go together")
    since, until = window(args)
    roots = [Path(p).expanduser().resolve() for p in args.project] or [Path.cwd()]
    measured = [(root.name, measure(root, since, until)) for root in roots]
    if args.command == "proposal":
        print(proposal_text(measured, since, until))
        return 0
    if args.json:
        print(json.dumps({n: {"sessions": f.sessions, "rows": [vars(r) for r in f.rows.values()], "repeats": f.repeats}
                          for n, f in measured}, ensure_ascii=False, indent=1))
        return 0
    for name, found in measured:
        print(f"# {name}\n")
        print("\n".join(section(found, since, until)) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
