"""Smoke of slice confirm-core (F6 S3a), real model Flash: does the loop pick the proposing tool and the name.

«видали задачу aSXSA» → tasks_delete(asxsa…); «я зробила купити ліки» → tasks_complete(…лік…);
«прибери з календаря лікаря» → calendar_delete(…лікар…); «видали тестові таски» → tasks_delete(…тест…);
«які в мене задачі?» → tasks_list; «додай задачу купити хліб» → tasks_add (tools-all). All 6 must pass.
Tools are recording stand-ins: no Google.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python scripts/smoke_confirm_core.py
"""

import dataclasses
import os
import sys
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

CASES: list[tuple[str, str | None, str]] = [
    ("видали задачу aSXSA", "tasks_delete", "asxsa"),
    ("я зробила купити ліки", "tasks_complete", "лік"),
    ("прибери з календаря лікаря", "calendar_delete", "лікар"),
    ("видали тестові таски", "tasks_delete", "тест"),
    ("які в мене задачі?", "tasks_list", ""),
    ("додай задачу купити хліб", "tasks_add", ""),
]


class Calendar:
    def timezone(self) -> str:
        return "Europe/Berlin"


def _no_google() -> Credentials:
    raise RuntimeError("the smoke signs in to no Google account")


def _recording(tool: Tool) -> Tool:
    def run(context: ToolContext, args: dict[str, Any]) -> ToolResult:
        said = f"{tool.name}|{str(args.get('title', '')).casefold()}"
        return ToolResult(Reply(said), said)

    return dataclasses.replace(tool, run=run)


def main() -> int:
    client = genai.Client(
        vertexai=True, project=os.environ["GCP_PROJECT"], location=os.environ.get("VERTEX_LOCATION", "eu")
    )
    config = Config(
        gcp_project=os.environ["GCP_PROJECT"], firestore_database="mamamemory", vertex_location="eu",
        tts_endpoint="eu-texttospeech.googleapis.com", region="europe-west3", oauth_client_id="-",
        oauth_client_secret="-", session_key="-", session_max_age_s=1, login_max_age_s=1, base_url="-",
        request_timeout_s=60, call_timeout_s=15,
        models={**DEFAULT_MODELS, "tools": ModelChoice("gemini-3.8-flash", "low")},
    )  # fmt: skip
    ai = AI(lambda: client, config)
    now = datetime.now(UTC)
    session = Session(account_id="smoke", google_credentials=_no_google)
    calendar: Any = Calendar()
    recorded = [_recording(tool) for tool in tools.TOOLS]
    failed = 0
    for text, name, stem in CASES:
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
        found = ai.run_tools("tools", assistant._tools_system(calendar, now), text, recorded, context)
        got = found.text if found is not None else None
        if name is None:
            ok = got is None
        else:
            tool_name, _, title = (got or "").partition("|")
            ok = tool_name == name and stem in title
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  «{text}» -> {got} (expected {name} {stem!r})")
    print("SMOKE PASSED" if failed == 0 else f"SMOKE FAILED: {failed} of {len(CASES)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
