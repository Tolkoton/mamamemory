"""Smoke of slice show-document (F6 S6), real Flash: does the loop call `case_show_material` for J-3 phrases.

«покажи мені сам документ» → case_show_material without case_name; «покажи аналізи пані Шмідт» and
«відкрий документ пані Шмідт» → case_show_material with a case_name holding «Шмідт»; «що в мене завтра?» →
calendar_list(tomorrow); «що ми знаємо про пані Шмідт?» → case_recall. PASS on 5 of 5, no call raised.
All tools (`tools.TOOLS`) are
declared; their `run` records the call instead of reading Google or Firestore.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python scripts/smoke_show_document.py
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


def _nameless(got: str | None) -> bool:
    return got == "case_show_material:"


def _schmidt(got: str | None) -> bool:
    return got is not None and got.startswith("case_show_material:") and "шмідт" in got.casefold()


CASES = [
    ("покажи мені сам документ", _nameless, "case_show_material without case_name"),
    ("покажи аналізи пані Шмідт", _schmidt, "case_show_material(case_name ~ Шмідт)"),
    ("відкрий документ пані Шмідт", _schmidt, "case_show_material(case_name ~ Шмідт)"),
    ("що в мене завтра?", lambda got: got == "calendar_list:tomorrow", "calendar_list(tomorrow)"),
    ("що ми знаємо про пані Шмідт?", lambda got: got == "case_recall:", "case_recall (tools-all)"),
]


class Calendar:
    def timezone(self) -> str:
        return "Europe/Berlin"


def _no_google() -> Credentials:
    raise RuntimeError("the smoke signs in to no Google account")


def _recording(tool: Tool) -> Tool:
    """The same declaration; `run` answers with the call it got."""

    def run(context: ToolContext, args: dict[str, Any]) -> ToolResult:
        detail = args.get("period") or args.get("case_name") or args.get("title") or ""
        said = f"{tool.name}:{detail}"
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
        request_timeout_s=60, call_timeout_s=15, models={**DEFAULT_MODELS, "tools": TOOLS_CHOICE},
    )  # fmt: skip
    ai = AI(lambda: client, config)
    declared = [_recording(tool) for tool in tools.TOOLS]
    right = 0
    for text, check, expected in CASES:
        deadline = datetime.now(UTC) + timedelta(seconds=30)
        context = ToolContext(session, text, now, deadline, InMemoryStore(), calendar, ai, config)
        started = time.monotonic()
        found = ai.run_tools("tools", assistant._tools_system(calendar, now), text, declared, context)
        got = found.text if found is not None else None
        ok = check(got)
        right += ok
        took = time.monotonic() - started
        print(f"{'PASS' if ok else 'FAIL'}  {took:5.1f}s  «{text}» -> {got} (expected {expected})")
    print("SMOKE PASSED" if right == len(CASES) else f"SMOKE FAILED: {right} of {len(CASES)}")
    return 0 if right == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
