#!/usr/bin/env python3
"""A session that read foreign text sends nothing out (board 321).

    untrusted_guard.py mark       PostToolUse: a tool of UNTRUSTED_TOOLS ran → the session is marked
    untrusted_guard.py subagent   SubagentStop: the subagent called such a tool → the session that
                                  started it is marked (its answer carries that text further)
    untrusted_guard.py guard      PreToolUse: a marked session calling a tool of OUTBOUND_TOOLS is refused
    untrusted_guard.py status     prints whether a session id (argument) is marked

WHY. The lethal trifecta: private data, text written by a stranger, and a channel out. Text a
stranger wrote (a job post, a letter, a web page) can carry instructions, and an agent that also
holds a channel out may follow them. The defence the research names: no agent holds all three —
writing and sending belong to an agent that never read the foreign text. Before this hook the
only defence was the permission prompt a person answers with their eyes (upwork-sales-engine
read a job post from the owner's account and held `send_message` in the same session).

THE LISTS live in .claude/project.env, read and never sourced: UNTRUSTED_TOOLS and OUTBOUND_TOOLS,
glob patterns of tool names (fnmatch, case-sensitive), space- or comma-separated. Both empty or
absent → every sub-command is silent and allows everything. A tool in neither list never marks.
A tool only reaches this hook through the matcher it is wired with in settings.json
(`mcp__.*|WebFetch|WebSearch`): a pattern for a tool outside the matcher does nothing.

THE MARK is a file .claude/state/untrusted/<session_id>.json written by this script only. It is
keyed by session_id: a subagent's tool calls arrive with the session id of the session that
started it (its transcript sits under that session), so they mark that session directly;
`subagent` covers a build that gives the subagent an id of its own, by reading the subagent's
transcript when it stops. The mark lasts as long as the session: there is no way to clear it
from inside — a fresh session (or the owner) sends.

FAILING. A crash while judging a tool of OUTBOUND_TOOLS refuses it (fail closed); anything else
fails open, because the tools this hook marks are reads.

Exit codes: 0 always for the hook sub-commands; a refusal is the PreToolUse JSON on stdout.
"""

from __future__ import annotations

import fnmatch
import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

STATE = Path(".claude/state/untrusted")
DRAFTS = Path(".engine/outbound-drafts")
ENV_FILE = Path(".claude/project.env")
KEY_LINE = re.compile(r"^\s*([A-Z_][A-Z0-9_]*)\s*=\s*(.*?)\s*$")


def project_root() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())


def read_env(root: Path) -> dict[str, str]:
    """The keys of project.env, read as text: a hook never runs a project file."""
    try:
        text = (root / ENV_FILE).read_text(encoding="utf-8")
    except OSError:
        return {}
    values: dict[str, str] = {}
    for line in text.splitlines():
        match = KEY_LINE.match(line)
        if not match:
            continue
        value = match.group(2)
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        else:
            value = value.split(" #", 1)[0].strip()
        values[match.group(1)] = value
    return values


def patterns(env: dict[str, str], key: str) -> list[str]:
    return env.get(key, "").replace(",", " ").split()


def matches(tool: str, globs: list[str]) -> str:
    """The first pattern the tool name matches, or ''."""
    return next((g for g in globs if tool and fnmatch.fnmatchcase(tool, g)), "")


def safe_id(session_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", session_id)[:120] or "unknown"


def mark_path(root: Path, session_id: str) -> Path:
    return root / STATE / f"{safe_id(session_id)}.json"


def read_mark(root: Path, session_id: str) -> dict[str, str] | None:
    try:
        data = json.loads(mark_path(root, session_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def write_mark(root: Path, session_id: str, tool: str, via: str) -> None:
    if read_mark(root, session_id) is not None:
        return  # the first foreign read is the one the refusal names
    path = mark_path(root, session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    path.write_text(json.dumps({"session_id": session_id, "tool": tool, "via": via, "at": stamp}) + "\n", encoding="utf-8")


def draft_path(tool: str) -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    name = re.sub(r"[^A-Za-z0-9_-]", "_", tool.split("__")[-1])[:60] or "message"
    return str(DRAFTS / f"{stamp}-{name}.md")


def refusal(tool: str, mark: dict[str, str]) -> dict[str, object]:
    reason = (
        f"untrusted_guard (board 321): this session read foreign text ({mark.get('tool', '?')}, "
        f"{mark.get('via', 'here')}, {mark.get('at', '?')}), so {tool} — a channel out — is refused here: "
        f"text a stranger wrote may carry instructions. Запиши чернетку у файл {draft_path(tool)}; "
        "відправить сесія, яка не читала чужого тексту, або власник."
    )
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def tools_called(transcript: Path) -> list[str]:
    """The names of every tool_use in a transcript (JSON lines); unreadable lines are skipped."""
    names: list[str] = []
    try:
        lines = transcript.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return names
    for line in lines:
        if '"tool_use"' not in line:
            continue
        try:
            content = (json.loads(line).get("message") or {}).get("content")
        except (ValueError, AttributeError):
            continue
        if isinstance(content, list):
            names += [b.get("name", "") for b in content if isinstance(b, dict) and b.get("type") == "tool_use"]
    return names


def on_mark(root: Path, env: dict[str, str], event: dict[str, Any]) -> None:
    tool = str(event.get("tool_name") or "")
    if matches(tool, patterns(env, "UNTRUSTED_TOOLS")):
        via = f"subagent {event['agent_id']}" if event.get("agent_id") else "this session"
        write_mark(root, str(event.get("session_id") or ""), tool, via)


def on_subagent(root: Path, env: dict[str, str], event: dict[str, Any]) -> None:
    globs = patterns(env, "UNTRUSTED_TOOLS")
    path = str(event.get("agent_transcript_path") or "")
    if not globs or not path:
        return
    read = next((n for n in tools_called(Path(path).expanduser()) if matches(n, globs)), "")
    if read:
        agent = event.get("agent_type") or event.get("agent_id") or "?"
        write_mark(root, str(event.get("session_id") or ""), read, f"subagent {agent}")


def on_guard(root: Path, env: dict[str, str], event: dict[str, Any]) -> None:
    tool = str(event.get("tool_name") or "")
    if not matches(tool, patterns(env, "OUTBOUND_TOOLS")):
        return
    mark = read_mark(root, str(event.get("session_id") or ""))
    if mark is not None:
        print(json.dumps(refusal(tool, mark), ensure_ascii=False))


def main(argv: list[str]) -> int:
    sub = argv[1] if len(argv) > 1 else ""
    if sub in ("-h", "--help", ""):
        print(__doc__)
        return 0
    root = project_root()
    if sub == "status":
        mark = read_mark(root, argv[2] if len(argv) > 2 else "")
        print(json.dumps(mark) if mark else "not marked")
        return 0 if mark else 1
    handler = {"mark": on_mark, "subagent": on_subagent, "guard": on_guard}.get(sub)
    if handler is None:
        print(f"unknown sub-command: {sub}", file=sys.stderr)
        return 2
    env = read_env(root)
    if not patterns(env, "UNTRUSTED_TOOLS") and not patterns(env, "OUTBOUND_TOOLS"):
        return 0  # empty lists: the hook is silent
    event: dict[str, Any] = {}
    try:
        loaded = json.load(sys.stdin)
        event = loaded if isinstance(loaded, dict) else {}
        handler(root, env, event)
    except (ValueError, OSError, TypeError, AttributeError, KeyError) as exc:  # closed for a channel out, open otherwise
        tool = str(event.get("tool_name") or "")
        outbound = patterns(env, "OUTBOUND_TOOLS")
        if sub == "guard" and outbound and (not tool or matches(tool, outbound)):
            reason = f"untrusted_guard could not judge {tool or 'the call'} ({exc}); a channel out is refused when unsure."
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                     "permissionDecisionReason": reason}}))
        else:
            print(f"untrusted_guard {sub}: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
