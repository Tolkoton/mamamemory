# ruff: noqa: E501 — a one-off spike: the prompt text is kept as it was run (results in .engine/artifacts/spikes/)
"""Spike (f10-add-proposal S2, P-EDIT-MORE): can `parse_edit` (flash-lite, as deployed) with the S1 prompt plus
three more ops (rename, merge, split) and the «same matter again» rule read J-5 AC-5, AC-18, AC-19, AC-20 phrases?
The prompt is S1's `_answer_prompt` with the op sentence widened as S2 would ship it. Writes
.engine/artifacts/spikes/plan-edit-more-parse-edit-2026-11-29.json.

    GCP_PROJECT=pocket-lawyer-431614 uv run python poc/spike_plan_edit_more.py
"""

import copy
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

OUT = (
    Path(__file__).resolve().parents[1] / ".engine/artifacts/spikes/plan-edit-more-parse-edit-2026-11-29.json"  # run 4: «з 11-ї до 14-ї» as move, end-only move = resize
)
NOW = datetime(2026, 11, 27, 15, 40, tzinfo=UTC)
TZ = ZoneInfo("Europe/Berlin")


def _task(task_id: str, title: str, start: str, minutes: int = 60) -> dict[str, Any]:
    return {
        "task_id": task_id, "title": title, "needs_time": True, "duration_min": minutes, "start_local": start,
        "constraints": {"day": start[:10]}, "order": 0, "source": "speech",
        "written": {"event_id": None, "tasks_id": None, "closed": False},
    }  # fmt: skip


ONE = {"plan_id": "p", "mode": "add", "state": "shown",
       "tasks": [_task("t1", "Зустріч з Ганною, Фрайбург", "2026-11-29T11:00:00")]}  # fmt: skip
TWO = {"plan_id": "p", "mode": "add", "state": "shown", "tasks": [
    _task("t1", "Зустріч з Шарлоттою", "2026-11-29T11:00:00"),
    _task("t2", "Поїздка в Donaueschingen", "2026-11-29T12:00:00")]}  # fmt: skip

OPS_S1 = (
    "Для edit: number — номер рядка (один рядок — 1); op — move (інший день чи початок), "
    "end (новий кінець, «до 14-ї», «з 11-ї до 14-ї»), duration (тривалість, «на три години»), "
    "not_before, remove (прибрати "
    "рядок, зокрема за його годиною), untimed; "
)
OPS_S2 = (
    "Для edit: number — номер рядка (один рядок — 1); op — move (інший день чи початок; з названим кінцем — і "
    "end_local: «з 11-ї до 14-ї»), "
    "end (новий кінець без нового початку: «до 14-ї»), duration (тривалість, «на три години»), "
    "not_before, remove (прибрати рядок, зокрема за його годиною: «прибери ту, що о 12-й»), untimed, "
    "rename (нова назва рядка: «назви …», «перейменуй на …»; title — нова назва без лапок), "
    "merge («це одна зустріч», «це одне»: кілька рядків — одна подія; numbers — номери цих рядків, null — усі), "
    "split («це дві окремі», «це різні»: один рядок — кілька подій; titles — назва кожної). "
    "Та сама справа, сказана знову (та сама людина, місце чи назва, той самий день, наприклад «В неділю з 11-ї "
    "до 14-ї зустріч з Ганною» при рядку «Зустріч з Ганною …»), — edit move цього рядка з новими start_local і "
    "end_local, не add; "
)
SAME_AGAIN = (
    "Та сама справа, сказана знову (та сама людина, місце чи назва, той самий день, наприклад «В неділю з 11-ї "
    "до 14-ї зустріч з Ганною» при рядку «Зустріч з Ганною …»), — edit move цього рядка з новими start_local і "
    "end_local, не add; "
)
DECLINED = (
    "Мама вже відповіла «ні» на цю пропозицію. Фраза, що називає справу (людину, місце, подію чи задачу, навіть ту "
    "саму, що в пропозиції), — add; edit — лише правка без справи («з 11-ї до 14-ї», «перенеси на суботу», "
    "«назви …»); "
)
SCHEMA = copy.deepcopy(planning.ANSWER_SCHEMA)
SCHEMA["properties"]["op"]["enum"] = [*planning.EDIT_KINDS, "rename", "merge", "split", None]
SCHEMA["properties"]["title"] = {"type": ["string", "null"], "description": "нова назва для rename"}
SCHEMA["properties"]["numbers"] = {"type": ["array", "null"], "items": {"type": "integer"},
                                   "description": "номери рядків для merge"}  # fmt: skip
SCHEMA["properties"]["titles"] = {"type": ["array", "null"], "items": {"type": "string"},
                                  "description": "назви частин для split"}  # fmt: skip
SCHEMA["required"] = [*SCHEMA["required"], "title", "numbers", "titles"]


def _prompt(draft: dict[str, Any], text: str) -> str:
    base = planning._answer_prompt(draft, text, NOW, TZ)
    assert OPS_S1 in base, "S1 op sentence changed — rebuild the spike"
    ops = OPS_S2.replace(SAME_AGAIN, DECLINED) if draft.get("declined_at") else OPS_S2
    assert ops != OPS_S2 or not draft.get("declined_at")
    return base.replace(OPS_S1, ops)


def _end_only(g: dict[str, Any]) -> bool:
    """«з 11-ї до 14-ї» as the code applies it: move with start 11:00, or move / end with only the end (a resize)."""
    if g.get("end_local") != "14:00":
        return False
    return g.get("start_local") is None or _has(g.get("start_local"), "2026-11-29T11:00")


def _has(value: Any, want: str) -> bool:
    return isinstance(value, str) and value.startswith(want)


GONE = ONE | {"declined_at": "2026-11-27T15:39:00+00:00"}
GONE_TWO = TWO | {"declined_at": "2026-11-27T15:39:00+00:00"}
CASES: list[tuple[str, dict[str, Any], str, str | None, Any]] = [
    (
        "перенеси на суботу о десятій",
        ONE,
        "edit",
        "move",
        lambda g: _has(g.get("start_local"), "2026-11-28T10:00"),
    ),
    ("назви «Обід з Ганною»", ONE, "edit", "rename", lambda g: g.get("title") == "Обід з Ганною"),
    (
        "перейменуй на зустріч з Ганною і Петром",
        ONE,
        "edit",
        "rename",
        lambda g: "Петр" in str(g.get("title")),
    ),
    ("прибери поїздку", TWO, "edit", "remove", lambda g: g.get("number") == 2),
    ("прибери ту, що о 12-й", TWO, "edit", "remove", lambda g: g.get("number") == 2),
    ("це одна зустріч", TWO, "edit", "merge", lambda g: g.get("numbers") in (None, [1, 2])),
    (
        "це дві окремі",
        ONE,
        "edit",
        "split",
        lambda g: isinstance(g.get("titles"), list) and len(g["titles"]) == 2,
    ),
    (
        "В неділю з 11-ї до 14-ї зустріч з Ганною",
        ONE,
        "edit",
        "move",
        lambda g: _has(g.get("start_local"), "2026-11-29T11:00") and g.get("end_local") == "14:00",
    ),
    (
        "зустріч з Ганною в неділю о 15-й",
        ONE,
        "edit",
        "move",
        lambda g: _has(g.get("start_local"), "2026-11-29T15:00"),
    ),
    ("з 11-ї до 14-ї", ONE, "edit", None, lambda g: g.get("op") in ("move", "end") and _end_only(g)),
    ("Ні, з 11-ї до 14-ї", ONE, "edit", None, lambda g: g.get("op") in ("move", "end") and _end_only(g)),
    ("до 14-ї", ONE, "edit", "end", lambda g: g.get("end_local") == "14:00"),
    (
        "друга о 14-й",
        TWO,
        "edit",
        "move",
        lambda g: g.get("number") == 2 and _has(g.get("start_local"), "2026-11-29T14:00"),
    ),
    ("додай задачу купити хліб", ONE, "add", None, None),
    ("і ще в понеділок о 9-й лікар", ONE, "add", None, None),
    ("що в мене завтра?", ONE, "new_command", None, None),
    # Declined proposal (J-5 S6): an edit without a matter edits it, a matter (even the same) is add.
    ("з 11-ї до 14-ї", GONE, "edit", None, lambda g: g.get("op") in ("move", "end") and _end_only(g)),
    ("перенеси на суботу о десятій", GONE, "edit", "move", lambda g: _has(g.get("start_local"), "2026-11-28T10:00")),
    ("назви «Обід з Ганною»", GONE, "edit", "rename", lambda g: g.get("title") == "Обід з Ганною"),
    ("В неділю з 11-ї до 14-ї зустріч з Ганною", GONE_TWO, "add", None, None),
    # One row: «move» is accepted — the same single matter at the new hour (Q7 of the contract).
    ("зустріч з Ганною в неділю о 15-й", GONE, "edit", "move", lambda g: _has(g.get("start_local"), "2026-11-29T15:00")),
    ("додай задачу купити хліб", GONE, "add", None, None),
]


def main() -> int:
    config = Config(
        gcp_project=os.environ["GCP_PROJECT"], firestore_database="mamamemory", vertex_location="eu", tts_endpoint="-",
        region="europe-west3", oauth_client_id="-", oauth_client_secret="-", session_key="-", session_max_age_s=1,
        login_max_age_s=1, base_url="-", request_timeout_s=60, call_timeout_s=15, models=dict(DEFAULT_MODELS),
    )  # fmt: skip
    ai = AI(lambda: genai.Client(vertexai=True, project=config.gcp_project, location="eu"), config)
    rows, right = [], 0
    for text, draft, kind, op, check in CASES:
        for _ in range(3):
            got = ai.generate_json("parse_edit", _prompt(draft, text), SCHEMA)
            ok = (
                got.get("kind") == kind
                and (op is None or got.get("op") == op)
                and (check is None or check(got))
            )
            right += ok
            rows.append({"phrase": text, "ok": ok, "got": got})
            print("OK " if ok else "BAD", text, json.dumps(got, ensure_ascii=False))
    total = {"model": config.models["parse_edit"].model, "right": right, "of": len(rows)}
    OUT.write_text(json.dumps({"total": total, "rows": rows}, ensure_ascii=False, indent=1) + "\n")
    print(total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
