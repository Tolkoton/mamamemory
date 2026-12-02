#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Stop hook: auto-trigger an overseer 12-check audit on unit completion.

Redesign of the abandoned bash `overseer-on-stop.sh`. The bash hook reconstructed
the last assistant message by parsing the transcript JSONL named in the Stop
envelope — but the transcript is flushed asynchronously, so the hook raced the
writer and read a stale or empty turn (anthropics/claude-code#15813).

Claude Code now ships the finished turn's text directly on the Stop envelope as
`last_assistant_message` (field probe PASS, 2026-05-22 — see
.engine/artifacts/spikes/auto-overseer-redesign-2026-05-22.md). This hook reads that
field for the *completion text* and consults the transcript only for the
*structural tool-use signal*, which is a stable historical record by the time
Stop fires.

TRIGGER — both signals required:
  1. text sentinel: `=== UNIT N COMPLETE ===` on its own line in the message.
  2. tool signal:   in the current turn, an Edit/Write/MultiEdit on a code
                    path (configured via SOURCE_DIRS / CODE_EXTENSIONS in
                    .claude/project.env) — or a code path that differs in the
                    TREE from what the last audit request saw, whichever tool
                    wrote it (a shell command, a script), or a commit of the
                    open task whose working code no PASS saw (check-close's
                    rule, mode.open_task_unaudited, board 411; not while the
                    last request's verdict is a BLOCK on that same tree) — AND
                    a Bash verification command (configured via CHECK_CMDS,
                    or built-in broad default).

A CLAIM NOT TAKEN IS ANSWERED (board 411). ThinkHow 737 claimed a unit that changed only tests/
and scripts/ (outside SOURCE_DIRS) and waited for an audit that never came, committing nothing.
A sentinel the hook does not take now gets one block naming why — no working code to audit (commit
it; a task with no working code closes through the reader), a BLOCK on the same code (fix first),
no verification command (run it) — once per reason, HEAD and conversation (`.claim_refused`).

A CLAIM MID-TURN IS ANSWERED TOO (board 1791). The hook reads only the turn's last message; a sentinel
written earlier in the turn, the turn then going on with tools and ending on other text, was never seen
(task 124 cost a second runner attempt). The transcript's text blocks of the turn show it: one block,
"repeat the sentinel as the last line" (`.sentinel_unseen`).

A REPEATED CLAIM ON NEW CODE IS AUDITED (board 319). The guard against a re-fire compared the message text
alone, project-wide: in mamamemory the bare `=== UNIT 1 COMPLETE ===` was audited once, and every later bare
claim, on new code too, was "already audited" and passed in silence (≈703 minutes stuck in four episodes). The
digest now holds the tree; an identical claim on an identical tree gets "CLAIM NOT TAKEN" with that request's id.

RECURSION GUARDS — per-branch, by design:
  - Audit request    — `.claude/state/overseer/.last_audit_sha`, the SHA of the last message whose
                       claim was answered TOGETHER WITH the tree it stood on (board 319); the same
                       message does not claim twice on the same tree, and is told so once.
  - Typed markers    — `.claude/state/overseer/.last_continue_sha`, the SHA of the last message
                       that was told its typed `OVERSEER_PASS` / `OVERSEER_REQUEST` means nothing.
  - Halt markers (BLOCK / ESCALATE / ADR_REQUIRED / SLICE_AWAITING_OWNER /
    SLICE_COMPLETE) silent-pass — owner takes over. Except (board 314): SLICE_AWAITING_OWNER /
    SLICE_COMPLETE while a slice of the feature DAG can start (slice_queue.py) is refused once per
    queue — `.claude/state/overseer/.halt_refused` holds the SHA of the slices it named. And (board
    211): SLICE_AWAITING_OWNER in a message that itself names the next work («Далі беру наступний
    шлях», "Next I'll draft J-2") is refused once per message, in the planning phase too — the design
    phase (goals, journeys, master) has no DAG to read, and the session named the work it skipped.
    `.claude/state/overseer/.halt_next_refused` holds the SHA of that message.
    And (board 605): a halt with no `PushNotification` call in its turn is refused once per halt and
    conversation (`.halt_unnotified`) — the owner reads the sessions on the phone and must be told of a
    real stop; not under the board runner (CLAUDE_UNATTENDED_SESSION=1), whose stop is a board card.
  - Promised work (board 322) — a turn with no halt line and no question that promises work of its own
    (`turn_promise.promise`) is refused once per message (`.promise_refused`): (а) always, (б) / (в)
    unless a background run, an open operator request or a wake record makes the wait real.

  `stop_hook_active` is deliberately not a guard: every hook-initiated turn arrives with it set,
  so it would make the request and the "continue" unreachable in the autonomous loop.

PHASE GUARD: `.claude/state/overseer/state` containing `plan` suppresses the audit — the
developer is designing, not completing units of work.

WHO AUDITS (board 015 / 018 / 033). Never the builder: on the trigger above this hook writes a
request package and tells the builder to launch the agent `overseer` (fresh context, no editing
tool) with the prompt `OVERSEER_REQUEST <id>`. The verdict is recorded by `overseer_verdict.py
record` from the agent's own answer; this hook continues, hands back a BLOCK or routes an ADR /
escalation only on that record. `OVERSEER_PASS` typed by the builder is refused. That script works
through two handlers in the project's settings, which `engine.py install` / `update` put there.
A project whose settings lack them cannot be audited at all — there is no second protocol — so a
claim there is answered with NOT_WIRED_REASON: say so, park the unit, never audit yourself.

Output: `{"decision":"block","reason":...}` on stdout (exit 0) injects the audit
request and continues the turn; empty stdout (exit 0) passes the turn through.

Invoked by Claude Code as `python3 .claude/hooks/overseer_stop.py` (see
.claude/settings.json Stop hooks). The `uv run` shebang only applies when the
file is executed directly; either way it needs no third-party dependency.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import signal
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import NoReturn, TypeVar

# `=== UNIT 7 COMPLETE ===` on its own line; surrounding horizontal space is
# tolerated so the sentinel survives minor formatting.
UNIT_NUMBER_RE = re.compile(r"^[ \t]*=== UNIT (\d+) COMPLETE ===[ \t]*$", re.MULTILINE)
# A marker typed by the builder.
#
# ANCHORED TO LINE START, deliberately, exactly as UNIT_NUMBER_RE above is.
# Before this, `re.compile(r"OVERSEER_PASS\b")` matched the token ANYWHERE in
# the message, including inside prose and code spans. Any turn that documented,
# reviewed, or taught the protocol therefore entered the autonomous continue
# loop — and this repo is the protocol's own template, so those turns are
# routine here. Observed 2026-08-27: a turn that only *described* the markers
# consumed .last_continue_sha and injected a continue instruction against a
# slice that did not exist.
#
# SKILL.md's "Verdict format" section already requires a marker to be "on its
# own line", so this makes the hook enforce what the contract always stated.
# Leading horizontal space is tolerated, matching UNIT_NUMBER_RE.
_MARKER_PREFIX = r"^[ \t]*OVERSEER_"

# Halt markers — owner takes over, hook silent-passes
HALT_MARKER_RE = re.compile(
    _MARKER_PREFIX + r"(?:BLOCK|ESCALATE|ADR_REQUIRED|SLICE_AWAITING_OWNER|SLICE_COMPLETE)\b",
    re.MULTILINE,
)
# Pass marker — typed by the builder it is refused: only a recorded verdict continues the run
PASS_MARKER_RE = re.compile(_MARKER_PREFIX + r"PASS\b", re.MULTILINE)
# File-mutating tools — the other half of the tool signal.
EDIT_TOOLS = frozenset({"Edit", "Write", "MultiEdit"})

# Built-in broad default: covers Python, JS/TS, Go, Rust, Swift stacks.
_DEFAULT_CHECK_CMDS = "pytest ruff mypy npm jest vitest go cargo swift"


def _get_project_dir() -> Path:
    """Resolve the project root: CLAUDE_PROJECT_DIR → git → CWD.
    Never returns a relative path — always .resolve()d."""
    env_val = os.environ.get("CLAUDE_PROJECT_DIR", "").strip()
    if env_val:
        return Path(env_val).resolve()
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=5, check=False,
        )
        if result.returncode == 0:
            return Path(result.stdout.strip()).resolve()
    except (OSError, subprocess.TimeoutExpired):
        pass
    return Path.cwd()


def _load_project_env(project_dir: Path) -> dict[str, str]:
    """.claude/project.env as gate.py reads it (one reader for every hook).
    Prints a stderr warning when the file is absent; returns {} on any error."""
    env_path = project_dir / ".claude" / "project.env"
    try:
        text = env_path.read_text(encoding="utf-8")
    except OSError:
        print(
            f"⚠ overseer_stop: .claude/project.env not found at {env_path} — "
            "using built-in defaults. See docs/TEMPLATE-SETUP.md.",
            file=sys.stderr,
        )
        return {}
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import gate

    return gate.parse_env_text(text)


def _split_list(raw: str) -> list[str]:
    """Split a config list value on commas and/or whitespace, so ".ts,.tsx",
    "ts tsx", and ".ts .tsx" all yield the same tokens. Empty tokens dropped."""
    return [tok for tok in re.split(r"[,\s]+", raw.strip()) if tok]


def _build_check_cmd_re(cfg: dict[str, str]) -> re.Pattern[str]:
    """Build the check-command regex from project config.
    Falls back to the built-in broad default when CHECK_CMDS is empty or
    does not parse into any usable name."""
    raw = cfg.get("CHECK_CMDS", "").strip()
    names = _split_list(raw) if raw else []
    if raw and not names:
        print(
            f"⚠ overseer_stop: CHECK_CMDS='{raw}' did not parse into any usable "
            "command name — falling back to built-in defaults.",
            file=sys.stderr,
        )
    if not names:
        names = _DEFAULT_CHECK_CMDS.split()
    pattern = "|".join(re.escape(n) for n in names)
    return re.compile(rf"\b(?:{pattern})\b")


def _build_source_dirs(cfg: dict[str, str]) -> list[str]:
    """Return the configured source dirs, normalized with trailing slash.
    Empty list means "match any directory" (use CODE_EXTENSIONS fallback)."""
    raw = cfg.get("SOURCE_DIRS", "").strip()
    if not raw:
        return []
    dirs = [tok.rstrip("/") + "/" for tok in _split_list(raw) if tok.rstrip("/")]
    if not dirs:
        print(
            f"⚠ overseer_stop: SOURCE_DIRS='{raw}' did not parse into any usable "
            "directory. Treating as unset — any code-extension match counts.",
            file=sys.stderr,
        )
    return dirs


def _build_code_extensions(cfg: dict[str, str]) -> frozenset[str]:
    """Return the set of code file extensions (without dot).
    Empty set means "match all files"."""
    raw = cfg.get("CODE_EXTENSIONS", "").strip()
    if not raw:
        return frozenset()
    exts = frozenset(
        tok.lstrip(".").lower() for tok in _split_list(raw) if tok.lstrip(".")
    )
    if not exts:
        print(
            f"⚠ overseer_stop: CODE_EXTENSIONS='{raw}' did not parse into any "
            "usable extension. Treating as unset — all edited files count.",
            file=sys.stderr,
        )
    return exts


def _is_code_path(
    file_path: str,
    source_dirs: list[str],
    code_extensions: frozenset[str],
) -> bool:
    """True if the path counts as a code edit for the overseer trigger.

    Decision tree:
    1. If source_dirs is configured: the path must lie under one of them.
    2. If source_dirs is empty: path must match code_extensions (if configured).
    3. If both are empty: any edit counts.

    A source dir (normalized to a trailing slash by _build_source_dirs) matches when
    "/<dir>/" occurs in "/<path>": that covers the relative form (src/foo.py), the absolute
    form Claude Code actually sends (/work/proj/src/foo.py) and a multi-segment entry
    (backend/src, .claude/hooks) alike, and never a look-alike prefix (src2/, srcfoo/).
    Until package 3c's fix round the multi-segment case matched relative paths only, so the
    documented monorepo example was inert in a real session.
    """
    normalized = "/" + file_path.replace("\\", "/").lstrip("/")

    if source_dirs:
        return any(("/" + d) in normalized for d in source_dirs)

    if code_extensions:
        suffix = Path(normalized).suffix.lstrip(".").lower()
        return suffix in code_extensions

    # No constraints configured — any edit counts.
    return True


CONTINUE_REASON = (
    "OVERSEER_PASS recorded. Proceed with the next unit per the active slice plan in .engine/slices/. "
    "Do the next pending UNIT's work (code edits + verification commands), then emit `=== UNIT N COMPLETE ===` on its own line; "
    "the contract's units say what UNIT N is. "
    "If the slice has no more code units and only owner-driven steps remain (smoke, G4, a walkthrough, a deploy), they are "
    "not a reason to stop: park them on the board (`python3 .claude/unattended/board.py open-item --to blocked --title … "
    "--what … --question …`), mark the slice's card in .engine/PROGRESS.md (`CODE COMPLETE — SMOKE PARKED`) and take the "
    "next slice the feature DAG lets start — its plan with /plan-slice when it has none (`python3 .claude/hooks/slice_queue.py` "
    "lists them). Emit `OVERSEER_SLICE_AWAITING_OWNER: <reason>` on its own line only when nothing in the DAG can start: "
    "this hook reads the DAG and refuses the marker while a slice can."
)
# Board 314: a halt that claims "nothing can move" while the DAG says otherwise.
QUEUE_HALT_RE = re.compile(_MARKER_PREFIX + r"(?:SLICE_AWAITING_OWNER|SLICE_COMPLETE)\b", re.MULTILINE)
HALT_REFUSED_REASON = (
    "HALT REFUSED — {slices} can start: the feature DAG still has a slice that is not started and whose "
    "dependencies are all satisfied. A halt claims that nothing can move (.claude/engine-rules.md, «The three "
    "reasons to stop»); what waits for the owner — smoke, G4, a walkthrough, a deploy — is parked on the board "
    "(`python3 .claude/unattended/board.py open-item --to blocked --reason human|premise|decision --title … --what … --question …`), not waited "
    "for. Take {first}: plan it with /plan-slice when .engine/slices/<slug>.md does not exist yet, then build it. "
    "If it truly cannot start either, record that where the DAG is read — its status `parked` in "
    ".engine/architecture/feature-dag.json, or its card `## Slice <id> — <slug> (PARKED — <why>)` in "
    ".engine/PROGRESS.md — together with its board item, and halt again. `python3 .claude/hooks/slice_queue.py` "
    "lists what can start."
)

# Board 211: a design-phase session asked the owner, wrote «Далі беру наступний шлях — …» and ended the turn
# with AWAITING_OWNER in the same message: 1.7 h idle. The signal is the session's own announcement of work —
# a verb of taking up work after «далі» / "next" — read outside code spans and quotes (a turn that describes
# the protocol quotes it); a sentence that ties the work to the answer («після відповіді», "once the owner
# answers") announces dependent work and does not count.
AWAITING_HALT_RE = re.compile(_MARKER_PREFIX + r"SLICE_AWAITING_OWNER\b", re.MULTILINE)
NEXT_WORK_RE = re.compile(
    r"(?:\b(?:далі|зараз|тепер|наступн\w*)\s*,?\s*(?:я\s+)?(?:беру(?:сь|ся)?|візьму(?:сь|ся)?|роблю|зроблю|готую|"
    r"підготую|пишу|напишу|переходжу|перейду|займу(?:сь|ся)|продовжую|продовжу|складаю|складу)\b"
    r"|\bберу(?:сь|ся)?\s+(?:за\s+)?наступн\w*"
    r"|\b(?:next|now)\s*,?\s+I(?:'ll|\s+will|'m|\s+am)?(?:\s+going\s+to)?\s+(?:tak|draft|start|writ|mov|work|pick|"
    r"begin|turn|prepar|continu)\w*"
    r"|\b(?:moving|turning)\s+on\s+to\b)",
    re.IGNORECASE,
)
AFTER_ANSWER_RE = re.compile(
    r"після\s+(?:його\s+|її\s+|вашої\s+|твоєї\s+)?відповіді|коли\s+(?:власник|ви)\s+відповіс|як\s+тільки\s+(?:власник|ви)"
    r"|\bafter\s+(?:the|your|his|her|their)\s+(?:owner'?s?\s+)?(?:answer|reply|approval|seal)|\bonce\s+(?:the\s+owner|you)\b"
    r"|\bwhen\s+(?:the\s+owner|you)\s+(?:answer|reply|approve|seal)"
    # the seal or the decision as the condition; a pause as the sentence's own action. Not «до відповіді» /
    # "until you" / a bare «пауза»: work done WHILE the owner answers says those too (overseer BLOCK, board 211)
    r"|після\s+(?:\w+\s+)?(?:печатк|рішенн|схваленн|затвердженн|ратифікац)\w*|коли\s+(?:\w+\s+)?запечата\w*"
    r"|\bafter\s+(?:\S+\s+)?(?:is\s+)?seal\w*|\bonce\s+(?:\S+\s+)?(?:is\s+)?sealed"
    r"|\b(?:роблю|зроблю|беру|ставлю)\s+паузу\b|\bI(?:'ll|\s+will|'m|\s+am)?\s+paus(?:e|ing)\b",
    re.IGNORECASE,
)
_CLAUSE_SPLIT_RE = re.compile(r",\s*(?=(?:а|але|проте|однак|and|but)\b)", re.IGNORECASE)
_QUOTED_RE = re.compile(r"`[^`\n]*`|«[^»\n]*»|\"[^\"\n]*\"|“[^”\n]*”")
HALT_NEXT_REFUSED_REASON = (
    "HALT REFUSED — you named the next work yourself: «{phrase}». A question to the owner is not a reason to stop "
    "while work that does not depend on the answer is left (.claude/engine-rules.md, «The three reasons to stop»): "
    "do it now — the draft of the next journey, the next section or stage — and halt only when nothing independent "
    "is left, with one line saying what waits for the owner. If what you named waits for the answer too, say so "
    "(«після відповіді …», \"after the owner answers …\") and halt again; the same message is refused only once."
)

# Board 605: a real stop reaches the owner by itself. upwork-sales-engine stood ≈77 h and mamamemory ≈50 h on
# `OVERSEER_SLICE_AWAITING_OWNER: …` the owner saw only when he opened the session himself; the owner reads the sessions
# (Remote Control on the phone), so the session sends the notification before it stops. A halt with no
# `PushNotification` call in the turn is refused once per halt in a conversation (`.halt_unnotified`); the board
# runner's session (CLAUDE_UNATTENDED_SESSION=1) is exempt — its stop reaches the owner as a card in tasks/blocked/.
PUSH_TOOL = "PushNotification"
HALT_UNNOTIFIED_REASON = (
    "HALT WITHOUT A NOTIFICATION — this is a real stop, and the owner learns of it only from you: call the "
    "tool `PushNotification` now (load it first with ToolSearch `select:PushNotification` if it is deferred) with "
    "ONE line — what waits and what to answer, e.g. «{example}». Then end the turn with the same halt line "
    "(.claude/engine-rules.md, «The three reasons to stop»). If the tool is not available in this session, say "
    "so in one line and halt again: the same halt is refused only once."
)
HALT_LINE_RE = re.compile(_MARKER_PREFIX + r"\w+:?[ \t]*(?P<why>.*)$", re.MULTILINE)

# Board 322: a turn that announces work of its own and ends, with no halt line and no question, is not a stop. mamamemory,
# 2026-12-01 09:43 UTC: «Беру це як одну фічу: спершу розріжу на частини…» — 23 h of silence; upwork-sales-engine,
# 2026-11-27 22:49: «…почну її заново… Подивлюсь… після 22:40 UTC 28 листопада» — until the owner came back. The kind is
# read by turn_promise.promise (one reader for this hook and the watchdog, board 427): (а) own work now → refused;
# (б) after an event → passes only while something real waits (a background command or agent launched in the turn, an
# open request to the operator of this project with a `Дедлайн:` line); (в) at a time → passes only with a record that
# brings the session back (wake_at.py, or ScheduleWakeup / CronCreate in the turn). Once per message; in the planning
# phase too. Each refusal is a line in the anomaly journal, so the weekly review counts them (board 421).
PROMISE_STATE = ".promise_refused"
PROMISE_SOURCE = "hook overseer_stop.py (обіцяна робота без дії, задача 322)"
OWNER_STOP_SOURCE = "hook overseer_stop.py (зупинка для власника без причини чи кодами, задача 323)"
PROMISE_OWN_REASON = (
    "ANNOUNCED WORK, TURN ENDED (board 322) — you named work of your own and ended the turn: «{phrase}». Nobody wakes "
    "a session for a promise in its reply: start that work now. If it truly waits for something, make the wait real "
    "and say what it is in one line — the operator's answer (`bash .claude/unattended/operator_wait.sh <request> "
    "<seconds>` with run_in_background), a run (the command itself with run_in_background), a time (`python3 "
    ".claude/unattended/wake_at.py add <time ISO, UTC> <what to do>`). If there is no such work, say «роботи немає» "
    "and end the turn. The same message is refused only once."
)
PROMISE_EVENT_REASON = (
    "PROMISED WORK WAITS ON NOTHING (board 322) — you said you go on after an event: «{phrase}», but nothing in this "
    "session waits for it: no background command or agent was started in this turn, and no open request to the "
    "operator for {project} has a `Дедлайн:` line. Make the wait real so that its end wakes you — the operator's "
    "answer: `bash .claude/unattended/operator_wait.sh <request> <seconds>` with run_in_background; a run: the command "
    "itself with run_in_background — or do the work now. If nothing is to be done, say «роботи немає» and end the "
    "turn. The same message is refused only once."
)
PROMISE_TIME_REASON = (
    "PROMISED WORK AT A TIME, NO RECORD (board 322) — you promised work at a time: «{phrase}», and nothing will bring "
    "you back then. Write the record: `python3 .claude/unattended/wake_at.py add <time ISO, UTC> <what to do>` (the "
    "watchdog delivers it, board 427), or use ScheduleWakeup where this session has it — or do the work now. If "
    "nothing is to be done, say «роботи немає» and end the turn. The same message is refused only once."
)
PROMISE_REASONS = {"own": PROMISE_OWN_REASON, "event": PROMISE_EVENT_REASON, "time": PROMISE_TIME_REASON}


# --- the texts the builder gets ---------------------------------------------------------------
FRESH_REQUEST_REASON = (
    "OVERSEER_REQUEST {id} (auto-triggered by the Stop hook on a unit-completion claim). The audit is "
    "not yours to do: a separate agent in a fresh context does it.\n"
    "Launch the agent `overseer` (Agent tool, subagent_type `overseer`, run_in_background false) with "
    "exactly this prompt and nothing else:\n"
    "OVERSEER_REQUEST {id}\n"
    "Add nothing to the prompt — a hook refuses any other text. Do not audit the work yourself and do "
    "not write a verdict: `OVERSEER_PASS` typed by you means nothing, and the ledger is written by a "
    "script from the agent's answer. Change nothing in the tree until the agent has answered — a tree "
    "that changes during the audit makes the verdict invalid. When it has answered, end the turn: this "
    "hook reads the recorded verdict and says what follows."
)
FRESH_REQUEST_AGAIN_REASON = (
    "OVERSEER_REQUEST {id} — still without a valid verdict ({why}); request {asks} of {limit}. Launch "
    "the agent `overseer` (subagent_type `overseer`, run_in_background false) with exactly this prompt "
    "and nothing else:\nOVERSEER_REQUEST {id}\n"
    "Leave the tree as it is until the agent has answered, then end the turn."
)
FRESH_BLOCK_REASON = (
    "OVERSEER_BLOCK (request {id}; BLOCK {count} of {limit} on this unit): {finding}\n"
    "The verdict is the overseer agent's and is recorded in the ledger (`python3 .claude/hooks/journal.py show ledger`). Route it as "
    ".claude/engine-rules.md § \"Verdict routing\" says. If you can resolve it: fix it, verify, and "
    "claim the unit again (`=== UNIT N COMPLETE ===`) — another overseer, which has seen neither this "
    "audit nor your fix, will judge the result. If you cannot: put the item on the task board — `python3 "
    ".claude/unattended/board.py open-item --to blocked --reason human|premise|decision --title … --what … --question …` (a question for the "
    "owner; `--to proposed` when it is work an agent could do: a proposal the owner puts to work) — and take the next "
    "unblocked one. Do not record a "
    "verdict yourself."
)
FRESH_THREE_BLOCKS_REASON = (
    "OVERSEER_BLOCK — the third in a row on one unit ({unit}; request {id}): {finding}\n"
    "Three overseers refused this unit, so it is no longer yours to retry: it is parked for the owner, "
    "and this hook has already put it before the owner ({parked}). Tell the human "
    "plainly, in your next message: which unit was refused three times, the three reasons below, what "
    "you tried. If a board task is in tasks/doing/: write that as a question under «Питання до власника» "
    "in the task, leave `Відповідь:` empty and move the task to tasks/blocked/. Then take the next "
    "unblocked item, or end the turn with `OVERSEER_SLICE_AWAITING_OWNER: three BLOCKs on {unit}` on "
    "its own line.\n{reasons}"
)
# To the person at the terminal (attended; under the board runner the owner reads tasks/blocked/
# instead), in the owner's language like everything the board says to the owner.
THREE_BLOCKS_HUMAN = (
    "Overseer тричі поспіль відхилив один юніт ({unit}). Повторювати його агент більше не буде: юніт "
    "відкладено до вашого рішення (запис — {parked}, вердикти — у ledger: "
    "`python3 .claude/hooks/journal.py show ledger`).\n{reasons}"
)
# Under the board runner nothing is asked of the builder: the session is stopped and the runner
# moves the task (board 031 — the rule is carried out by a script, not by an agent on its word).
THREE_BLOCKS_RUNNER_STOP = (
    "OVERSEER_BLOCK — the third in a row on one unit ({unit}; request {id}): {finding}\n"
    "Three overseers refused this unit. The session is stopped here: the board runner moves the task "
    "{task} to tasks/blocked/ with the three verdicts and a question to the owner, and takes the next task.\n{reasons}"
)
FRESH_ROUTE_REASON = (
    "OVERSEER_{verdict} (request {id}): {finding}\n"
    "The draft ADR or the escalation is in the newest entry of the ledger, at the top of what "
    "`python3 .claude/hooks/journal.py show ledger` prints (the shared .engine/overseer/ledger.md alone may not hold it yet). Route it as "
    ".claude/engine-rules.md § \"Verdict routing\" says: reversible — write the ADR in docs/adr/, or "
    "log the AUTONOMOUS entry in .engine/overseer/escalations.md (a log of decisions already made), and "
    "continue; a one-way door or an Article 5 product decision — ask the owner on the task board (`python3 "
    ".claude/unattended/board.py open-item --to blocked --reason human|premise|decision --title … --what … --question …`) and take the next "
    "unblocked item."
)
FRESH_PASS_IGNORED_REASON = (
    "OVERSEER_PASS IGNORED. A verdict typed by the builder means nothing: every audit is done by the "
    "agent `overseer` in a fresh context and recorded by a script (.claude/hooks/overseer_verdict.py). "
    "If a unit is complete, end the message with `=== UNIT N COMPLETE ===` on its own line, after the "
    "code edit and its verification, and the audit will be requested. To stop for real, emit an "
    "OVERSEER_ halt marker naming the reason. Otherwise carry on with the work."
)
FRESH_REQUEST_TYPED_REASON = (
    "OVERSEER_REQUEST typed by you starts nothing: a request is made by a script, and the audit by the "
    "agent `overseer`. To have a turn audited by hand (.claude/skills/overseer/SKILL.md): (1) the turn "
    "must be a file — a recorded turn as it is, a turn from this conversation written out verbatim; "
    "(2) run `python3 .claude/hooks/overseer_verdict.py request --turn-file <file> --unit <N>`; (3) launch "
    "the agent `overseer` (Agent tool, subagent_type `overseer`, run_in_background false) with exactly "
    "the line that command prints; (4) report the agent's verdict as it gave it. Do not audit the turn "
    "yourself."
)
CLAIM_NEXT_STEP = (
    "Do not wait for an audit: none is coming. Commit the verified result now — unattended, through "
    "`.claude/unattended/commit_checkpoint.sh <node>` on the run's own `unattended/*` branch; attended, stage it "
    "for the human — and go on. A task none of whose commits changed working code closes through the reader "
    "(`python3 .claude/hooks/reader.py request <task> --report`, then the agent `reader` with the line it prints)."
)
CLAIM_REFUSED_REASONS = {
    "no-code": (
        "UNIT CLAIM NOT TAKEN — no audit will be requested. The sentinel stands on working code, and there is "
        "none to audit: no code path ({source} in .claude/project.env) changed since the last audit request, and "
        "every commit of the task with working code already has a PASS that saw it (the rule of "
        "`python3 .claude/hooks/mode.py check-close`). A change only to tests, scripts or documents outside the "
        "code paths is not audited by the overseer. " + CLAIM_NEXT_STEP
    ),
    "blocked": (
        "UNIT CLAIM NOT TAKEN — the overseer's last audit (request {request}) answered BLOCK on exactly this "
        "code, and no code path changed since. The same code is not audited again: fix what the BLOCK names, "
        "run the verification, and claim the unit again — another overseer judges the fix. If it cannot be "
        "fixed without the owner, park it (`python3 .claude/unattended/board.py open-item --to blocked …`)."
    ),
    "audited": (
        "UNIT CLAIM NOT TAKEN — this exact claim was already answered: this same message on this same tree was "
        "taken before (the last audit request: {last}; or the hook's answer then, such as a changed contract, "
        "stands), and nothing in the tree changed since. If the unit has new "
        "work, it is not in the tree yet — write it, run the verification, and claim again. If that audit's "
        "verdict closed the unit, do not wait for another: " + CLAIM_NEXT_STEP
    ),
    "no-check": (
        "UNIT CLAIM NOT TAKEN YET — working code changed, but no verification command ran since the last "
        "audit (the commands of CHECK_CMDS: {checks}). Run the project's check — its tests, lint or "
        "type-check — show the output, and claim the unit again: then the audit is requested. Do not wait "
        "for an audit before that."
    ),
}
TRANSCRIPT_BUDGET_S = 5.0   # of the hook's 10 s: reading the transcript never takes the claim with it (board 320)
TRANSCRIPT_BUDGET_ENV = "OVERSEER_TRANSCRIPT_BUDGET_S"
CLAIM_UNVERIFIED_REASON = (
    "UNIT {unit} CLAIM NOT VERIFIED — the session's transcript could not be read within {budget:g} s, so the hook "
    "could not see the tool calls the claim stands on and requested no audit. The claim is not lost: request the "
    "audit by hand — write this turn's final message to a file and run `python3 .claude/hooks/overseer_verdict.py "
    "request --turn-file <that file> --unit {unit}`, then launch the agent `overseer` with exactly the "
    "`OVERSEER_REQUEST <id>` line it prints. Do not wait for an audit that is not coming."
)
TURN_UNREAD_REASON = (
    "TRANSCRIPT NOT READ — the Stop hook could not read this session's transcript within {budget:g} s, so it could "
    "not check whether an earlier message of this turn claimed a unit (`=== UNIT N COMPLETE ===`). If one did, the "
    "claim is not judged: end the turn with the sentinel on its own last line, or request the audit by hand "
    "(`python3 .claude/hooks/overseer_verdict.py request --turn-file <file> --unit N`). Told once per conversation."
)
SENTINEL_UNSEEN_REASON = (
    "UNIT {unit} CLAIM NOT SEEN — your turn wrote `=== UNIT {unit} COMPLETE ===` in an earlier message and then "
    "went on, but the Stop hook reads only the turn's LAST message, so nothing was requested and no audit is "
    "coming. If the unit is complete, end this turn with a final message that says in a line what the unit did and "
    "ends with `=== UNIT {unit} COMPLETE ===` on its own last line (after the verification command) — then the "
    "claim is judged. If it is not "
    "complete, carry on with the work and claim it when it is."
)
NOT_WIRED_REASON = (
    "OVERSEER NOT WIRED — this unit cannot be audited. Every audit is done by the agent `overseer` and "
    "recorded by .claude/hooks/overseer_verdict.py, which works only through two handlers in "
    ".claude/settings.json; this project's settings do not carry them, so no request was made.\n"
    "Do NOT audit the unit yourself and do NOT type a verdict: neither counts. You cannot fix this "
    "either — the settings file is the owner's. Put the unit before the owner as a task of the board "
    "(`python3 .claude/unattended/board.py open-item --to blocked --reason human|premise|decision --title … --what … --question …`; what "
    "unblocks it: `python3 <engine>/engine.py update <this project>` has been run — it adds "
    "the two handlers — or they are added by hand: PreToolUse, matcher "
    "`Agent|Task|Edit|Write|MultiEdit|NotebookEdit`, command `python3 \"$CLAUDE_PROJECT_DIR/.claude/hooks/"
    "overseer_verdict.py\" guard`; SubagentStop, matcher `overseer`, the same command with `record`). If a "
    "board task is in tasks/doing/: write that as a question under «Питання до власника» in the task, "
    "leave `Відповідь:` empty and move the task to tasks/blocked/. Then "
    "take the next unblocked item, or end the turn with `OVERSEER_SLICE_AWAITING_OWNER: the overseer is "
    "not wired in the settings` on its own line."
)
# To the person at the terminal (attended; unattended the builder asks on the board, as the reason
# above says), in the owner's language like everything the board says to the owner.
NOT_WIRED_HUMAN = (
    "Overseer не підключений у .claude/settings.json цього проєкту, тому юніт ніхто не перевірив. "
    "Запустіть `engine.py update <проєкт>` — він додасть два обробники overseer_verdict.py (guard і record) — "
    "і перезапустіть Claude Code."
)
REQUEST_TYPED_RE = re.compile(r"^[ \t>*`]*OVERSEER_REQUEST\b", re.MULTILINE)

GATE_OPEN_NOTICE = (
    "\n\nGATE ESCALATION OPEN ({scope}; opened {stamp}). "
    "OVERSEER_PASS will not be accepted for this work until the owner closes it — by answering "
    "«так» under the gate's question in tasks/blocked/ (the board runner then closes it), or with "
    "`gate.py --close-escalation` in their own terminal. Neither is yours to do: audit as usual, "
    "but the verdict cannot be PASS."
)
COLLECTOR_FAILED_NOTICE = (
    "\n\nGATE-ALLOW REVIEW — the collector failed ({error}), so this request does NOT show the "
    "gate exemptions the diff adds. Run `python3 .claude/hooks/gate_allows.py` yourself, or read "
    "the diff for `gate-allow:` markers, and judge every reason before the verdict (check #4)."
)
NO_SLICE = "(none)"


def _open_gate_escalation(project_dir: Path) -> tuple[str, str] | None:
    """(timestamp, scope text) of the Stop gate's open escalation that covers the work a verdict
    would now speak for, or None.

    Package costs. When gate.py gives up after GATE_MAX_BLOCKS blocks in a row it records the
    escalation in .claude/state/gate/escalations.json (and parks an entry for the human). Machine
    state, not the park queue: the queue is the agent's own file, and its template tells the agent
    to mark entries RESUMED. Only `gate.py --close-escalation`, which refuses inside a Claude Code
    session, takes an escalation out of `open`: the owner runs it in their own terminal, or the
    board runner does on the owner's answer «так» under the gate's question in tasks/blocked/.

    Covers — by FILES, never by the slice's name: the active slice is whatever .engine/PROGRESS.md
    says, and the agent writes that file. An escalation holds the unit whose own change to a file
    the gate blocked on is still in the range no accepted PASS has covered; the work of another
    board task, which did not touch those files, passes, and its PASS leaves them unjudged (board
    301: gate_allows.escalation_over, where the rule and its reasons are). An escalation that
    recorded no file holds for everything. The slice is named in the message only."""
    try:
        import gate_allows

        return gate_allows.escalation_over(project_dir)
    except (ImportError, OSError, ValueError, TypeError, KeyError, AttributeError):
        pass
    try:   # cannot tell whose the work is: the lock holds rather than opens
        data = json.loads(
            (project_dir / ".claude" / "state" / "gate" / "escalations.json").read_text(encoding="utf-8")
        )
        entry = next(e for e in data.get("open", []) if isinstance(e, dict))
    except (OSError, ValueError, AttributeError, StopIteration):
        return None
    return str(entry.get("stamp", "?")), "its files could not be compared with this work — it covers all work"


def _gate_allow_review(project_dir: Path) -> str:
    """Package costs: the gate exemptions no accepted PASS has seen yet, for the overseer to judge.

    Empty when there are none, so the request text is unchanged for every turn that silenced
    nothing. A collector that fails says so in the request: silence there would read as "none"."""
    try:
        import gate_allows

        listing = gate_allows.render(gate_allows.record_request(project_dir))
        # Board 301: the files an open escalation keeps out of this audit, and the held ones it gets back.
        listing = "\n\n".join(part for part in (listing, gate_allows.aside_note(project_dir)) if part)
    except (ImportError, OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        return COLLECTOR_FAILED_NOTICE.format(error=f"{type(exc).__name__}: {exc}"[:160])
    return f"\n\n{listing}" if listing else ""


def _drop_request(project_dir: Path) -> None:
    """What the last audit request showed becomes "judged" only through a recorded PASS (the
    verdict script promotes it); a request that ends any other way judged nothing. Best effort."""
    try:
        import gate_allows

        gate_allows.drop_request(project_dir)
    except (ImportError, OSError, ValueError, TypeError, KeyError, AttributeError):
        pass


DRY_RUN_REASON = (
    "DRY-RUN: would have blocked — the overseer Stop hook is wired and live. "
    "No real unit-completion was evaluated; this is a smoke-test injection."
)


class _OverBudget(BaseException):
    """The transcript read ran past its budget. A BaseException, so no `except Exception` on the way swallows it."""


_T = TypeVar("_T")


def _budget_s() -> float:
    try:
        return float(os.environ.get(TRANSCRIPT_BUDGET_ENV) or TRANSCRIPT_BUDGET_S)
    except ValueError:
        return TRANSCRIPT_BUDGET_S


@contextmanager
def _transcript_budget() -> Iterator[None]:
    """Raise _OverBudget inside the block when it runs longer than the budget (SIGALRM; a hook is a process)."""
    def fire(_signum: int, _frame: object) -> None:
        raise _OverBudget

    previous = signal.signal(signal.SIGALRM, fire)
    signal.setitimer(signal.ITIMER_REAL, _budget_s())
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def _within_budget(read: Callable[[], _T]) -> _T:
    with _transcript_budget():
        return read()


def _emit_block(reason: str, system_message: str = "") -> NoReturn:
    """Print the block decision and exit 0 — Claude injects `reason` and
    continues the turn. `system_message` is shown to the person at the terminal."""
    json.dump({"decision": "block", "reason": reason} | ({"systemMessage": system_message} if system_message else {}),
              sys.stdout, ensure_ascii=False)
    sys.exit(0)


def _emit_halt(reason: str) -> NoReturn:
    """Stop the session outright (`continue: false` outranks any hook's block): nothing is
    injected and the builder gets no further turn."""
    json.dump({"continue": False, "stopReason": reason}, sys.stdout, ensure_ascii=False)
    sys.exit(0)


def _passthrough() -> NoReturn:
    """Exit silently with no decision — the turn ends normally."""
    sys.exit(0)


def _read_envelope() -> dict[str, object]:
    """Parse the Stop envelope from stdin. A malformed or non-object payload
    degrades to an empty envelope, never a crash — a hook must not break a
    turn over bad input."""
    try:
        data = json.loads(sys.stdin.read())
    except (json.JSONDecodeError, ValueError, OSError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(key): value for key, value in data.items()}


def _str_field(envelope: dict[str, object], key: str) -> str:
    """Read a string field from the envelope, or `""` if absent / wrong type."""
    value = envelope.get(key)
    return value if isinstance(value, str) else ""


def _phase_is_plan(project_dir: Path) -> bool:
    """True if `.claude/state/overseer/state` exists and names the planning phase."""
    try:
        content = (project_dir / ".claude" / "state" / "overseer" / "state").read_text(
            encoding="utf-8"
        )
    except OSError:
        return False
    return "plan" in content.lower()


def _audit_sha_file(project_dir: Path) -> Path:
    return project_dir / ".claude" / "state" / "overseer" / ".last_audit_sha"


def _message_digest(message: str) -> str:
    return hashlib.sha256(message.encode("utf-8")).hexdigest()


def _claim_digest(project_dir: Path, message: str) -> str:
    """The message together with the tree it stands on (board 319). The text alone made every later claim
    with the same words — mamamemory's bare `=== UNIT 1 COMPLETE ===` — "already audited", on new code too."""
    import overseer_verdict as ov

    tree = ov.tree_fingerprint(project_dir)
    return _message_digest(message + "\n" + json.dumps(tree, sort_keys=True))


def _recorded_audit(project_dir: Path) -> str:
    try:
        return _audit_sha_file(project_dir).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _already_audited(project_dir: Path, message: str) -> bool:
    """True if an audit was already requested for this exact message on this exact tree."""
    return _recorded_audit(project_dir) == _claim_digest(project_dir, message)


def _record_audit(project_dir: Path, message: str) -> None:
    """Persist this claim's digest so the SHA guard suppresses a re-fire."""
    sha_file = _audit_sha_file(project_dir)
    sha_file.parent.mkdir(parents=True, exist_ok=True)
    sha_file.write_text(_claim_digest(project_dir, message) + "\n", encoding="utf-8")


def _same_continue_message(project_dir: Path, message: str) -> bool:
    """The PASS branch's recursion guard: True when this exact message already got its answer
    (continue, or refused); otherwise records it and returns False."""
    sha_file = project_dir / ".claude" / "state" / "overseer" / ".last_continue_sha"
    digest = _message_digest(message)
    try:
        if sha_file.read_text(encoding="utf-8").strip() == digest:
            return True
    except OSError:
        pass
    try:
        sha_file.parent.mkdir(parents=True, exist_ok=True)
        sha_file.write_text(digest + "\n", encoding="utf-8")
    except OSError:
        pass
    return False


CONTRACT_CHANGED_REASON = (
    "CONTRACT CHANGED AFTER APPROVAL — no audit was run. The active slice contract {contract} "
    "no longer matches the fingerprint sealed when the planner-critic loop approved it "
    "({fingerprint}). An audit against a moved goalpost proves nothing, so this turn is "
    "ESCALATED instead: put it before the owner as a task of the board (`python3 .claude/unattended/board.py "
    "open-item --to blocked --reason human|premise|decision --title … --what … --question …`), naming the "
    "contract, what changed (git diff it), and who changed it; then either restore the "
    "approved contract, or ask the OWNER to approve the change: under the question that shows it, the line "
    "`python3 .claude/unattended/board.py action-line reseal-contract <slug>` prints — their «так» is the "
    "change and the new seal at once, the runner reseals (board 308). Do not write or delete the fingerprint "
    "yourself. The owner may not be at the terminal: if a "
    "board task is in tasks/doing/, write that as a question under «Питання до власника» in the task, "
    "with that line under it, "
    "leave `Відповідь:` empty and move the task to tasks/blocked/. End the turn with OVERSEER_ESCALATE: "
    '{{"reason": "contract changed after approval", "contract": "{contract}"}}.'
)


TESTING_REASON = (
    "TESTING NOT SETTLED — no audit was run. {reason}. A slice with a sealed contract is audited only after "
    "the testing manager decided at point (a) who writes its contract tests and, when that is the independent "
    "tester, after its hand-in was accepted and the sealed tests are unchanged (.claude/hooks/testing.py holds "
    "this; `python3 .claude/hooks/testing.py status` shows where the slice stands). Do that, then claim the unit "
    "again. If it cannot be done without the owner, put it before them as a task of the board (`python3 "
    ".claude/unattended/board.py open-item --to blocked --reason human|premise|decision --title … --what … --question …`) and go on with the "
    "next unblocked item."
)


def _testing_block(project_dir: Path) -> str | None:
    """Why testing.py lets no audit be requested for the active slice yet; None when it does (and
    when the slice has no sealed contract, or the script cannot be read: testing never breaks the audit)."""
    try:
        import gate
        import testing

        return testing.audit_block(project_dir.resolve(), gate.active_slice(project_dir))
    except (ImportError, OSError, ValueError, KeyError, TypeError):
        return None


def _active_contract(project_dir: Path) -> Path | None:
    """The contract of the slice .engine/PROGRESS.md marks IN PROGRESS; gate.active_slice owns
    the convention."""
    import gate

    slug = gate.active_slice(project_dir)
    return project_dir / ".engine" / "slices" / f"{slug}.md" if slug else None


def _contract_changed(project_dir: Path) -> tuple[Path, Path] | None:
    """(contract, fingerprint) when the active contract no longer matches its sealed
    fingerprint; None when it matches, has no fingerprint, or there is no active slice."""
    contract = _active_contract(project_dir)
    if contract is None or not contract.is_file():
        return None
    fingerprint = project_dir / ".claude" / "state" / "contracts" / f"{contract.stem}.sha256"
    if not fingerprint.is_file():
        return None
    try:
        recorded = fingerprint.read_text(encoding="utf-8").split()[0]
    except (OSError, IndexError):
        return None
    actual = hashlib.sha256(contract.read_bytes()).hexdigest()
    return None if recorded == actual else (contract, fingerprint)


def _lesson_request(project_dir: Path) -> str:
    """The triage request a recorded PASS adds to "continue" (the queue itself was fed when the
    verdict was recorded). Best effort."""
    try:
        import lesson_queue

        lesson_queue.collect(project_dir)
        request = lesson_queue.review_request(project_dir, track=True)
        return f"\n\n{request}" if request else ""
    except (ImportError, OSError, ValueError, TypeError, KeyError, AttributeError):
        return ""


def _code_changed_in_tree(project_dir: Path, source_dirs: list[str], code_extensions: frozenset[str]) -> bool:
    """The edit signal read from the tree, whichever tool wrote the file (board 707: a unit written
    with `cat > file` or by a script left no Edit call and was never audited). True when a code
    path differs from what the last audit request saw — its content then, or the commit that
    request stood on; with no request yet, when one is among the files no accepted PASS has covered."""
    import gate
    import gate_allows
    import overseer_verdict as ov

    def changed(rel: str, seen: str) -> bool:
        path = project_dir / rel
        return seen != (hashlib.sha256(path.read_bytes()).hexdigest()[:16] if path.is_file() else "absent")

    def is_code(rel: str) -> bool:
        return _is_code_path(rel, source_dirs, code_extensions)

    try:
        now = ov.tree_fingerprint(project_dir) or {}
        before = (ov.last_request(project_dir) or {}).get("tree")
        if not now or not before:
            return any(is_code(rel) for rel in gate_allows.unit_files(project_dir))
        old, names = dict(before["files"]), set(before["files"]) | set(now["files"])
        if before["head"] != now["head"]:
            names.update(gate.lines_of(gate.git(project_dir, "diff", "--name-only", str(before["head"]), str(now["head"]))))
        return any(is_code(rel) and changed(rel, str(old.get(rel, "")).partition(":")[2]) for rel in names)
    except (ImportError, OSError, ValueError, TypeError, KeyError, AttributeError):
        return False


def _last_blocked(project_dir: Path) -> str:
    """The id of the last audit request when the overseer answered it BLOCK, else "": the code it saw,
    unchanged, is not audited again — a fix comes first (no verdict shopping)."""
    import overseer_verdict as ov

    try:
        last = ov.last_request(project_dir) or {}
        row = ov.verdict_for(project_dir, str(last.get("id", ""))) if last.get("id") else None
    except (OSError, ValueError, TypeError, AttributeError):
        return ""
    return str(last["id"]) if row is not None and row.get("verdict") == "BLOCK" else ""


def _task_code_unaudited(project_dir: Path) -> bool:
    """The open task has committed working code no PASS saw — check-close's rule, from its one reader
    (mode.open_task_unaudited, board 411): a claim stands on it even with nothing edited since the last
    request. Task 315: the last request was another task's audit whose HEAD held 315's commit, so the tree
    looked seen, and check-close still found no PASS of 315 on that commit."""
    try:
        import mode

        return not _last_blocked(project_dir) and bool(mode.open_task_unaudited(project_dir))
    except (ImportError, OSError, ValueError, TypeError, KeyError, AttributeError):
        return False


def _claim(project_dir: Path, envelope: dict[str, object], message: str) -> tuple[str | None, str]:
    """(the unit number, "") when this message is a NEW completion claim: the sentinel, not yet answered,
    and — since the last overseer audit of this turn — working code to audit plus a verification command.
    Otherwise (None, why): `none` (no sentinel), `audited` (this message on this tree already answered), `no-code`, `blocked` (nothing changed
    since the overseer's BLOCK), `no-check`."""
    import overseer_verdict

    found = UNIT_NUMBER_RE.search(message)
    if not found:
        return None, "none"
    if _already_audited(project_dir, message):
        return None, "audited"
    cfg = _load_project_env(project_dir)
    source_dirs, code_extensions = _build_source_dirs(cfg), _build_code_extensions(cfg)
    check_cmd_re = _build_check_cmd_re(cfg)
    transcript = _str_field(envelope, "transcript_path")
    try:
        events = overseer_verdict.since_last_audit(_within_budget(lambda: overseer_verdict.turn_events(transcript)))
    except _OverBudget:
        _emit_block(CLAIM_UNVERIFIED_REASON.format(unit=found.group(1), budget=_budget_s()))
    edited = (any(e["tool"] in EDIT_TOOLS and _is_code_path(str(e["input"].get("file_path", "")), source_dirs, code_extensions)
                  for e in events)
              or _code_changed_in_tree(project_dir, source_dirs, code_extensions) or _task_code_unaudited(project_dir))
    if not edited:
        return None, "blocked" if _last_blocked(project_dir) else "no-code"
    if not any(e["tool"] == "Bash" and check_cmd_re.search(str(e["input"].get("command", ""))) for e in events):
        return None, "no-check"
    return found.group(1), ""


def _claimed_unit(project_dir: Path, envelope: dict[str, object], message: str) -> str | None:
    return _claim(project_dir, envelope, message)[0]


def _claim_refused(project_dir: Path, envelope: dict[str, object], why: str) -> None:
    """Board 411: a claim the hook does not take is never ignored in silence — the builder of ThinkHow 737
    waited for an audit that was never coming and committed nothing. Told once for the same reason on the
    same HEAD in the same conversation since the same audit request (`.claim_refused`): a builder that claims
    again unchanged passes; after a new request the notice is given again (board 319)."""
    if why not in CLAIM_REFUSED_REASONS:
        return
    import gate

    head = gate.lines_of(gate.git(project_dir, "rev-parse", "-q", "--verify", "HEAD"))
    seen = project_dir / ".claude" / "state" / "overseer" / ".claim_refused"
    digest = _message_digest("\n".join([why, head[0] if head else "", _str_field(envelope, "transcript_path"),
                                         _recorded_audit(project_dir)]))
    try:
        if seen.is_file() and seen.read_text(encoding="utf-8").strip() == digest:
            return
        seen.parent.mkdir(parents=True, exist_ok=True)
        seen.write_text(digest + "\n", encoding="utf-8")
    except OSError:
        return
    cfg = _load_project_env(project_dir)
    _emit_block(CLAIM_REFUSED_REASONS[why].format(
        source=f"SOURCE_DIRS=\"{cfg.get('SOURCE_DIRS', '')}\"" if cfg.get("SOURCE_DIRS", "").strip()
        else f"CODE_EXTENSIONS=\"{cfg.get('CODE_EXTENSIONS', '')}\"",
        checks=cfg.get("CHECK_CMDS", "").strip() or _DEFAULT_CHECK_CMDS, request=_last_blocked(project_dir),
        last=_last_request_id(project_dir)))


def _last_request_id(project_dir: Path) -> str:
    import overseer_verdict as ov

    try:
        return str((ov.last_request(project_dir) or {}).get("id", "")) or "unknown"
    except (OSError, ValueError, TypeError, AttributeError):
        return "unknown"


def _sentinel_unseen(project_dir: Path, envelope: dict[str, object], message: str) -> None:
    """Board 1791: a sentinel written mid-turn — the turn went on with tools and ended on other text — never
    reaches this hook, which reads only `last_assistant_message`. The transcript shows it; the builder is told
    once to repeat it last. A Stop hook's own feedback starts a new turn in the transcript, so a sentinel the
    hook already answered is not in the turn; `.sentinel_unseen` keeps the same one from being told twice
    in one turn, and a later turn's identical sentinel is told again."""
    if UNIT_NUMBER_RE.search(message) or HALT_MARKER_RE.search(message):
        return
    import overseer_verdict

    transcript = _str_field(envelope, "transcript_path")
    seen = project_dir / ".claude" / "state" / "overseer" / ".sentinel_unseen"
    try:
        texts, turn = _within_budget(lambda: (overseer_verdict.turn_texts_since_last_audit(transcript),
                                              overseer_verdict.turn_id(transcript)))
    except _OverBudget:
        _tell_once(seen, _message_digest(f"unread\n{transcript}"), TURN_UNREAD_REASON.format(budget=_budget_s()))
        return
    found = [m for text in texts if (m := UNIT_NUMBER_RE.search(text))]
    if not found:
        return
    _tell_once(seen, _message_digest(f"{found[-1].string}\n{transcript}\n{turn}"),
               SENTINEL_UNSEEN_REASON.format(unit=found[-1].group(1)))


def _tell_once(seen: Path, digest: str, reason: str) -> None:
    """Block with `reason` unless `seen` already holds `digest`."""
    try:
        if seen.is_file() and seen.read_text(encoding="utf-8").strip() == digest:
            return
        seen.parent.mkdir(parents=True, exist_ok=True)
        seen.write_text(digest + "\n", encoding="utf-8")
    except OSError:
        return
    _emit_block(reason)


def _three_blocks(project_dir: Path, unit: str, request_id: str, finding: str, blocks: list[dict[str, object]]) -> NoReturn:
    """Three overseers in a row refused one unit. Under the board runner the task is the runner's to
    move: a marker with the verdicts is left for it and the session is stopped — the builder is asked
    nothing. Anywhere else the park entry is written here and the person at the terminal is told."""
    import overseer_verdict as ov

    kept = [{"utc": row.get("utc"), "request": row.get("request"), "check": row.get("check"), "reason": row.get("reason")} for row in blocks]
    reasons = "\n".join(f"BLOCK {n}: " + (f"#{row['check']} " if row["check"] else "") + str(row["reason"]) for n, row in enumerate(kept, 1))
    task = ov.board_task(project_dir)
    if task != "-" and ov.runner_alive(project_dir):
        ov.write_json(ov.three_blocks_marker(project_dir, task), {"task": task, "unit": unit, "utc": ov.utc_now(), "blocks": kept})
        _emit_halt(THREE_BLOCKS_RUNNER_STOP.format(unit=unit, id=request_id, finding=finding, task=task, reasons=reasons))
    parked = ov.park(project_dir, unit, "three BLOCKs in a row — " + "; ".join(reasons.splitlines()), ov.LEDGER_SHOWN)
    _emit_block(FRESH_THREE_BLOCKS_REASON.format(unit=unit, id=request_id, finding=finding, reasons=reasons, parked=parked),
                THREE_BLOCKS_HUMAN.format(unit=unit, reasons=reasons, parked=parked))


def _answer_pending(project_dir: Path, envelope: dict[str, object], message: str, waiting: dict[str, object]) -> str | None:
    """A request is waiting. Returns the text that hands its verdict to the builder, or None when
    the verdict ends the matter without a word (a manual audit: the report is the human's).
    Does not return when the request must be repeated, waits for a running agent, or is parked."""
    import overseer_verdict as ov

    request_id = str(waiting["id"])
    row = ov.verdict_for(project_dir, request_id)
    if row is None or row.get("verdict") == ov.INVALID:
        if HALT_MARKER_RE.search(message):   # the builder stops for real: the request dies with the turn
            ov.drop_pending(project_dir)
            _drop_request(project_dir)
            _halt_passthrough(project_dir, envelope, message)
        if row is None and waiting.get("launched") and envelope.get("background_tasks"):
            _passthrough()   # the agent runs in the background; its end re-invokes the session
        asks = int(str(waiting.get("asks", 1)))
        why = str(row["reason"]) if row else ("the agent left no verdict" if waiting.get("launched") else "the agent was not launched")
        if asks >= ov.MAX_ASKS:
            ov.park(project_dir, str(waiting.get("unit_key") or request_id),
                    f"audit request {request_id} got no valid verdict in {asks} requests: {why}",
                    (ov.REQUESTS_REL / request_id).as_posix())
            ov.drop_pending(project_dir)
            _drop_request(project_dir)
            _passthrough()
        ov.write_json(project_dir / ov.PENDING_REL, dict(waiting) | {"asks": asks + 1, "schema_errors": 0})
        _emit_block(FRESH_REQUEST_AGAIN_REASON.format(id=request_id, why=why[:300], asks=asks + 1, limit=ov.MAX_ASKS))
    ov.drop_pending(project_dir)
    if waiting.get("origin") == "manual":
        return None
    verdict, check = str(row["verdict"]), row.get("check")
    finding = (f"#{check} " if check else "") + str(row.get("reason", ""))
    if verdict == "PASS":
        return CONTINUE_REASON + _lesson_request(project_dir)
    if verdict == "BLOCK":
        unit = str(row.get("unit_key", ""))
        count = ov.blocks_in_a_row(project_dir, unit)
        if count >= ov.MAX_BLOCKS:
            # The row restarts the count: after the owner's answer the unit gets three attempts again.
            blocks = ov.last_blocks(project_dir, unit)
            ov.append_row(project_dir, {"utc": ov.utc_now(), "request": request_id, "unit_key": unit, "verdict": "PARK",
                                        "reason": f"{count} BLOCKs in a row"})
            _record_audit(project_dir, message)
            _three_blocks(project_dir, unit, request_id, finding, blocks)
        return FRESH_BLOCK_REASON.format(id=request_id, count=count, limit=ov.MAX_BLOCKS, finding=finding)
    return FRESH_ROUTE_REASON.format(verdict=verdict, id=request_id, finding=finding)


def _main_fresh(envelope: dict[str, object], project_dir: Path) -> NoReturn:
    """The overseer is a separate agent (see the module docstring, WHO AUDITS)."""
    import overseer_verdict as ov

    message = _str_field(envelope, "last_assistant_message")
    waiting = ov.pending(project_dir)
    answer = _answer_pending(project_dir, envelope, message, waiting) if waiting is not None else None
    if waiting is not None and answer is None:
        _passthrough()

    # A new claim is audited whatever else the message says — a halt marker beside the sentinel
    # does not buy the unit out of its audit.
    unit, refused = (None, "none") if _phase_is_plan(project_dir) else _claim(project_dir, envelope, message)
    if unit is not None:
        _record_audit(project_dir, message)
        changed = _contract_changed(project_dir)
        if changed is not None:
            contract, fingerprint = changed
            _emit_block(CONTRACT_CHANGED_REASON.format(contract=contract.relative_to(project_dir).as_posix(),
                                                       fingerprint=fingerprint.relative_to(project_dir).as_posix()))
        testing_reason = _testing_block(project_dir)
        if testing_reason is not None:
            _emit_block(TESTING_REASON.format(reason=testing_reason[:1].upper() + testing_reason[1:]))
        escalation = _open_gate_escalation(project_dir)
        request = ov.make_request(
            project_dir, message, origin="hook", unit=unit, transcript_path=_str_field(envelope, "transcript_path"),
            gate_allows_text=_gate_allow_review(project_dir),
            gate_escalation=f"{escalation[0]}: {escalation[1]}" if escalation else "")
        text = FRESH_REQUEST_REASON.format(id=request["id"])
        if escalation is not None:
            text += GATE_OPEN_NOTICE.format(stamp=escalation[0], scope=escalation[1])
        _emit_block((f"{answer}\n\nYour message already claims the unit again, so the next audit is requested now.\n\n"
                     if answer and "OVERSEER_PASS recorded" not in answer else "") + text)
    if answer is not None:
        _emit_block(answer)

    if not HALT_MARKER_RE.search(message):
        _claim_refused(project_dir, envelope, refused)
    if not _phase_is_plan(project_dir):
        _sentinel_unseen(project_dir, envelope, message)
    if HALT_MARKER_RE.search(message):
        _drop_request(project_dir)
        _refuse_halt_while_queue_moves(project_dir, message)
        _refuse_halt_after_named_work(project_dir, message)
        _halt_passthrough(project_dir, envelope, message)
    if PASS_MARKER_RE.search(message) and not _same_continue_message(project_dir, message):
        _emit_block(FRESH_PASS_IGNORED_REASON)
    if REQUEST_TYPED_RE.search(message) and not _same_continue_message(project_dir, message):
        _emit_block(FRESH_REQUEST_TYPED_REASON)
    _process_ask(project_dir, envelope, message)
    _refuse_announced_work(project_dir, envelope, message)
    _passthrough()


def _refuse_halt_while_queue_moves(project_dir: Path, message: str) -> None:
    """Board 314: an AWAITING_OWNER / SLICE_COMPLETE halt does not end the turn while a slice of the DAG can
    start (slice_queue.py). Told once for each queue: when the same slices are named again, the builder has
    seen the refusal and the halt passes — a DAG the hook misreads never holds a session. In the planning
    phase a halt is a planning gate (the frame, an oscillating loop), and passes."""
    if not QUEUE_HALT_RE.search(message) or _phase_is_plan(project_dir):
        return
    import slice_queue

    slices = slice_queue.startable(project_dir)
    if not slices:
        return
    seen = project_dir / ".claude" / "state" / "overseer" / ".halt_refused"
    digest = _message_digest("\n".join(slices))
    try:
        if seen.is_file() and seen.read_text(encoding="utf-8").strip() == digest:
            return
        seen.parent.mkdir(parents=True, exist_ok=True)
        seen.write_text(digest + "\n", encoding="utf-8")
    except OSError:
        return
    _emit_block(HALT_REFUSED_REASON.format(slices=", ".join(slices), first=slices[0]))


def named_next_work(message: str) -> str | None:
    """Board 211: the words in which a message announces the next work it takes up, or None. Marker lines,
    code spans and quotes are not read; a sentence that ties the work to the owner's answer does not count."""
    for line in message.splitlines():
        if re.match(_MARKER_PREFIX, line):
            continue
        for sentence in re.split(r"(?<=[.!?;])\s+", _QUOTED_RE.sub(" ", line)):
            # board 2712: the condition is read per clause — «далі беру J-2, а після рішення …» is still independent —
            # and a condition, once said, governs every clause after it («після відповіді беру J-2, а далі пишу J-3»)
            conditioned = False
            for clause in _CLAUSE_SPLIT_RE.split(sentence):
                conditioned = conditioned or bool(AFTER_ANSWER_RE.search(clause))
                if NEXT_WORK_RE.search(clause) and not conditioned:
                    return sentence.strip()[:160]
    return None


def _refuse_halt_after_named_work(project_dir: Path, message: str) -> None:
    """Board 211: an AWAITING_OWNER halt in a message that names the next work itself goes back to that work,
    once per message — in the planning phase too, where the design commands live and no DAG is read."""
    if not AWAITING_HALT_RE.search(message):
        return
    phrase = named_next_work(message)
    if phrase is None:
        return
    seen = project_dir / ".claude" / "state" / "overseer" / ".halt_next_refused"
    digest = _message_digest(message)
    try:
        if seen.is_file() and seen.read_text(encoding="utf-8").strip() == digest:
            return
        seen.parent.mkdir(parents=True, exist_ok=True)
        seen.write_text(digest + "\n", encoding="utf-8")
    except OSError:
        return
    _emit_block(HALT_NEXT_REFUSED_REASON.format(phrase=phrase))


def _halt_notified(project_dir: Path, envelope: dict[str, object], message: str) -> None:
    """Board 605: a halt reaches the owner — a `PushNotification` call in the turn, or one refusal saying so.
    Not under the board runner; a transcript that cannot be read in the budget does not hold the stop."""
    if not HALT_MARKER_RE.search(message) or os.environ.get("CLAUDE_UNATTENDED_SESSION") == "1":
        return
    import overseer_verdict

    transcript = _str_field(envelope, "transcript_path")
    if not transcript:   # no turn to read (a hand-fed envelope): the hook cannot tell, the stop is not held
        return
    try:
        events = _within_budget(lambda: overseer_verdict.turn_events(transcript))
    except _OverBudget:
        return
    if any(e["tool"] == PUSH_TOOL for e in events):
        return
    halts = [m for m in HALT_LINE_RE.finditer(message) if HALT_MARKER_RE.match(m.group(0))]
    lines = [m.group(0).strip() for m in halts]
    why = next((m.group("why").strip() for m in halts if m.group("why").strip()), "")
    seen = project_dir / ".claude" / "state" / "overseer" / ".halt_unnotified"
    example = f"{project_dir.name}: {why[:90]}" if why else f"{project_dir.name}: чекає вашої відповіді — <що відповісти>"
    _tell_once(seen, _message_digest("\n".join([*lines, transcript])), HALT_UNNOTIFIED_REASON.format(example=example))


def _process_ask(project_dir: Path, envelope: dict[str, object], message: str) -> None:
    """Boards 419 and 323: a turn that stops for the owner — a halt line that waits for the owner, a question at the end, a
    go-ahead asked in words — is refused once per message (owner_question.judge_stop) when it names no reason of the three
    (`Причина зупинки: людина | передумова | рішення`), when the reason line stands but the question is about the engine's
    own process, or when the question, a halt line or the turn's `PushNotification` names a record's code without words.
    The owner, 2026-11-29: «Чи варто мене кликати?»; 2026-12-02, to a session that asked about «J-2, J-3, J-4, J-9»: «Я маю
    кожне гімно на пам'ять знати? … Про що ти мене питаєш?». Each refusal is a line in the anomaly journal."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "unattended"))
        import owner_question
    except ImportError:   # an install without the board: nothing to judge by
        return
    if not owner_question.stops_for_owner(message):
        return
    seen = project_dir / ".claude" / "state" / "overseer" / ".process_ask"
    digest = _message_digest(message)
    try:
        if seen.is_file() and seen.read_text(encoding="utf-8").strip() == digest:
            return
    except OSError:
        return
    refusals = owner_question.judge_stop(message, _turn_notice(envelope))
    if not refusals:
        return
    try:
        seen.parent.mkdir(parents=True, exist_ok=True)
        seen.write_text(digest + "\n", encoding="utf-8")
    except OSError:
        return
    _note_anomaly(project_dir, "хід зупинився для власника: " + "; ".join(f"{k} ({d})" for k, d in refusals),
                  "Stop hook відмовив один раз (задача 323)", source=OWNER_STOP_SOURCE)
    _emit_block(owner_question.stop_refusal(refusals))


def _turn_notice(envelope: dict[str, object]) -> str:
    """The text of the `PushNotification` calls of this turn (board 323: the notification speaks in words too)."""
    events = _turn_tools(envelope) or []
    return "\n".join(" ".join(str(v) for v in (e["input"].values() if isinstance(e["input"], dict) else [e["input"]]))
                     for e in events if e["tool"] == PUSH_TOOL)


def _turn_tools(envelope: dict[str, object]) -> list[dict[str, object]] | None:
    """The tool calls of this turn, or None when the transcript is absent or not read within the budget."""
    import overseer_verdict

    transcript = _str_field(envelope, "transcript_path")
    if not transcript:
        return None
    try:
        return _within_budget(lambda: overseer_verdict.turn_events(transcript))
    except _OverBudget:
        return None


def _operator_request_open(project_dir: Path) -> bool:
    """An open request to the operator for this project: `<date>-<project>-….md` in the requests folder (or taken, as
    `done/<stem>.request.md`), no answer `done/<stem>.md`, and a `Дедлайн:` line not yet past."""
    folder = os.environ.get("OPERATOR_REQUESTS_DIR") or _load_project_env(project_dir).get("OPERATOR_REQUESTS_DIR", "")
    if not folder:
        return False
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "unattended"))
        from session_watchdog import DEADLINE_LINE, deadline_of
    except ImportError:
        return False
    import time

    requests = Path(folder).expanduser()
    done = requests.parent / "done"
    mine = re.compile(r"^\d{4}-\d{2}-\d{2}-" + re.escape(project_dir.name) + r"-")
    for path in [*requests.glob("*.md"), *done.glob("*.request.md")] if requests.is_dir() else []:
        stem = path.name.removesuffix(".md").removesuffix(".request")
        if not mine.match(stem) or (done / f"{stem}.md").exists():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if DEADLINE_LINE.search(text) and deadline_of(text, 0.0, 0.0) > time.time():
            return True
    return False


def _wake_recorded(project_dir: Path) -> bool:
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "unattended"))
        import wake_at
    except ImportError:
        return False
    return bool(wake_at.open_records(project_dir))


def _promise_kept(project_dir: Path, envelope: dict[str, object], kind: str) -> bool:
    """(б) and (в) pass when the wait is real; the transcript unread in the budget does not hold the turn."""
    if kind == "own":
        return False
    if kind == "time" and _wake_recorded(project_dir):
        return True
    if kind == "event" and (envelope.get("background_tasks") or _operator_request_open(project_dir)):
        return True
    import turn_promise

    events = _turn_tools(envelope)
    if events is None:
        return bool(_str_field(envelope, "transcript_path"))   # a transcript too slow to read: not held
    return turn_promise.kept(kind, [(str(event["tool"]), event["input"]) for event in events])


def _refuse_announced_work(project_dir: Path, envelope: dict[str, object], message: str) -> None:
    """Board 322: a turn with no halt line and no question to the owner that promises work of its own goes back to it,
    once per message, unless the promise waits on something real (see PROMISE_REASONS)."""
    import turn_promise

    if HALT_MARKER_RE.search(message) or turn_promise.asks_owner(message):
        return
    if PASS_MARKER_RE.search(message) or REQUEST_TYPED_RE.search(message):
        return   # a typed verdict or request has its own answer (told once); a second refusal adds nothing
    found = turn_promise.promise(message)
    if found is None:
        return
    kind, phrase = found
    seen = project_dir / ".claude" / "state" / "overseer" / PROMISE_STATE
    digest = _message_digest(message)
    try:
        if seen.is_file() and seen.read_text(encoding="utf-8").strip() == digest:
            return
    except OSError:
        return
    if _promise_kept(project_dir, envelope, kind):
        return
    try:
        seen.parent.mkdir(parents=True, exist_ok=True)
        seen.write_text(digest + "\n", encoding="utf-8")
    except OSError:
        return
    _note_anomaly(project_dir, f"хід закінчився обіцянкою ({kind}) без дії: «{phrase}»",
                  "Stop hook повернув сесію до роботи один раз (задача 322)")
    _emit_block(PROMISE_REASONS[kind].format(phrase=phrase, project=project_dir.name))


def _note_anomaly(project_dir: Path, what: str, done: str, source: str = PROMISE_SOURCE) -> None:
    """A line in the board's anomaly journal (board 035); best effort — no board, no line."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "unattended"))
        import board

        board.note(project_dir, source, what, done)
    except (ImportError, OSError, ValueError, TypeError, AttributeError):
        pass


def _halt_passthrough(project_dir: Path, envelope: dict[str, object], message: str) -> NoReturn:
    _process_ask(project_dir, envelope, message)
    _halt_notified(project_dir, envelope, message)
    _passthrough()


def _main_unwired(envelope: dict[str, object], project_dir: Path) -> NoReturn:
    """The project's settings lack the overseer's handlers: nothing could record a verdict, so no
    request is made. A claim is answered once with the way out; everything else is as usual."""
    message = _str_field(envelope, "last_assistant_message")
    if not _phase_is_plan(project_dir) and _claimed_unit(project_dir, envelope, message) is not None:
        _record_audit(project_dir, message)
        _emit_block(NOT_WIRED_REASON, NOT_WIRED_HUMAN)
    if not _phase_is_plan(project_dir):
        _sentinel_unseen(project_dir, envelope, message)
    _process_ask(project_dir, envelope, message)
    _halt_notified(project_dir, envelope, message)
    _refuse_announced_work(project_dir, envelope, message)
    _passthrough()


def main() -> NoReturn:
    envelope = _read_envelope()
    if "--dry-run" in sys.argv[1:]:
        _emit_block(DRY_RUN_REASON)

    import overseer_verdict

    project_dir = _get_project_dir()
    if not overseer_verdict.wired(project_dir):
        _main_unwired(envelope, project_dir)
    _main_fresh(envelope, project_dir)


if __name__ == "__main__":
    main()
