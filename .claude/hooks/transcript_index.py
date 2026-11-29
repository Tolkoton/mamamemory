#!/usr/bin/env python3
"""The one reader of session transcripts for every hook: never the whole file, an index instead (board 320).

A transcript is append-only JSONL and grows without bound: mamamemory's TUI session reached 422 MB, and
`overseer_verdict` read it whole three times per Stop — 5.7–6.1 s each — so `overseer_stop.py` ran out of its
10 s and every `=== UNIT 1 COMPLETE ===` for four days ended `hook_cancelled`, the session idle ≈58 h.

What the hooks need from a transcript is small, and it sits at the ends of the file:

  * the CURRENT TURN — everything after the last genuine user message (`current_turn`): the tool calls of the
    claim, its text blocks. Its start is found once and kept: a cursor per transcript in
    `.claude/state/transcript-index/<digest>.json` holds the byte offset of the last complete line read, the
    offset where the current turn begins and how many turns began since the index was built. Each call reads
    only the bytes appended after the cursor. With no cursor yet, or when the file no longer matches it (it
    got shorter, or the bytes at the cursor or at its head changed — a file rewritten in place), the turn's
    start is found FROM THE TAIL: lines are read backwards from the end to the last boundary, never from 0.
  * the LAST matching line of a subagent's transcript (`last_matching`: the `SubagentHandback` call), read
    backwards from the end, and the FIRST one (`first_matching`: the agent's prompt), read forwards and
    stopping there.
  * every tool call the session made (`tool_uses`, for `shared_tree.own_files`): the only reader that needs the
    whole history. It keeps the calls that write — edit tools, Bash, the agent tool — in their own cursor
    file, so the full read happens once, line by line, and after that only the appended bytes are read.

Why an index and not the owner's two other ideas (the report of 320 holds the comparison): a compacted copy of
the transcript still has to be written by someone reading the original, duplicates hundreds of MB and drifts
from it; a graph of events answers questions the hooks do not ask. The hooks ask "where does this turn begin"
and "what was appended since", which a byte offset answers exactly.

The turn number (`turn_number`) counts the turns seen since the index was built, so after a rebuild from the
tail it starts again from 1: it tells two turns apart only together with the turn's start (`turn_id`).

Where the cursor cannot be kept (no `.claude/` in the project dir: a bare test directory), everything still
works, from the tail, without a cursor.
"""
from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

JsonObj = dict[str, Any]
STATE_REL = Path(".claude/state/transcript-index")
CHUNK = 1 << 20          # bytes read at a time, forwards or backwards
SIG = 256                # bytes compared at the head and just before the cursor to tell a rewritten file
KEPT_INPUT = frozenset({"file_path", "notebook_path", "command", "subagent_type"})   # what a reader of writes needs
WRITER_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit", "Bash", "Agent", "Task"})

_memo: dict[tuple[str, int, int], tuple[JsonObj, list[JsonObj]]] = {}


# ------------------------------------------------------------------ records


def is_turn_boundary(record: object) -> bool:
    """A genuine user message: a string `content` (a Stop hook's feedback reaches the transcript as one too)."""
    if not isinstance(record, dict) or record.get("type") != "user":
        return False
    message = record.get("message")
    return isinstance(message, dict) and isinstance(message.get("content"), str)


def _parse(line: bytes) -> object:
    try:
        return json.loads(line)
    except ValueError:
        return None


def _could_be_boundary(line: bytes) -> bool:
    """A cheap test before parsing: a boundary is a `user` record whose content is a string."""
    return b'"user"' in line and b'"content"' in line


# ------------------------------------------------------------------ the cursor


def _state_dir() -> Path | None:
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    return root / STATE_REL if (root / ".claude").is_dir() else None


def _state_file(path: Path, kind: str) -> Path | None:
    folder = _state_dir()
    if folder is None:
        return None
    key = hashlib.sha256(str(path.resolve()).encode("utf-8", "surrogateescape")).hexdigest()[:24]
    return folder / f"{key}.{kind}.json"


def _load(file: Path | None) -> JsonObj | None:
    if file is None or not file.is_file():
        return None
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _save(file: Path | None, data: JsonObj) -> None:
    if file is None:
        return
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        tmp = file.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        tmp.replace(file)
    except OSError:
        pass


def _sig(handle: Any, end: int) -> str:
    """A digest of the SIG bytes that end at `end`: the same bytes mean the same file up to there."""
    start = max(0, end - SIG)
    handle.seek(start)
    return hashlib.sha256(handle.read(end - start)).hexdigest()[:16]


def _matches(handle: Any, size: int, state: JsonObj | None) -> bool:
    """The cursor still describes this file: as long, the same head, the same bytes before the cursor."""
    if not state:
        return False
    try:
        offset, head = int(state["offset"]), int(state["head_len"])
    except (KeyError, TypeError, ValueError):
        return False
    if size < offset or size < head:
        return False
    return _sig(handle, head) == state.get("head") and _sig(handle, offset) == state.get("at")


def _stamp(handle: Any, state: JsonObj) -> JsonObj:
    head = min(SIG, int(state["offset"]))
    return state | {"head_len": head, "head": _sig(handle, head), "at": _sig(handle, int(state["offset"]))}


# ------------------------------------------------------------------ reading lines without the whole file


def _lines_backwards(handle: Any, end: int) -> Iterator[tuple[int, bytes]]:
    """(start offset, line) from `end` back to the head, one chunk at a time. The first piece is what follows
    the last newline before `end` — empty when the file ends with one, else a line still being written."""
    position, rest = end, b""
    while position > 0:
        step = min(CHUNK, position)
        position -= step
        handle.seek(position)
        parts = (handle.read(step) + rest).split(b"\n")
        offset = position + step + len(rest)
        rest = parts[0]
        for part in reversed(parts[1:]):
            offset -= len(part)
            yield offset, part
            offset -= 1
    yield 0, rest


def _lines_forwards(handle: Any, start: int, end: int) -> Iterator[tuple[int, bytes, bool]]:
    """(end offset just after the newline, line, complete) from `start` to `end`; the last line may lack
    its newline (complete False, its end offset the end of the bytes read)."""
    handle.seek(start)
    position, rest = start, b""
    while position < end:
        block = handle.read(min(CHUNK, end - position))
        if not block:
            break
        position += len(block)
        data = rest + block
        offset = position - len(data)
        parts = data.split(b"\n")
        rest = parts.pop()
        for part in parts:
            offset += len(part) + 1
            yield offset, part, True
    if rest:
        yield position, rest, False


# ------------------------------------------------------------------ the current turn


def _rebuild(handle: Any, size: int) -> JsonObj:
    """The cursor from the tail: the last boundary before the end, read backwards, never from the head."""
    complete: int | None = None
    turn_start, turns = 0, 0
    for start, line in _lines_backwards(handle, size):
        if complete is None:
            complete = start   # what follows is not a complete line yet
            continue
        if line and _could_be_boundary(line) and is_turn_boundary(_parse(line)):
            turn_start, turns = start + len(line) + 1, 1
            break
    return {"offset": complete or 0, "turn_start": turn_start, "turns": turns}


def _advance(handle: Any, size: int, state: JsonObj) -> JsonObj:
    """Read only the complete lines appended after the cursor."""
    offset, turn_start, turns = int(state["offset"]), int(state["turn_start"]), int(state["turns"])
    for line_end, line, complete in _lines_forwards(handle, offset, size):
        if not complete:
            break
        offset = line_end
        if _could_be_boundary(line) and is_turn_boundary(_parse(line)):
            turn_start, turns = line_end, turns + 1
    return {"offset": offset, "turn_start": turn_start, "turns": turns}


def _turn(transcript_path: str) -> tuple[JsonObj, list[JsonObj]]:
    """(the cursor, the user and assistant records of the current turn)."""
    empty: tuple[JsonObj, list[JsonObj]] = ({"offset": 0, "turn_start": 0, "turns": 0}, [])
    if not transcript_path:
        return empty
    path = Path(transcript_path)
    try:
        stat = path.stat()
        key = (str(path), stat.st_size, stat.st_mtime_ns)
        if key in _memo:
            return _memo[key]
        file = _state_file(path, "turn")
        with path.open("rb") as handle:
            size = stat.st_size
            known = _load(file)
            state = _rebuild(handle, size)
            if known is not None and _matches(handle, size, known):
                try:
                    state = _advance(handle, size, known)
                except (KeyError, TypeError, ValueError):
                    pass   # a cursor file of another shape: the tail rebuild above stands
            _save(file, _stamp(handle, state))
            records: list[JsonObj] = []
            for _end, line, _complete in _lines_forwards(handle, int(state["turn_start"]), size):
                record = _parse(line)
                if isinstance(record, dict) and record.get("type") in ("user", "assistant"):
                    records.append(record)
    except OSError:
        return empty
    _memo.clear()
    _memo[key] = (state, records)
    return state, records


def current_turn(transcript_path: str) -> list[JsonObj]:
    """The user and assistant records after the last genuine user message, in order."""
    return _turn(transcript_path)[1]


def turn_number(transcript_path: str) -> int:
    """How many turns began since the index of this transcript was built (see the module docstring)."""
    return int(_turn(transcript_path)[0]["turns"])


def turn_id(transcript_path: str) -> str:
    """Tells this turn from every other one of the same transcript: the byte offset where it begins."""
    state = _turn(transcript_path)[0]
    return f"{state['turns']}@{state['turn_start']}"


# ------------------------------------------------------------------ one line from either end


def last_matching(transcript_path: object, pick: Callable[[JsonObj], object], needle: bytes) -> object:
    """`pick(record)` of the last record, read backwards from the end, for which it is not None; only lines
    holding `needle` are parsed. None when there is none or the file cannot be read."""
    if not transcript_path:
        return None
    try:
        path = Path(str(transcript_path))
        with path.open("rb") as handle:
            for _start, line in _lines_backwards(handle, path.stat().st_size):
                if needle in line:
                    record = _parse(line)
                    found = pick(record) if isinstance(record, dict) else None
                    if found is not None:
                        return found
    except OSError:
        return None
    return None


def first_matching(transcript_path: object, pick: Callable[[JsonObj], object]) -> object:
    """`pick(record)` of the first record for which it is not None, reading forwards and stopping there;
    None when there is none or the file cannot be read."""
    if not transcript_path:
        return None
    try:
        path = Path(str(transcript_path))
        with path.open("rb") as handle:
            for _end, line, _complete in _lines_forwards(handle, 0, path.stat().st_size):
                record = _parse(line)
                found = pick(record) if isinstance(record, dict) else None
                if found is not None:
                    return found
    except OSError:
        return None
    return None


# ------------------------------------------------------------------ the records of a time window


def _epoch(raw: str) -> float | None:
    try:
        return datetime.fromisoformat(raw).timestamp()
    except ValueError:
        return None


def records_since(transcript_path: object, since: float) -> list[JsonObj]:
    """Every timestamped record from the first one at or after `since` (epoch seconds) to the end, in order, plus the
    last one before it; each carries its time as `_t`. Read backwards from the end and stopped at the first record
    older than `since`: a day of a 400 MB transcript, never the whole file (board 505, the idle report). A line is
    parsed only when it holds a timestamp; a line still being written does not parse and is skipped. [] when unreadable."""
    if not transcript_path:
        return []
    found: list[JsonObj] = []
    try:
        path = Path(str(transcript_path))
        with path.open("rb") as handle:
            for _start, line in _lines_backwards(handle, path.stat().st_size):
                if b'"timestamp"' not in line:
                    continue
                record = _parse(line)
                if not isinstance(record, dict):
                    continue
                when = _epoch(str(record.get("timestamp", "")))
                if when is None:
                    continue
                record["_t"] = when
                found.append(record)
                if when < since:
                    break
    except OSError:
        return []
    found.reverse()
    return found


# ------------------------------------------------------------------ every tool call that writes


def _writer_uses(record: object) -> list[list[Any]]:
    if not isinstance(record, dict):
        return []
    message = record.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    uses: list[list[Any]] = []
    for block in content if isinstance(content, list) else []:
        if isinstance(block, dict) and block.get("type") == "tool_use" and isinstance(block.get("input"), dict):
            kept = {k: v for k, v in block["input"].items() if k in KEPT_INPUT}
            uses.append([str(block.get("name", "")), kept, str(record.get("cwd") or "")])
    return uses


def tool_uses(path: Path, keep: frozenset[str] = WRITER_TOOLS) -> list[tuple[str, dict[str, Any], str]]:
    """(tool, input, cwd) of every tool call named in `keep` the transcript holds, in order; of the input only
    the keys in KEPT_INPUT (a Write's content is not kept). The whole history
    is read once; the calls are kept in the cursor file and only appended bytes are read after that. Raises
    OSError when the file cannot be read, as a plain read would."""
    file = _state_file(path, "uses")
    size = path.stat().st_size
    with path.open("rb") as handle:
        known = _load(file)
        offset, uses = 0, []
        if known is not None and _matches(handle, size, known) and known.get("keep") == sorted(keep) \
                and isinstance(known.get("uses"), list):
            offset, uses = int(known["offset"]), list(known["uses"])
        uses = [use for use in uses if isinstance(use, list) and len(use) == 3]
        tail: list[list[Any]] = []
        for line_end, line, complete in _lines_forwards(handle, offset, size):
            if b'"tool_use"' not in line:
                if complete:
                    offset = line_end
                continue
            found = [use for use in _writer_uses(_parse(line)) if use[0] in keep]
            if complete:
                uses.extend(found)
                offset = line_end
            else:
                tail.extend(found)
        _save(file, _stamp(handle, {"offset": offset, "uses": uses, "keep": sorted(keep)}))
    return [(str(t), i, str(c)) for t, i, c in uses + tail]
