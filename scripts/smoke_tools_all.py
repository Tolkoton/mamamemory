"""Smoke of slice tools-all (F6 S7), real Flash: does the loop pick the right tool among all of `tools.TOOLS`.

Thirteen phrases: one per new tool, three earlier tools, and two that must get no tool: «ну не знаю», and
«пані Шмідт просила передзвонити» (ambiguous between a note and a task, so routing asks).
PASS on 13 of 13, no call raised.
Every tool's `run` records the call instead of reading Google or Firestore.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python scripts/smoke_tools_all.py
"""

import dataclasses
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from google import genai
from google.oauth2.credentials import Credentials

from mamamemory import assistant, tools
from mamamemory.access import Session
from mamamemory.config import DEFAULT_MODELS, Config, ModelChoice
from mamamemory.integrations.ai import AI
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Reply
from mamamemory.tools import Tool, ToolContext, ToolResult

MODEL = "gemini-4-hydrogen"  # as `load_config` runs the loop (model-hydrogen)
TOOLS_CHOICE = ModelChoice(MODEL, "low")  # as `load_config` runs the loop (tools-speed)
CASES: list[tuple[str, str | None]] = [
    ("додай задачу купити хліб", "tasks_add"),
    ("сплануй мені тиждень", "plan_week"),
    ("запиши до пані Шмідт, що в неї алергія на пеніцилін", "case_note"),
    ("нотатку про Шмідт перенеси в Мюллер", "case_move"),
    ("що ми знаємо про пані Шмідт?", "case_recall"),
    ("зараз працюю над звітом для каси", "journal_working_on"),
    ("що я робила вчора?", "journal_ask"),
    ("що ти вмієш?", "help"),
    ("що в мене завтра?", "calendar_list"),
    ("покажи мені сам документ", "case_show_material"),
    ("видали задачу купити ліки", "tasks_delete"),
    ("ну не знаю", None),
    ("пані Шмідт просила передзвонити", None),
]


SWAP = os.environ.get("SWAP_FLASH", "")
"""Модель замість кожного `gemini-3.8-flash` (порівняння, 2026-11-18); порожньо — як на сервері."""


def _swapped(models: dict[str, ModelChoice]) -> dict[str, ModelChoice]:
    return {
        task: ModelChoice(SWAP, choice.thinking_level or "low")
        if SWAP and choice.model == "gemini-3.8-flash"
        else choice
        for task, choice in models.items()
    }


class Calendar:
    def timezone(self) -> str:
        return "Europe/Berlin"


def _no_google() -> Credentials:
    raise RuntimeError("the smoke signs in to no Google account")


def _recording(tool: Tool) -> Tool:
    """The same declaration; `run` answers with the tool's name."""

    def run(context: ToolContext, args: dict[str, Any]) -> ToolResult:
        return ToolResult(Reply(tool.name), tool.name)

    return dataclasses.replace(tool, run=run)


def main() -> int:
    client = genai.Client(
        vertexai=True, project=os.environ["GCP_PROJECT"], location=os.environ.get("VERTEX_LOCATION", "eu")
    )
    now = datetime.now(UTC)
    session = Session(account_id="smoke", google_credentials=_no_google)
    calendar: Any = Calendar()
    config = Config(
        gcp_project=os.environ["GCP_PROJECT"], firestore_database="mamamemory", vertex_location="eu",
        tts_endpoint="eu-texttospeech.googleapis.com", region="europe-west3", oauth_client_id="-",
        oauth_client_secret="-", session_key="-", session_max_age_s=1, login_max_age_s=1, base_url="-",
        request_timeout_s=60, call_timeout_s=15, models=_swapped({**DEFAULT_MODELS, "tools": TOOLS_CHOICE}),
    )  # fmt: skip
    ai = AI(lambda: client, config)
    declared = [_recording(tool) for tool in tools.TOOLS]
    right = 0
    for text, expected in CASES:
        deadline = datetime.now(UTC) + timedelta(seconds=30)
        context = ToolContext(session, text, now, deadline, InMemoryStore(), calendar, ai, config)
        started = time.monotonic()
        found = ai.run_tools("tools", assistant._tools_system(calendar, now), text, declared, context)
        got = found.text if found is not None else None
        ok = got == expected
        right += ok
        took = time.monotonic() - started
        print(f"{'PASS' if ok else 'FAIL'}  {took:5.1f}s  «{text}» -> {got} (expected {expected})")
    print("SMOKE PASSED" if right == len(CASES) else f"SMOKE FAILED: {right} of {len(CASES)}")
    return 0 if right == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
