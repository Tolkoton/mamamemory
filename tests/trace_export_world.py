"""Test helpers of the slice trace-candidates: trace rows of the shape «Premise verified» names,
the real rows of the probe written out by hand, a run of `trace_export.main` on a `tmp_path` with fake
readers, the files it writes.

Written by the slice tester from the sealed contract `.engine/slices/trace-candidates.md` («Seam
(contract)», «Hardest seams», «Invariants»), without the code. The probe rows are copied by hand from
`evals/local/turns/probe-2026-11-20.json` (outside git; every row there is the test account `walker`), in
the order `gcloud` gave them (newest write first): the long lists (the route's `titles`, the draft's
`tasks`) and the proposal texts are shortened, every other field is as it was. No person's Google `sub` is
used: `OWNER` and the other ids are made up. Every run of `main` checks that the repository's own
`evals/local/` did not change.
"""

import copy
import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mamamemory import trace_export

REPO = Path(__file__).resolve().parents[1]
OWNER = "1234567890"
"""A made-up Google `sub` (digits only) the accounts file names."""
OTHER = "5550001112"
"""A made-up Google `sub` the accounts file does not name."""
CLOCK = datetime(2026, 11, 21, 10, 41, 18, tzinfo=UTC)
MARK = "20261121T104118Z"
LATER = datetime(2026, 11, 21, 15, 2, 3, tzinfo=UTC)
LATER_MARK = "20261121T150203Z"
REMINDER = "Є траси акаунтів поза переліком — перед читанням переглянути доступ (F8 Deferred: маскування)"
BERLIN = "Europe/Berlin"
MEMORY = "# MEMORY.md\n\n## Фокус\n\n## Що де лежить\n- Поки нічого не збережено."
CARD = "Задачі в списку:\n• Купити ліки\n• Подзвонити нотаріусу"
PLAN = (
    "Пропоную:\nсубота, 21 листопада, 09:00–10:00 — Подзвонити нотаріусу\n"
    "Без часу: Оплатити світло, Купити хліб\nЗаписати?"
)
WHEN_Q = "Коли «Подзвонити нотаріусу»? Скажіть день і годину."
WHICH = "Не зрозуміла, котру саме. Скажіть її назву."
CANNOT = "Не зрозуміла. Скажіть «що ти вмієш?» — розкажу."
FAILED = "Не вдалося, спробуйте ще раз."
TITLES = ["Оплатити світло", "Полити квіти", "Купити ліки тату", "Подзвонити нотаріусу", "Купити хліб"]

# ------------------------------------------------------------------ the probe's real rows (walker), by hand

M_D8DD = "d8dd5d5b0737469da82e207b453df362"
M_78C6 = "78c659ded1f74afc8b6fa4a349b859d4"
M_5C63 = "5c63765b4108412f86bdee2cf249346c"
M_BA40 = "ba40864546534f7994f663b7b77440f3"
M_4ACC = "4acc14b2d8604a2bbf6b1ca647e52087"
M_0C4E = "0c4e9cfe099b43ad9e064b9cb9698cf1"
M_0FF3 = "0ff367691f3b45c19749788da766dc56"
M_109E = "109ef48625dd4fefa80d702cd8df6401"
PROBE_IDS = [M_D8DD, M_78C6, M_5C63, M_BA40, M_4ACC, M_0C4E, M_0FF3, M_109E]
"""The message ids of the probe in the order `gcloud` gave them: newest write first."""

_REVISION = "mamamemory-walker-00013-but"
_X_0C4E = {
    "answered": WHEN_Q,
    "at": "2026-11-20T17:55:51.292080+00:00",
    "message_id": M_0C4E,
    "said": "додай задачу подзвонити нотаріусу",
}
_X_4ACC = {
    "answered": PLAN,
    "at": "2026-11-20T17:55:56.016210+00:00",
    "message_id": M_4ACC,
    "said": "завтра о дев'ятій",
}
_X_BA40 = {
    "answered": CARD,
    "at": "2026-11-20T17:56:03.095219+00:00",
    "message_id": M_BA40,
    "said": "які в мене задачі?",
}
_X_5C63 = {
    "answered": WHICH,
    "at": "2026-11-20T17:56:19.022942+00:00",
    "message_id": M_5C63,
    "said": "видали його",
}
_X_109E = {
    "answered": CARD,
    "at": "2026-11-20T17:54:57.434623+00:00",
    "message_id": M_109E,
    "said": "які в мене задачі?",
}


def _task(
    task_id: str, order: int, title: str, day: str | None, start: str | None, needs_time: bool
) -> dict[str, Any]:
    return {
        "constraints": {"day": day},
        "duration_min": None,
        "needs_time": needs_time,
        "order": order,
        "source": "speech",
        "start_local": start,
        "task_id": task_id,
        "title": title,
        "written": {"closed": False, "event_id": None, "tasks_id": None},
    }


_DRAFT_4ACC = {
    "asked_at": "2026-11-20T17:55:51.292080+00:00",
    "horizon_end": "2026-11-27T13:45:52.734224+00:00",
    "mode": "add",
    "plan_id": "f2c4505ac5774460b163beb063e78602",
    "state": "asking_duration",
    "t0": "2026-11-20T17:49:06.364781+00:00",
    "tasks": [
        _task("t1", 0, "Оплатити світло", None, None, False),
        _task("t28", 27, "Подзвонити нотаріусу", "2026-11-21", "2026-11-21T09:00:00", True),
        _task("t29", 28, "Купити хліб", None, None, False),
    ],
    "tz": "Europe/Berlin",
}


def _probe_row(
    message_id: str,
    at: str,
    conversation: str,
    text: str,
    path: list[dict[str, Any]],
    reply: tuple[str, str],
    calls: list[tuple[str, str, str, float]],
    seconds: float,
    intent: str | None,
    tools: list[str],
) -> dict[str, Any]:
    return {
        "account": "walker",
        "at": at,
        "calls": [{"model": m, "outcome": o, "seconds": s, "type": t} for t, m, o, s in calls],
        "context_cut": False,
        "conversation": conversation,
        "error": None,
        "event": "turn",
        "intent": intent,
        "message_id": message_id,
        "path": path,
        "reply": {"kind": reply[0], "text": reply[1]},
        "revision": _REVISION,
        "seconds": seconds,
        "text": text,
        "tools": [{"args": {}, "name": name} for name in tools],
    }


def _loop(now: str, exchanges: list[dict[str, Any]], result: str) -> dict[str, Any]:
    return {
        "input": {"exchanges": exchanges, "memory": MEMORY, "now": now, "zone": BERLIN},
        "result": result,
        "step": "loop",
    }


_S4 = "sonko-s4-175550"
_PROP = "sonko-s4-prop-test"
_HYDROGEN = "gemini-4-hydrogen"
_LITE = "gemini-3.5-flash-lite"
_PROBE: list[dict[str, Any]] = [
    _probe_row(
        M_D8DD,
        "2026-11-20T17:56:28.180135+00:00",
        _S4,
        "які в мене задачі?",
        [
            {
                "input": {
                    "asked": None,
                    "reply_to": {"id": "f2c4505ac5774460b163beb063e78602", "kind": "plan"},
                    "titles": TITLES,
                },
                "result": "tasks",
                "step": "route",
            }
        ],
        ("card", CARD),
        [("route", _LITE, "ok", 0.693)],
        0.761,
        "tasks",
        [],
    ),
    _probe_row(
        M_78C6,
        "2026-11-20T17:56:24.208839+00:00",
        _S4,
        "додай задачу купити хліб",
        [_loop("2026-11-20T17:56:24.208839+00:00", [_X_4ACC, _X_BA40, _X_5C63], "tasks_add")],
        ("plan", PLAN),
        [("tools", _HYDROGEN, "ok", 1.967), ("parse_task", _LITE, "ok", 0.767)],
        3.16,
        None,
        ["tasks_add"],
    ),
    _probe_row(
        M_5C63,
        "2026-11-20T17:56:19.022942+00:00",
        _S4,
        "видали його",
        [
            _loop("2026-11-20T17:56:19.022942+00:00", [_X_0C4E, _X_4ACC, _X_BA40], "none"),
            {"input": None, "result": "asked", "step": "which"},
        ],
        ("text", WHICH),
        [("tools", _HYDROGEN, "ok", 4.263)],
        4.45,
        None,
        [],
    ),
    _probe_row(
        M_BA40,
        "2026-11-20T17:56:03.095219+00:00",
        _S4,
        "які в мене задачі?",
        [_loop("2026-11-20T17:56:03.095219+00:00", [_X_0C4E, _X_4ACC], "tasks_list")],
        ("card", CARD),
        [("tools", _HYDROGEN, "ServerError", 12.072), ("tools", _HYDROGEN, "ok", 2.765)],
        15.127,
        None,
        ["tasks_list"],
    ),
    _probe_row(
        M_4ACC,
        "2026-11-20T17:55:56.016210+00:00",
        _S4,
        "завтра о дев'ятій",
        [
            {
                "input": {"draft": _DRAFT_4ACC, "now": "2026-11-20T17:55:56.016210+00:00", "zone": BERLIN},
                "result": "when",
                "step": "short",
            }
        ],
        ("plan", PLAN),
        [("parse_when", "gemini-3.8-flash", "ok", 6.155)],
        6.291,
        None,
        [],
    ),
    _probe_row(
        M_0C4E,
        "2026-11-20T17:55:51.292080+00:00",
        _S4,
        "додай задачу подзвонити нотаріусу",
        [_loop("2026-11-20T17:55:51.292080+00:00", [], "tasks_add")],
        ("when", WHEN_Q),
        [("tools", _HYDROGEN, "ok", 2.756), ("parse_task", _LITE, "ok", 0.87)],
        3.981,
        None,
        ["tasks_add"],
    ),
    _probe_row(
        M_0FF3,
        "2026-11-20T17:55:22.442839+00:00",
        _PROP,
        "які в мене задачі?",
        [_loop("2026-11-20T17:55:22.442839+00:00", [_X_109E], "tasks_list")],
        ("card", CARD),
        [("tools", _HYDROGEN, "ok", 4.446)],
        4.673,
        None,
        ["tasks_list"],
    ),
    _probe_row(
        M_109E,
        "2026-11-20T17:54:57.434623+00:00",
        _PROP,
        "які в мене задачі?",
        [
            _loop("2026-11-20T17:54:57.434623+00:00", [], "none"),
            {"input": {"asked": None, "reply_to": None, "titles": []}, "result": "tasks", "step": "route"},
        ],
        ("card", CARD),
        [
            ("tools", _HYDROGEN, "ServerError", 12.108),
            ("tools", _HYDROGEN, "ServerError", 12.078),
            ("route", _LITE, "ok", 0.553),
        ],
        24.986,
        "tasks",
        [],
    ),
]


def probe_rows(account: str = "walker") -> list[dict[str, Any]]:
    """The eight probe rows, fresh copies, in `gcloud` order; `account` rewrites whose rows they are."""
    return [copy.deepcopy(row) | {"account": account} for row in _PROBE]


def probe(message_id: str, account: str = "walker") -> dict[str, Any]:
    """One probe row by its message id (a fresh copy)."""
    return next(row for row in probe_rows(account) if row["message_id"] == message_id)


# ------------------------------------------------------------------ synthetic rows of the same shape


def loop_input(
    now: str, exchanges: list[dict[str, Any]] | None = None, memory: str = MEMORY
) -> dict[str, Any]:
    return {"memory": memory, "exchanges": list(exchanges or []), "zone": BERLIN, "now": now}


def when_input(now: str) -> dict[str, Any]:
    return {"draft": copy.deepcopy(_DRAFT_4ACC), "zone": BERLIN, "now": now}


def route_input(
    reply_to: dict[str, Any] | None, titles: Sequence[str] = (), asked: str | None = None
) -> dict[str, Any]:
    return {"reply_to": reply_to, "titles": list(titles), "asked": asked}


def step(name: str, input: dict[str, Any] | None = None, result: str = "none") -> dict[str, Any]:
    return {"step": name, "input": input, "result": result}


def call(type: str, outcome: str = "ok", seconds: float = 1.0) -> dict[str, Any]:
    return {"type": type, "model": _HYDROGEN, "seconds": seconds, "outcome": outcome}


def turn(
    message_id: str,
    at: str,
    *,
    account: str = OWNER,
    conversation: str | None = "c-1",
    text: str = "які в мене задачі?",
    reply: tuple[str, str] = ("card", CARD),
    seconds: float = 1.2,
    calls: list[dict[str, Any]] | None = None,
    error: str | None = None,
    path: list[dict[str, Any]] | None = None,
    context_cut: bool = False,
) -> dict[str, Any]:
    """A trace row of the sealed shape; by default a fast, successful loop turn of `OWNER`, a card reply."""
    return {
        "event": "turn",
        "at": at,
        "revision": "mamamemory-00042-abc",
        "account": account,
        "conversation": conversation,
        "message_id": message_id,
        "text": text,
        "path": path if path is not None else [step("loop", loop_input(at), "tasks_list")],
        "context_cut": context_cut,
        "intent": None,
        "tools": [],
        "reply": {"text": reply[1], "kind": reply[0]},
        "calls": calls if calls is not None else [call("tools")],
        "seconds": seconds,
        "error": error,
    }


def by_id(rows: Sequence[dict[str, Any]], flags: Sequence[list[str]]) -> dict[str, list[str]]:
    """Flags keyed by message id, each list sorted (the order inside one row's list is not the contract's)."""
    assert len(flags) == len(rows), (len(flags), len(rows))
    return {row["message_id"]: sorted(f) for row, f in zip(rows, flags, strict=True)}


# ------------------------------------------------------------------ a run of main on tmp_path


@dataclass
class Run:
    code: int
    said: list[str]
    calls: list[tuple[str, str]]
    """(`ids` | `turns`, the filter) of every call of the two readers, in the order they came."""

    def text(self) -> str:
        return "\n".join(self.said)

    def lines(self) -> list[str]:
        return self.text().splitlines()


def write_accounts(root: Path, *lines: str) -> Path:
    path = root / "evals" / "local" / "accounts.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
    return path


def run_main(
    root: Path,
    turns: Sequence[dict[str, Any]] = (),
    ids: Sequence[str] = (),
    *,
    environ: dict[str, str] | None = None,
    at: datetime = CLOCK,
    prepare: bool = True,
    read_turns: Callable[[str], list[dict[str, Any]]] | None = None,
    read_ids: Callable[[str], list[str]] | None = None,
) -> Run:
    """`trace_export.main` on `root` with readers that answer `turns` and `ids` (fresh copies each call)
    and record their filters. `prepare` makes `root/evals/local/turns/` first, as on the operator machine."""
    if prepare:
        (root / "evals" / "local" / "turns").mkdir(parents=True, exist_ok=True)
    calls: list[tuple[str, str]] = []
    said: list[str] = []

    def fake_ids(filter: str) -> list[str]:
        calls.append(("ids", filter))
        return list(ids) if read_ids is None else read_ids(filter)

    def fake_turns(filter: str) -> list[dict[str, Any]]:
        calls.append(("turns", filter))
        return copy.deepcopy(list(turns)) if read_turns is None else read_turns(filter)

    before = repo_local()
    code = trace_export.main(root, dict(environ or {}), fake_turns, fake_ids, lambda: at, said.append)
    assert repo_local() == before, "a test run wrote into the repository's own evals/local/"
    return Run(code, said, calls)


def repo_local() -> dict[str, tuple[int, int]]:
    base = REPO / "evals" / "local"
    if not base.is_dir():
        return {}
    return {
        p.relative_to(base).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns)
        for p in base.rglob("*")
        if p.is_file()
    }


def turns_path(root: Path, mark: str = MARK) -> Path:
    return root / "evals" / "local" / "turns" / f"turns-{mark}.jsonl"


def drafts_path(root: Path, mark: str = MARK) -> Path:
    return root / "evals" / "local" / f"drafts-{mark}.jsonl"


def drafts_files(root: Path) -> list[Path]:
    return sorted((root / "evals" / "local").glob("drafts-*.jsonl"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: Sequence[dict[str, Any]]) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    return path.read_bytes()


def tree(root: Path) -> dict[str, bytes]:
    """Every file under `root`, by its path relative to `root`, with its bytes."""
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def everything_written(root: Path, run: Run) -> str:
    """The text of every file under `root` and of everything `say` got: where a leaked field would show."""
    texts = [data.decode("utf-8", errors="replace") for data in tree(root).values()]
    return "\n".join([*texts, run.text()])


def case_row(case_id: str, kind: str = "loop", expect: dict[str, Any] | None = None) -> dict[str, Any]:
    """A lawful line of `evals/local/*.jsonl` of the given id (as an agent or an earlier run left it)."""
    inputs: dict[str, dict[str, Any]] = {
        "loop": loop_input("2026-11-20T09:00:00+00:00"),
        "route": route_input({"kind": "plan", "id": "p-1"}, ["Купити хліб"]),
        "when": when_input("2026-11-20T09:00:00+00:00"),
    }
    return {
        "id": case_id,
        "kind": kind,
        "phrase": "які в мене задачі?",
        "input": inputs[kind],
        "expect": expect,
        "source": f"trace:{case_id.removeprefix('trace-')}",
    }


# ------------------------------------------------------------------ the filters, read back

_TS = r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00))"
_IDS = r'((?:"[^"]*")(?: OR "[^"]*")*)'
TURNS_RE = re.compile(
    r'jsonPayload\.event="turn" AND timestamp>="' + _TS + r'" AND jsonPayload\.account=\(' + _IDS + r"\)"
)
OTHERS_RE = re.compile(
    r'jsonPayload\.event="turn" AND timestamp>="' + _TS + r'" AND NOT jsonPayload\.account=\(' + _IDS + r"\)"
)


def read_filter(pattern: re.Pattern[str], text: str) -> tuple[datetime, list[str]]:
    """The `since` and the quoted ids of a filter of the contract's form (the whole string must match)."""
    found = pattern.fullmatch(text)
    assert found is not None, text
    return datetime.fromisoformat(found.group(1)), re.findall(r'"([^"]*)"', found.group(2))
