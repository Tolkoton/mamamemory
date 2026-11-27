"""Feedback 006 (class «стан», J-5 S3): one meeting must not become two events at the same time.

Trace 2026-11-27 15:37 UTC: «в неділю цю в 11-й годині Шарлотта. Ми з нею їдемо в Donaueschingen» →
«неділя 11:00–12:00 — Зустріч з Шарлоттою; неділя 11:00–12:00 — Поїздка в Donaueschingen». J-5 1c / AC-1:
one meeting with a person and a place is one event; J-5 3e: two that became one carry both names.
The only state of the inventory answered «так» is J-5 S3 (the proposal shows what `parse_task` gave).
"""

from datetime import UTC, datetime
from typing import Any, cast
from zoneinfo import ZoneInfo

import pytest

from mamamemory import planning
from mamamemory.integrations.ai import AI

BERLIN = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 11, 27, 15, 37, tzinfo=UTC)


class _AI:
    def __init__(self, answer: dict[str, Any]) -> None:
        self.answer = answer
        self.prompts: list[str] = []

    def generate_json(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        self.prompts.append(prompt)
        return self.answer


def _item(
    title: str, start: str | None, needs_time: bool = True, day: str | None = None, minutes: int | None = None
) -> dict[str, Any]:
    return {
        "title": title,
        "needs_time": needs_time,
        "start_local": start,
        "day": day,
        "duration_min": minutes,
    }


def _parsed(*items: dict[str, Any]) -> list[dict[str, Any]]:
    return planning._parse_tasks(cast(AI, _AI({"tasks": list(items)})), "фраза", NOW, BERLIN)


@pytest.mark.parametrize(
    "state, items",
    [
        (
            "J-5 S3 trace",
            [
                _item("Зустріч з Шарлоттою", "2026-11-29T11:00:00"),
                _item("Поїздка в Donaueschingen", "2026-11-29T11:00:00"),
            ],
        ),
        (
            "J-5 S3 AC-1",
            [_item("Зустріч з Ганною", "2026-11-29T11:00:00"), _item("Фрайбург", "2026-11-29T11:00:00")],
        ),
    ],
)
def test_same_start_is_one_event_with_both_names(state: str, items: list[dict[str, Any]]) -> None:
    drafts = _parsed(*items)
    assert len(drafts) == 1, state
    assert drafts[0]["start_local"] == items[0]["start_local"]
    assert drafts[0]["title"] == f"{items[0]['title']}, {items[1]['title']}"


def test_different_starts_stay_two_events() -> None:
    drafts = _parsed(_item("Ганна", "2026-11-29T11:00:00"), _item("Фрайбург", "2026-11-29T15:00:00"))
    assert [d["title"] for d in drafts] == ["Ганна", "Фрайбург"]


def test_untimed_tasks_are_not_merged() -> None:
    drafts = _parsed(
        _item("Купити ліки", None, needs_time=False), _item("Купити хліб", None, needs_time=False)
    )
    assert [d["title"] for d in drafts] == ["Купити ліки", "Купити хліб"]


def test_prompt_says_a_meeting_with_its_place_is_one_task() -> None:
    ai = _AI({"tasks": []})
    planning._parse_tasks(cast(AI, ai), "в неділю об 11-й Ганна, ми їдемо у Фрайбург", NOW, BERLIN)
    assert "одна зустріч" in ai.prompts[0].lower()


def test_merged_event_runs_to_the_end_of_the_longer() -> None:
    """J-5 3e: «від початку ранішої до кінця пізнішої»."""
    drafts = _parsed(
        _item("Ганна", "2026-11-29T11:00:00", minutes=60),
        _item("Фрайбург", "2026-11-29T11:00:00", minutes=180),
    )
    assert [(d["title"], d["duration_min"]) for d in drafts] == [("Ганна, Фрайбург", 180)]


def test_same_time_written_two_ways_is_one_event() -> None:
    drafts = _parsed(_item("Ганна", "2026-11-29T11:00:00"), _item("Фрайбург", "2026-11-29T11:00"))
    assert [d["title"] for d in drafts] == ["Ганна, Фрайбург"]
