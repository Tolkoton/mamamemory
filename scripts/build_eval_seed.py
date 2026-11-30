"""Builds the eval seed (slice eval-cases, F8 S2): `evals/recent-turns.jsonl` and `evals/when.jsonl`.

`recent-turns` — the 23 cases of `scripts/spike_recent_turns.py` (its phrases, exchanges and MEMORY.md),
the exchanges dated `now` − 2·(len−n) minutes from a fixed `now`. `when` — the owner's answers of
2026-11-20 and the probe of hours in words: every draft is the document `planning.start` writes for its
tasks (the task parse is a stand-in, nothing else is), with the server's flags. No model is called; run it
again after changing the seed's sources and commit both files.

    uv run python scripts/build_eval_seed.py
"""

import copy
import importlib.util
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, cast

from google.oauth2.credentials import Credentials

from mamamemory import planning, walker
from mamamemory.access import Session
from mamamemory.config import EU_TTS_ENDPOINT, FIRESTORE_DATABASE, Config, load_config
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.integrations.store import InMemoryStore

ROOT = Path(__file__).resolve().parents[1]
ZONE = "Europe/Berlin"
SPIKE_NOW = datetime.fromisoformat("2026-11-19T09:00:00+00:00")
ANSWERED_AT = datetime.fromisoformat("2026-11-20T11:35:41+00:00")
PROBED_AT = datetime.fromisoformat("2026-11-20T11:37:05+00:00")
TODAY = "2026-11-20"
THREE = ("Пропрацювати зустріч з Люцом", "Підготувати листи з думками на вакансії від Люца",
         "Продумати скіли для добудови до Unreal Engine")  # fmt: skip
PROBE_HOURS = {  # ~/sonko/done/2026-11-20-mamamemory-probe-words-hours.md
    "давай на другу": "2026-11-20T14:00",
    "на другу дня": "2026-11-20T14:00",
    "о пів на третю": "2026-11-20T14:30",
    "давай о другій": "2026-11-20T14:00",
    "через годину": "2026-11-20T13:37",
    "о дев'ятій вечора": "2026-11-20T21:00",
    "завтра зранку о восьмій": "2026-11-21T08:00",
}


def _spike() -> Any:
    """`scripts/spike_recent_turns.py` as a module: its `CASES` and `MEMORY` are the source of the seed."""
    spec = importlib.util.spec_from_file_location(
        "spike_recent_turns", ROOT / "scripts" / "spike_recent_turns.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _expect(answer: str | None) -> dict[str, Any]:
    """The spike's expected answer as a `loop` expectation."""
    if answer is None or answer == "ask_which":
        return {"no_tool": True}
    if answer.startswith("="):
        return {"tool": answer[1:], "args_contain": {}}
    if answer == "case_move":
        return {"tool": "case_move", "args_contain": {}}
    return {"tool": "tasks_delete", "args_contain": {"*": answer.split("|")}}


def _at(back: int) -> str:
    """The time of an exchange `back` places before `now`: two minutes apart, as the spike dates them."""
    return (SPIKE_NOW - timedelta(minutes=2 * back)).isoformat()


def recent_turns() -> list[dict[str, Any]]:
    spike = _spike()
    rows = []
    for name, exchanges, phrase, answer in spike.CASES:
        items = [
            {"said": said, "answered": answered, "at": _at(len(exchanges) - n)}
            for n, (said, answered) in enumerate(exchanges)
        ]  # fmt: skip
        rows.append({
            "id": name, "kind": "loop", "phrase": phrase,
            "input": {"memory": spike.MEMORY, "exchanges": items, "zone": ZONE, "now": SPIKE_NOW.isoformat()},
            "expect": _expect(answer), "source": "spike:recent-turns-8",
        })  # fmt: skip
    return rows


class TaskParse:
    """The task parse only: the draft's tasks as given; any other call is a mistake of the seed."""

    def __init__(self, tasks: list[dict[str, Any]]) -> None:
        self.tasks = tasks

    def generate_json(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        assert task_type == "parse_task", task_type
        return {"tasks": self.tasks}


def _no_google() -> Credentials:
    raise RuntimeError("the seed signs in to no Google account")


def _config() -> Config:
    return load_config(
        {
            "GCP_PROJECT": "eval-seed", "VERTEX_LOCATION": "eu", "FIRESTORE_DATABASE": FIRESTORE_DATABASE,
            "TTS_ENDPOINT": EU_TTS_ENDPOINT, "REGION": "europe-west3", "OAUTH_CLIENT_ID": "-",
            "OAUTH_CLIENT_SECRET": "-", "SESSION_KEY": "-", "SESSION_MAX_AGE_S": "1", "LOGIN_MAX_AGE_S": "1",
            "BASE_URL": "-", "REQUEST_TIMEOUT_S": "60", "CALL_TIMEOUT_S": "15",
        }
    )  # fmt: skip


def draft(plan_id: str, titles: tuple[str, ...], day: str | None, now: datetime) -> dict[str, Any]:
    """The document `planning.start` writes for these tasks («додай задачу»), asking about the first; its
    random `plan_id` replaced by `plan_id`, so that a rebuild writes the same files."""
    session = Session(account_id="eval-seed", google_credentials=_no_google)
    store = InMemoryStore()
    calendar = GoogleWork(
        walker.MemoryGoogle(now), call_timeout_s=15, deadline=now + timedelta(hours=1), now=lambda: now
    )
    tasks = [
        {"title": t, "needs_time": True, "day": day, "start_local": None, "duration_min": None}
        for t in titles
    ]
    reply = planning.start(
        session, "задачі", ai=cast(AI, TaskParse(tasks)), calendar=calendar, store=store, now=now,
        config=_config(), week=False, replace_asking=True,
    )  # fmt: skip
    assert reply.question is not None and reply.question.kind == "when", reply
    document = store.get(session.account_id, planning.DRAFT_PATH)
    assert document is not None
    return copy.deepcopy(document) | {"plan_id": plan_id}


def _row(task_day: str | None, start: str | None, end: str | None, from_now: bool = False) -> dict[str, Any]:
    row: dict[str, Any] = {"day": task_day, "start": start, "end": end}
    return row | {"from_now": True} if from_now else row


def _when(
    case_id: str, phrase: str, document: dict[str, Any], now: datetime, expect: dict[str, Any]
) -> dict[str, Any]:
    return {
        "id": case_id, "kind": "when", "phrase": phrase,
        "input": {"draft": document, "zone": ZONE, "now": now.isoformat()},
        "expect": expect, "source": "owner:2026-11-20" if case_id.startswith("owner") else "probe:hours",
    }  # fmt: skip


def when() -> list[dict[str, Any]]:
    owners = draft("seed-owner-three-tasks", THREE, TODAY, ANSWERED_AT)
    answer = (
        "Давай став від зараз і десь так до 15 по 1:00 опрацювати зустріч з Lutz, проаналізувати. Дальше "
        "від 1:00, скажем так, до 3:00 підготувати презентації мене на вакансії, які мені подав Lutz. І "
        "третя, там, скажем так, з 3:00 до 6:00 зробити ці скіли для апворка, щоби аналізували щоб робити"
        " пропозиції, щоб подаватися на Upwork."
    )
    notary = draft("seed-owner-notary", ("подзвонити нотаріусу",), None, ANSWERED_AT)
    # 12:35 Berlin: «12:30» today is already past — when-exits step 5 asks again, the task keeps no time.
    first_at = {"times": {"t1": _row(None, None, None)}}
    tomorrow = {"times": {"t1": _row("2026-11-21", "2026-11-21T09:00", None)}}
    no = {"not_answer": True}
    rows = [
        _when("owner-three-tasks-at-once", answer, owners, ANSWERED_AT, {"times": {
            "t1": _row(TODAY, f"{TODAY}T12:35", f"{TODAY}T13:15", from_now=True),
            "t2": _row(TODAY, f"{TODAY}T13:00", f"{TODAY}T15:00"),
            "t3": _row(TODAY, f"{TODAY}T15:00", f"{TODAY}T18:00"),
        }}),
        _when("owner-twelve-thirty", "12:30", owners, ANSWERED_AT, first_at),
        _when("owner-tomorrow-at-nine", "завтра о дев'ятій", notary, ANSWERED_AT, tomorrow),
        # proposal-content (f10 S4, P-ANY-DATE): a date beyond the 8 listed days, the spike's phrases (3/3).
        _when("s4-far-date-hour", "15 грудня о 10-й", notary, ANSWERED_AT,
              {"times": {"t1": _row("2026-12-15", "2026-12-15T10:00", None)}}),
        _when("s4-far-date-next-year", "5 січня", notary, ANSWERED_AT,
              {"times": {"t1": _row("2027-01-05", None, None)}}),
        _when("owner-not-an-answer-question", "які в мене задачі?", owners, ANSWERED_AT, no),
        _when("owner-not-an-answer-new-task", "додай задачу купити хліб", owners, ANSWERED_AT, no),
    ]  # fmt: skip
    probe = draft("seed-probe-hours", ("Підготувати листи з думками на вакансії",), TODAY, PROBED_AT)
    probe["tasks"] = [t | {"task_id": "t2"} for t in probe["tasks"]]
    for n, (phrase, start) in enumerate(PROBE_HOURS.items(), start=1):
        rows.append(
            _when(
                f"probe-hours-{n}", phrase, probe, PROBED_AT, {"times": {"t2": _row(start[:10], start, None)}}
            )
        )
    # The clock path on a bare hour still ahead: the same «12:30», an hour earlier (11:35 Berlin).
    early = PROBED_AT - timedelta(hours=1, minutes=1, seconds=24)
    before = draft("seed-probe-clock", ("Підготувати листи з думками на вакансії",), TODAY, early)
    rows.append(
        _when(
            "probe-clock-twelve-thirty",
            "12:30",
            before,
            early,
            {"times": {"t1": _row(TODAY, f"{TODAY}T12:30", None)}},
        )
    )
    return rows


def _write(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    print(f"{path.relative_to(ROOT)}: {len(rows)} cases")


def main() -> int:
    _write(ROOT / "evals" / "recent-turns.jsonl", recent_turns())
    _write(ROOT / "evals" / "when.jsonl", when())
    return 0


if __name__ == "__main__":
    sys.exit(main())
