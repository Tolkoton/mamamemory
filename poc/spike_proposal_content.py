# ruff: noqa: E501 — a one-off spike: the prompt text is kept as it was run (results in .engine/artifacts/spikes/)
"""Spike (f10-add-proposal S4, P-ANY-DATE): do `parse_task`, `parse_when` and `parse_edit` (as deployed) resolve a
date beyond the 8 listed days — «15 грудня», «5 січня» (next year), «через два тижні» — with one added sentence
(`ANY_DATE`), and keep a duration named as a range («з 10-ї до 13-ї»)? Writes
.engine/artifacts/spikes/proposal-content-any-date-2026-11-30.json.

    GCP_PROJECT=pocket-lawyer-431614 uv run python poc/spike_proposal_content.py
"""

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from google import genai

from mamamemory import planning
from mamamemory.config import DEFAULT_MODELS, Config
from mamamemory.integrations.ai import AI

MODE = "no-any-date" if os.environ.get("NO_ANY_DATE") else "any-date"
OUT = Path(__file__).resolve().parents[1] / f".engine/artifacts/spikes/proposal-content-{MODE}-2026-11-30.json"
NOW = datetime(2026, 11, 27, 15, 40, tzinfo=UTC)  # Friday, as J-5 AC-16 («сьогодні 27 листопада»)
TZ = ZoneInfo("Europe/Berlin")
WEEKDAY_RULE = "Назва дня тижня без «наступного» — найближчий такий день, сьогоднішній теж."
ANY_DATE = (
    " Дата може бути будь-яка майбутня, не лише з цього списку: «15 грудня», «5 січня», «через два тижні» — "
    "рахуй від «зараз»; число й місяць без року — найближча така дата, що ще не минула."
)


def _with_any_date(prompt: str) -> str:
    if os.environ.get("NO_ANY_DATE"):
        return prompt
    assert WEEKDAY_RULE in prompt, "the weekday rule moved — rebuild the spike"
    return prompt.replace(WEEKDAY_RULE, WEEKDAY_RULE + ANY_DATE, 1)


def _task(task_id: str, title: str, start: str | None, day: str | None) -> dict[str, Any]:
    return {
        "task_id": task_id, "title": title, "needs_time": True, "duration_min": None, "start_local": start,
        "constraints": {"day": day}, "order": 0, "source": "speech",
        "written": {"event_id": None, "tasks_id": None, "closed": False},
    }  # fmt: skip


SHOWN = {"plan_id": "p", "mode": "add", "state": "shown",
         "tasks": [_task("t1", "Стоматолог", "2026-11-28T10:00:00", "2026-11-28") | {"duration_min": 60}]}  # fmt: skip
ASKED = _task("t1", "Нотаріус", None, None)


def _task_case(text: str, start: str, minutes: int | None = None) -> tuple[str, str, Any]:
    def ok(got: dict[str, Any]) -> bool:
        tasks = got.get("tasks") or [got]
        first = tasks[0] if tasks else {}
        if not str(first.get("start_local") or "").startswith(start):
            return False
        return minutes is None or first.get("duration_min") == minutes

    return ("parse_task", text, ok)


CASES: list[tuple[str, str, Any]] = [
    _task_case("15 грудня о 10-й стоматолог", "2026-12-15T10:00"),
    _task_case("5 січня о 14-й нотаріус", "2027-01-05T14:00"),
    _task_case("через два тижні в понеділок о 9-й лікар", "2026-12-07T09:00"),
    _task_case("у суботу з 10-ї до 13-ї перукар", "2026-11-28T10:00", 180),
    _task_case("20 грудня з 11-ї до 14-ї зустріч з Ганною", "2026-12-20T11:00", 180),
    _task_case("завтра о 9-й аптека", "2026-11-28T09:00"),
    (
        "parse_when",
        "15 грудня о 10-й",
        lambda g: str(g.get("start_local") or "").startswith("2026-12-15T10:00"),
    ),
    ("parse_when", "5 січня", lambda g: g.get("day") == "2027-01-05"),
    (
        "parse_edit",
        "перенеси на 15 грудня о 10-й",
        lambda g: g.get("op") == "move" and str(g.get("start_local") or "").startswith("2026-12-15T10:00"),
    ),
    (
        "parse_edit",
        "давай на 3 грудня",
        lambda g: (
            g.get("op") == "move"
            and (g.get("day") == "2026-12-03" or str(g.get("start_local") or "").startswith("2026-12-03"))
        ),
    ),
]


def _call(ai: AI, kind: str, text: str) -> dict[str, Any]:
    if kind == "parse_task":
        prompt, schema = planning._task_prompt(text, NOW, TZ), planning.TASKS_SCHEMA
    elif kind == "parse_when":
        prompt, schema = planning._when_all_prompt(text, ASKED, [ASKED], NOW, TZ), planning.WHEN_ALL_SCHEMA
    else:
        prompt, schema = planning._answer_prompt(SHOWN, text, NOW, TZ), planning.ANSWER_SCHEMA
    return ai.generate_json(kind, _with_any_date(prompt), schema)


def main() -> int:
    config = Config(
        gcp_project=os.environ["GCP_PROJECT"], firestore_database="mamamemory", vertex_location="eu", tts_endpoint="-",
        region="europe-west3", oauth_client_id="-", oauth_client_secret="-", session_key="-", session_max_age_s=1,
        login_max_age_s=1, base_url="-", request_timeout_s=60, call_timeout_s=15, models=dict(DEFAULT_MODELS),
    )  # fmt: skip
    ai = AI(lambda: genai.Client(vertexai=True, project=config.gcp_project, location="eu"), config)
    rows, right = [], 0
    for kind, text, check in CASES:
        for _ in range(3):
            got = _call(ai, kind, text)
            ok = bool(check(got))
            right += ok
            rows.append({"kind": kind, "phrase": text, "ok": ok, "got": got})
            print("OK " if ok else "BAD", kind, text, json.dumps(got, ensure_ascii=False)[:220])
    total = {
        "models": {k: config.models[k].model for k in ("parse_task", "parse_when", "parse_edit")},
        "right": right,
        "of": len(rows),
    }
    OUT.write_text(json.dumps({"total": total, "rows": rows}, ensure_ascii=False, indent=1) + "\n")
    print(total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
