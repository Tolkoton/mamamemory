"""Spike, real models: the tools loop and the router on «як вийти з акаунта?» (slice sign-out-phrase).

The owner (J-4 4b, AC-11): «як вийти з акаунта?», «вийди з акаунта», «як мені вилогінитись?» get «Натисніть
«Що я вмію», а внизу — «Вийти».». The frame (f7 S4) wants the loop silent on them (no tool → the router), and
a router intent `sign_out`. This prints, RUNS times per phrase, the tool the loop picks (or none) and the
router's intent:
- as the code is today;
- with HINT=1: `help` says «вихід з акаунта — не це», and the router knows `sign_out` (patched here only).
Nothing reads Google or Firestore; models come from `load_config`, as on the server.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu RUNS=5 uv run python scripts/spike_sign_out_phrase.py
    HINT=1 GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu RUNS=5 \
        uv run python scripts/spike_sign_out_phrase.py
"""

import dataclasses
import os
import sys
from collections import Counter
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

RUNS = int(os.environ.get("RUNS", "5"))
HINT = os.environ.get("HINT") == "1"
SIGN_OUT = ["як вийти з акаунта?", "вийди з акаунта", "як мені вилогінитись?"]
NEIGHBOURS = [
    "що ти вмієш?",
    "як з тобою працювати?",
    "нагадай вийти з дому о восьмій",
    "видали задачу купити ліки",
]
HELP_HINT = (
    " Not for signing out of the account («як вийти з акаунта?», «вийди з акаунта»): call no tool for that."
)
ROUTE_HINT = (
    " sign_out — мама питає, як вийти з акаунта, чи просить вийти («як вийти з акаунта?», «вийди з акаунта», "
    "«як мені вилогінитись?»); це не help (що вміє асистент) і не new_task («нагадай вийти з дому» — задача)."
)


class Calendar:
    def timezone(self) -> str:
        return "Europe/Berlin"


def _no_google() -> Credentials:
    raise RuntimeError("the spike signs in to no Google account")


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
    """The same declaration (with HINT, `help` warned off signing out); `run` answers with the tool's name."""

    def run(context: ToolContext, args: dict[str, Any]) -> ToolResult:
        return ToolResult(Reply(tool.name), tool.name)

    description = tool.description + HELP_HINT if HINT and tool.name == "help" else tool.description
    return dataclasses.replace(tool, description=description, run=run)


def _route(ai: AI, text: str) -> str:
    schema = assistant.route_schema(None)
    prompt = assistant._route_prompt(text, None)
    if HINT:
        enum = [*schema["properties"]["intent"]["enum"], "sign_out"]
        schema = {
            **schema,
            "properties": {**schema["properties"], "intent": {"type": "string", "enum": enum}},
        }
        prompt = prompt.replace(" other — щось інше.", ROUTE_HINT + " other — щось інше.")
    return str(ai.generate_json("route", prompt, schema).get("intent"))


def main() -> int:
    config = _config()
    client = genai.Client(vertexai=True, project=config.gcp_project, location=config.vertex_location)
    ai = AI(lambda: client, config)
    now = datetime.now(UTC)
    session = Session(account_id="spike", google_credentials=_no_google)
    calendar: Any = Calendar()
    declared = [_recording(tool) for tool in tools.TOOLS]
    print(f"HINT={int(HINT)} RUNS={RUNS}")
    for text in SIGN_OUT + NEIGHBOURS:
        loop: Counter[str] = Counter()
        route: Counter[str] = Counter()
        for _ in range(RUNS):
            deadline = datetime.now(UTC) + timedelta(seconds=30)
            context = ToolContext(session, text, now, deadline, InMemoryStore(), calendar, ai, config)
            found = ai.run_tools("tools", assistant._tools_system(calendar, now), text, declared, context)
            loop[found.text if found is not None else "none"] += 1
            route[_route(ai, text)] += 1
        print(f"«{text}»  loop: {dict(loop)}  route: {dict(route)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
