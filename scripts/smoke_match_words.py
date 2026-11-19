"""Smoke of slices match-words / match-endings, real Flash: do the delete and done tools get names that
find the owner's tasks in any ending, and several names in one phrase.

Titles are the owner's real list of 2026-11-16. A case passes when the names the model passes (`title` and
`other_titles`) find exactly the expected titles through `matching.matches`. PASS on 4 of 4, no call raised.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python scripts/smoke_match_words.py
"""

import dataclasses
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from google import genai
from google.oauth2.credentials import Credentials

from mamamemory import assistant, matching, tools
from mamamemory.access import Session
from mamamemory.config import DEFAULT_MODELS, Config, ModelChoice
from mamamemory.integrations.ai import AI
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Reply
from mamamemory.tools import Tool, ToolContext, ToolResult

MODEL = "gemini-4-hydrogen"  # as `load_config` runs the loop (model-hydrogen)
TOOLS_CHOICE = ModelChoice(MODEL, "low")  # as `load_config` runs the loop (tools-speed)
NOTARY = "Написати нотаріусу, що ми готові зустрітися"
TESTS = {"Тестовий таск", "Тестова таска"}
TITLES = [NOTARY, "Купити бульбу", "Сходити в магазин", "Тестовий таск", "Тестова таска", "aSXSA", "Лікар"]
CASES: list[tuple[str, str, set[str]]] = [
    ("витри тестові таски", "tasks_delete", TESTS),
    ("видали задачі написати нотаріусу і тестові таски", "tasks_delete", {NOTARY} | TESTS),
    ("я зробила купити бульбу", "tasks_complete", {"Купити бульбу"}),
    ("видали задачу про лікаря", "tasks_delete", {"Лікар"}),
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
    """The same declaration; `run` answers with the tool's name and the titles its names find."""

    def run(context: ToolContext, args: dict[str, Any]) -> ToolResult:
        more = args.get("other_titles")
        names = [str(args.get("title", ""))] + ([more] if isinstance(more, str) else list(more or []))
        found = sorted({t for t in TITLES for name in names if matching.matches(str(name), t)})
        said = f"{tool.name}|{'|'.join(found)}|names={names}"
        return ToolResult(Reply(said), said)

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
    for text, name, expected in CASES:
        deadline = datetime.now(UTC) + timedelta(seconds=30)
        context = ToolContext(session, text, now, deadline, InMemoryStore(), calendar, ai, config)
        started = time.monotonic()
        found = ai.run_tools("tools", assistant._tools_system(calendar, now), text, declared, context)
        got = found.text if found is not None else ""
        parts = got.split("|")
        ok = parts[0] == name and set(p for p in parts[1:] if not p.startswith("names=")) == expected
        right += ok
        took = time.monotonic() - started
        mark = "PASS" if ok else "FAIL"
        print(f"{mark}  {took:5.1f}s  «{text}» -> {got or None} (expected {name} {sorted(expected)})")
    print("SMOKE PASSED" if right == len(CASES) else f"SMOKE FAILED: {right} of {len(CASES)}")
    return 0 if right == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
