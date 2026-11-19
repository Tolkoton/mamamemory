"""Smoke of slice tools-loop (F6 S1), real models: does the model call the right read tool for J-1 phrases.

For Flash-Lite and Flash: «що в мене на цей тиждень?» → calendar_list(week), «що в мене завтра?» →
calendar_list(tomorrow), «які плани?» → calendar_list(today), «які в мене задачі?» and «що в списку справ?» →
tasks_list, «додай задачу купити хліб» and «що ми знаємо про пані Шмідт?» → no tool. Prints the count of 7 for
each model. PASS when one of them has 7 of 7 and no call raised. Tools are recording stand-ins: no Google, no
Firestore.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python scripts/smoke_tools_loop.py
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

CASES = [
    ("що в мене на цей тиждень?", "calendar_list:week"),
    ("що в мене завтра?", "calendar_list:tomorrow"),
    ("які плани?", "calendar_list:today"),
    ("які в мене задачі?", "tasks_list:"),
    ("що в списку справ?", "tasks_list:"),
    ("додай задачу купити хліб", None),
    ("що ми знаємо про пані Шмідт?", None),
]
MODELS = {"Flash-Lite": "gemini-3.5-flash-lite", "Flash": "gemini-3.8-flash"}
LEVELS = {"Flash-Lite": None, "Flash": "low"}  # Flash as `load_config` runs the loop (tools-speed)


class Calendar:
    def timezone(self) -> str:
        return "Europe/Berlin"


def _no_google() -> Credentials:
    raise RuntimeError("the smoke signs in to no Google account")


def _recording(tool: Tool) -> Tool:
    """The same declaration; `run` answers with the call it got instead of reading Google."""

    def run(context: ToolContext, args: dict[str, Any]) -> ToolResult:
        said = f"{tool.name}:{args.get('period', '')}"
        return ToolResult(Reply(said), said)

    return dataclasses.replace(tool, run=run)


def main() -> int:
    client = genai.Client(
        vertexai=True, project=os.environ["GCP_PROJECT"], location=os.environ.get("VERTEX_LOCATION", "eu")
    )
    now = datetime.now(UTC)
    session = Session(account_id="smoke", google_credentials=_no_google)
    calendar: Any = Calendar()
    read_tools = [_recording(tool) for tool in tools.READ_TOOLS]
    best = 0
    for label, model in MODELS.items():
        choice = ModelChoice(model, LEVELS[label])
        config = Config(
            gcp_project=os.environ["GCP_PROJECT"], firestore_database="mamamemory", vertex_location="eu",
            tts_endpoint="eu-texttospeech.googleapis.com", region="europe-west3", oauth_client_id="-",
            oauth_client_secret="-", session_key="-", session_max_age_s=1, login_max_age_s=1, base_url="-",
            request_timeout_s=60, call_timeout_s=15, models={**DEFAULT_MODELS, "tools": choice},
        )  # fmt: skip
        ai = AI(lambda: client, config)
        right = 0
        for text, expected in CASES:
            context = ToolContext(
                session,
                text,
                now,
                datetime.now(UTC) + timedelta(seconds=30),
                InMemoryStore(),
                calendar,
                ai,
                config,
            )
            started = time.monotonic()
            found = ai.run_tools("tools", assistant._tools_system(calendar, now), text, read_tools, context)
            got = found.text if found is not None else None
            ok = got == expected
            right += ok
            took = time.monotonic() - started
            print(
                f"{'PASS' if ok else 'FAIL'}  {took:5.1f}s  {label} «{text}» -> {got} (expected {expected})"
            )
        print(f"{label}: {right} of {len(CASES)}")
        best = max(best, right)
    print("SMOKE PASSED" if best == len(CASES) else f"SMOKE FAILED: best {best} of {len(CASES)}")
    return 0 if best == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
