"""Builds `evals/plan-answer.jsonl` (plan-edit-exits, Exit criterion «Eval»): phrases under a shown proposal
from the owner's trace 2026-11-27 (feedback 005) and the spike `poc/spike_answer_plan.py`, read by
`parse_edit` as `planning.answer_plan` reads them.


    uv run python scripts/build_plan_answer_seed.py
"""

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "evals" / "plan-answer.jsonl"
NOW = "2026-11-27T15:40:00+00:00"
ZONE = "Europe/Berlin"


def _task(task_id: str, title: str, start: str, order: int) -> dict[str, Any]:
    return {
        "task_id": task_id, "title": title, "needs_time": True, "duration_min": 60, "start_local": start,
        "constraints": {"day": start[:10]}, "order": order, "source": "speech",
        "written": {"event_id": None, "tasks_id": None, "closed": False},
    }  # fmt: skip


def _draft(plan_id: str, *tasks: dict[str, Any]) -> dict[str, Any]:
    return {"plan_id": plan_id, "tasks": list(tasks), "mode": "add", "state": "shown"}


TRACE = _draft(
    "seed-trace-005",
    _task("t1", "Зустріч з Шарлоттою", "2026-11-29T11:00:00", 0),
    _task("t2", "Поїздка в Donaueschingen", "2026-11-29T11:00:00", 1),
)
ONE = _draft("seed-one-meeting", _task("t1", "Зустріч з Ганною, Фрайбург", "2026-11-29T11:00:00", 0))
TWO = _draft(
    "seed-two-rows",
    _task("t1", "Зустріч з Шарлоттою", "2026-11-29T11:00:00", 0),
    _task("t2", "Поїздка в Donaueschingen", "2026-11-29T12:00:00", 1),
)
END_14 = {"kind": "edit", "op": "end", "fields": {"end_local": "14:00"}}
SUNDAY_11_14 = {"kind": "edit", "applied": {"t1": {"start": "2026-11-29T11:00", "minutes": 180}}}
"""Траса 005: мама бачить подію 11:00–14:00 неділі, хоч як модель назве правку (end чи move з кінцем)."""
CASES: list[tuple[str, str, dict[str, Any], dict[str, Any] | None, str]] = [
    ("trace-005-from-11-to-2", "з 11:00 до 2:00 Шарлотта", TRACE, SUNDAY_11_14, "trace"),
    (
        "trace-005-write-sunday",
        "З 11:00 до 14:00 години запиши в неділю. Шарлотта.",
        TRACE,
        SUNDAY_11_14,
        "trace",
    ),
    (
        "trace-005-yes-sunday",
        "Так, неділя з 11-ї до 14-ї години. Подія — зустріч з Шарлоттою.",
        TRACE,
        SUNDAY_11_14,
        "trace",
    ),
    (
        "trace-005-garbled",
        "відійдіть в 12-у годину, я не знаю, чи ми будемо годину, ми будемо більше, напевно, разом.",
        TRACE,
        {"kind_in": ["edit", "unclear"], "keep": ["t1", "t2"]},
        "trace",
    ),
    (
        "trace-005-drop-12",
        "викинь 12-ту годину",
        TWO,
        {"kind": "edit", "applied": {"t2": "removed"}},
        "trace",
    ),
    ("spike-no-11-14", "Ні, з 11-ї до 14-ї", ONE, END_14, "spike"),
    ("spike-till-14", "до 14-ї", ONE, END_14, "spike"),
    ("spike-yes-only-till-14", "так, тільки до 14-ї", ONE, END_14, "spike"),
    (
        "spike-three-hours",
        "на три години",
        ONE,
        {"kind": "edit", "op": "duration", "fields": {"duration_min": 180}},
        "spike",
    ),
    (
        "spike-two-and-half",
        "нехай буде дві з половиною години",
        ONE,
        {"kind": "edit", "op": "duration", "fields": {"duration_min": 150}},
        "spike",
    ),
    (
        "spike-move-saturday",
        "перенеси на суботу о десятій",
        ONE,
        {"kind": "edit", "op": "move", "fields": {"start_local": "2026-11-28T10:00"}},
        "spike",
    ),
    (
        "spike-drop-trip",
        "прибери поїздку",
        TWO,
        {"kind": "edit", "op": "remove", "fields": {"number": 2}},
        "spike",
    ),
    ("spike-add-task", "додай задачу купити хліб", ONE, {"kind": "add"}, "spike"),
    ("spike-and-also", "і ще купити хліб", ONE, {"kind": "add"}, "spike"),
    ("spike-dentist-monday", "а ще в понеділок о 9-й стоматолог", ONE, {"kind": "add"}, "spike"),
    ("spike-bread", "купити хліб", ONE, {"kind": "add"}, "spike"),
    ("spike-tomorrow", "що в мене завтра?", ONE, {"kind": "new_command"}, "spike"),
    ("spike-tasks", "які в мене задачі?", ONE, {"kind": "new_command"}, "spike"),
    ("spike-sunday", "а що в мене в неділю?", ONE, {"kind": "new_command"}, "spike"),
    ("unclear-mmm", "ммм ну то таке", ONE, {"kind": "unclear"}, "seed"),
    ("unclear-whatever", "ну воно якось так", ONE, {"kind": "unclear"}, "seed"),
    ("unclear-sounds-like-task", "оте саме з тим", ONE, {"kind": "unclear"}, "seed"),
]


def main() -> None:
    rows = [
        {"id": case_id, "kind": "plan_answer", "phrase": phrase,
         "input": {"draft": draft, "zone": ZONE, "now": NOW}, "expect": expect, "source": source}
        for case_id, phrase, draft, expect, source in CASES
    ]  # fmt: skip
    OUT.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(f"{len(rows)} cases -> {OUT}")


if __name__ == "__main__":
    main()
