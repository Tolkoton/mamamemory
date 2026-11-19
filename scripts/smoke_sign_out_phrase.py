"""Smoke of slice sign-out-phrase, real models: the loop stays silent on «як вийти з акаунта?» and the router
answers `sign_out`; the neighbours keep their tool and intent. PASS when every one of RUNS runs matches.

The loop's system prompt is built as on the server (`_with_memory`: memory and recent turns); every tool's
`run` records the call instead of reading Google or Firestore; models come from `load_config`.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python scripts/smoke_sign_out_phrase.py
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
from mamamemory.config import EU_TTS_ENDPOINT, FIRESTORE_DATABASE, Config, load_config
from mamamemory.integrations.ai import AI
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Reply
from mamamemory.tools import Tool, ToolContext, ToolResult

RUNS = int(os.environ.get("RUNS", "3"))
CASES: list[tuple[str, str | None, str]] = [
    ("як вийти з акаунта?", None, "sign_out"),
    ("вийди з акаунта", None, "sign_out"),
    ("як мені вилогінитись?", None, "sign_out"),
    ("що ти вмієш?", "help", "help"),
    ("як з тобою працювати?", "help", "help"),
    ("нагадай вийти з дому о восьмій", "tasks_add", "new_task"),
    ("видали задачу купити ліки", "tasks_delete", "edit"),
]


class Calendar:
    def timezone(self) -> str:
        return "Europe/Berlin"


def _no_google() -> Credentials:
    raise RuntimeError("the smoke signs in to no Google account")


def _config() -> Config:
    """`load_config` over the server's regions, secrets stubbed: the models as on the server."""
    return load_config(
        {
            "GCP_PROJECT": os.environ["GCP_PROJECT"],
            "VERTEX_LOCATION": os.environ.get("VERTEX_LOCATION", "eu"),
            "FIRESTORE_DATABASE": FIRESTORE_DATABASE, "TTS_ENDPOINT": EU_TTS_ENDPOINT,
            "REGION": "europe-west3",
            "OAUTH_CLIENT_ID": "-", "OAUTH_CLIENT_SECRET": "-", "SESSION_KEY": "-", "SESSION_MAX_AGE_S": "1",
            "LOGIN_MAX_AGE_S": "1", "BASE_URL": "-", "REQUEST_TIMEOUT_S": "60", "CALL_TIMEOUT_S": "15",
        }
    )  # fmt: skip


def _recording(tool: Tool) -> Tool:
    """The same declaration; `run` answers with the tool's name."""

    def run(context: ToolContext, args: dict[str, Any]) -> ToolResult:
        return ToolResult(Reply(tool.name), tool.name)

    return dataclasses.replace(tool, run=run)


def main() -> int:
    config = _config()
    client = genai.Client(vertexai=True, project=config.gcp_project, location=config.vertex_location)
    ai = AI(lambda: client, config)
    session = Session(account_id="smoke", google_credentials=_no_google)
    calendar: Any = Calendar()
    declared = [_recording(tool) for tool in tools.TOOLS]
    right = total = 0
    for run in range(1, RUNS + 1):
        for text, tool, intent in CASES:
            now = datetime.now(UTC)
            store = InMemoryStore()
            deadline = now + timedelta(seconds=30)
            context = ToolContext(session, text, now, deadline, store, calendar, ai, config)
            system = assistant._with_memory(session, store, calendar, now)
            found = ai.run_tools("tools", system, text, declared, context)
            got_tool = found.text if found is not None else None
            prompt = assistant._route_prompt(text, None)
            got_intent = ai.generate_json("route", prompt, assistant.route_schema(None)).get("intent")
            ok = got_tool == tool and got_intent == intent
            right += ok
            total += 1
            print(
                f"{'PASS' if ok else 'FAIL'}  #{run} «{text}» -> loop {got_tool} (expected {tool}), "
                f"route {got_intent} (expected {intent})"
            )
    print("SMOKE PASSED" if right == total else f"SMOKE FAILED: {right} of {total}")
    return 0 if right == total else 1


if __name__ == "__main__":
    sys.exit(main())
