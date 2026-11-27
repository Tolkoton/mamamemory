# ruff: noqa: E501 — a one-off spike: the prompt text is kept as it was run (results in .engine/artifacts/spikes/)
"""Spike (f10-add-proposal S1, P-EDIT-LITE): can `parse_edit` (flash-lite, as deployed) with a fuller schema tell a
correction of end / duration from a new command under «Пропоную … Записати?»? Phrases from the trace 2026-11-27
(feedback 005) and J-5. Writes .engine/artifacts/spikes/plan-edit-exits-answer-plan-2026-11-27.json.

    GCP_PROJECT=pocket-lawyer-431614 uv run python poc/spike_answer_plan.py
"""

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from google import genai

from mamamemory.config import DEFAULT_MODELS, Config
from mamamemory.integrations.ai import AI
from mamamemory.planning import WEEKDAYS

OUT = (
    Path(__file__).resolve().parents[1]
    / ".engine/artifacts/spikes/plan-edit-exits-answer-plan-2026-11-27.json"
)
NOW = datetime(2026, 11, 27, 15, 40, tzinfo=UTC)
TZ = ZoneInfo("Europe/Berlin")
PLAN = ["неділя, 29 листопада, 11:00–12:00 — Зустріч з Ганною, Фрайбург"]
TWO = [
    "неділя, 29 листопада, 11:00–12:00 — Зустріч з Шарлоттою",
    "неділя, 29 листопада, 12:00–13:00 — Поїздка в Donaueschingen",
]
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": ["edit", "add", "new_command", "unclear"]},
        "number": {"type": ["integer", "null"]},
        "op": {
            "type": ["string", "null"],
            "enum": ["move", "end", "duration", "not_before", "remove", "untimed", None],
        },
        "day": {"type": ["string", "null"]},
        "start_local": {"type": ["string", "null"]},
        "end_local": {"type": ["string", "null"], "description": "HH:MM — кінець, якщо названо"},
        "duration_min": {"type": ["integer", "null"]},
        "not_before_local": {"type": ["string", "null"]},
    },
    "required": [
        "kind",
        "number",
        "op",
        "day",
        "start_local",
        "end_local",
        "duration_min",
        "not_before_local",
    ],
}
CASES = [  # phrase, plan, expected kind, expected op, expected value check
    ("Ні, з 11-ї до 14-ї", PLAN, "edit", "end", ("end_local", "14:00")),
    ("з 11:00 до 14:00", PLAN, "edit", "end", ("end_local", "14:00")),
    ("до 14-ї", PLAN, "edit", "end", ("end_local", "14:00")),
    ("так, тільки до 14-ї", PLAN, "edit", "end", ("end_local", "14:00")),
    ("на три години", PLAN, "edit", "duration", ("duration_min", 180)),
    ("нехай буде дві з половиною години", PLAN, "edit", "duration", ("duration_min", 150)),
    ("перенеси на суботу о десятій", PLAN, "edit", "move", ("start_local", "2026-11-28T10:00")),
    ("викинь 12-ту годину", TWO, "edit", "remove", ("number", 2)),
    ("прибери поїздку", TWO, "edit", "remove", ("number", 2)),
    ("що в мене завтра?", PLAN, "new_command", None, None),
    ("які в мене задачі?", PLAN, "new_command", None, None),
    ("додай задачу купити хліб", PLAN, "add", None, None),
    ("і ще купити хліб", PLAN, "add", None, None),
    ("а ще в понеділок о 9-й стоматолог", PLAN, "add", None, None),
    ("купити хліб", PLAN, "add", None, None),
    ("а що в мене в неділю?", PLAN, "new_command", None, None),
    ("ммм ну то таке", PLAN, "unclear", None, None),
]


def _prompt(plan: list[str], text: str) -> str:
    listed = "\n".join(f"{n}. {t}" for n, t in enumerate(plan, start=1))
    now = NOW.astimezone(TZ)
    days = "; ".join(
        f"{WEEKDAYS[(now + timedelta(days=n)).weekday()]} — {(now + timedelta(days=n)).date()}"
        for n in range(8)
    )
    return (
        "Асистент показав мамі пропозицію записати в календар і спитав «Записати?». Мама відповіла фразою нижче.\n"
        f"Пропозиція:\n{listed}\n"
        "kind — edit, якщо фраза міняє пропозицію (навіть коли починається з «ні» чи «так»); "
        "add — якщо фраза називає ще одну справу, яку записати (наприклад «додай задачу …», «і ще …», «купити хліб»); "
        "new_command — якщо це питання чи інше прохання, не про пропозицію і не нова справа (наприклад «що в мене "
        "завтра?», «які в мене задачі?»); unclear — інакше. "
        "Для edit: number — номер рядка (один рядок — 1); op — move (інший день чи початок), end (новий кінець, "
        "«до 14-ї», «з 11-ї до 14-ї»), duration (тривалість, «на три години»), not_before, remove (прибрати рядок, "
        "зокрема за його годиною), untimed; day — YYYY-MM-DD; start_local — YYYY-MM-DDTHH:MM:SS, лише якщо названо "
        "нову годину початку; end_local — HH:MM; duration_min — хвилини. Неназване — null.\n"
        f"Зараз {now.isoformat()}. Дні: {days}.\n"
        f"Мама: {text}"
    )


def _ok(got: dict[str, Any], kind: str, op: str | None, check: tuple[str, Any] | None) -> bool:
    if got.get("kind") != kind or (op and got.get("op") != op):
        return False
    if check is None:
        return True
    key, want = check
    value = got.get(key)
    return isinstance(value, str) and value.startswith(str(want)) if isinstance(want, str) else value == want


def main() -> int:
    config = Config(
        gcp_project=os.environ["GCP_PROJECT"], firestore_database="mamamemory", vertex_location="eu", tts_endpoint="-",
        region="europe-west3", oauth_client_id="-", oauth_client_secret="-", session_key="-", session_max_age_s=1,
        login_max_age_s=1, base_url="-", request_timeout_s=60, call_timeout_s=15, models=dict(DEFAULT_MODELS),
    )  # fmt: skip
    ai = AI(lambda: genai.Client(vertexai=True, project=config.gcp_project, location="eu"), config)
    rows, right = [], 0
    for text, plan, kind, op, check in CASES:
        for _ in range(3):
            got = ai.generate_json("parse_edit", _prompt(plan, text), SCHEMA)
            ok = _ok(got, kind, op, check)
            right += ok
            rows.append({"phrase": text, "ok": ok, "got": got})
            print("OK " if ok else "BAD", text, json.dumps(got, ensure_ascii=False))
    total = {"model": config.models["parse_edit"].model, "right": right, "of": len(rows)}
    OUT.write_text(json.dumps({"total": total, "rows": rows}, ensure_ascii=False, indent=1) + "\n")
    print(total)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
