"""Spike of f11-rename S3a rename-narrow-name (premise P-LOOP-NARROW), real loop model, before the seal.

When Mom names the item but not the text («допиши до лікаря», «перейменуй задачу купити хліб»), does the
loop model call `rename` with no `append` / `new_title` and a draft argument `ask` — `append` for
«допиши / додай до», `new_title` for «перейменуй / зміни назву» — while every case of
`poc/spike_cannot_do.py` keeps its tool? The helpers and the cannot-do cases are that spike's; `rename`
gets the draft property and sentence.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python poc/spike_rename_narrow.py
"""

import dataclasses
import importlib.util
import json
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from google import genai

from mamamemory import tools
from mamamemory.access import Session
from mamamemory.config import DEFAULT_MODELS, Config
from mamamemory.integrations.ai import AI
from mamamemory.integrations.store import InMemoryStore
from mamamemory.tools import ToolContext

_SPEC = importlib.util.spec_from_file_location(
    "spike_cannot_do", Path(__file__).with_name("spike_cannot_do.py")
)
assert _SPEC is not None and _SPEC.loader is not None
base: Any = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(base)

ASK = {
    "type": "string",
    "enum": ["append", "new_title"],
    "description": "Only when she did not say the text: «допиши до …» → append; «перейменуй …» → new_title",
}
SENTENCE = os.environ.get(
    "ASK_SENTENCE",
    "When she names the item but not the text — «допиши до лікаря», «додай щось до назви лікаря», "
    "«перейменуй задачу купити хліб», «зміни назву лікаря» — still call this tool, with no append and no "
    "new_title, and "
    "ask: append for adding to the title, new_title for a whole new title; the app asks her for the text.",
)
TASKS = base.TASKS
DAY = base.DAY
NARROW: list[tuple[str, list[tuple[str, str]], str, dict[str, Any]]] = [
    ("n-append", DAY, "допиши до лікаря", {"tool": "rename", "ask": "append", "empty": True}),
    ("n-append-time", DAY, "допиши до таски на 16:00", {"tool": "rename", "ask": "append", "empty": True}),
    (
        "n-append-want",
        DAY,
        "хочу дописати щось до лікаря",
        {"tool": "rename", "ask": "append", "empty": True},
    ),
    ("n-add-to", DAY, "додай щось до назви Standup", {"tool": "rename", "ask": "append", "empty": True}),
    (
        "n-rename-task",
        TASKS,
        "перейменуй задачу купити хліб",
        {"tool": "rename", "ask": "new_title", "empty": True},
    ),
    ("n-rename", DAY, "перейменуй лікаря", {"tool": "rename", "ask": "new_title", "empty": True}),
    ("n-change-name", DAY, "зміни назву лікаря", {"tool": "rename", "ask": "new_title", "empty": True}),
    (
        "n-change-name-time",
        DAY,
        "зміни назву події о 16:00",
        {"tool": "rename", "ask": "new_title", "empty": True},
    ),
    ("n-with-text", DAY, "допиши до лікаря взяти аналізи", {"tool": "rename", "append": "аналіз"}),
    ("n-with-name", DAY, "перейменуй лікаря на стоматолог", {"tool": "rename", "new_title": "стоматолог"}),
]


def _right(got: str | None, expected: dict[str, Any]) -> bool:
    if "ask" not in expected and "empty" not in expected:
        return bool(base._right(got, expected))
    if got is None or not got.startswith("{"):
        return False
    call = json.loads(got)
    if call["tool"] != expected["tool"] or call.get("ask") != expected["ask"]:
        return False
    return not (str(call.get("append") or "").strip() or str(call.get("new_title") or "").strip())


def _placed(description: str) -> str:
    """SENTENCE at the end, or with `BEFORE_ADD_TO=1` just before the cannot-do sentence that ends the
    description (`tests/test_cannot_do.py` b8 keeps it last)."""
    if os.environ.get("BEFORE_ADD_TO"):
        at = description.index("Whatever X is")
        return f"{description[:at]}{SENTENCE} {description[at:]}"
    return f"{description} {SENTENCE}"


def main() -> int:
    client = genai.Client(
        vertexai=True, project=os.environ["GCP_PROJECT"], location=os.environ.get("VERTEX_LOCATION", "eu")
    )
    now = datetime.now(UTC)
    session = Session(account_id="spike", google_credentials=base._no_google)
    calendar: Any = base.Calendar()
    config = Config(
        gcp_project=os.environ["GCP_PROJECT"], firestore_database="mamamemory", vertex_location="eu",
        tts_endpoint="eu-texttospeech.googleapis.com", region="europe-west3", oauth_client_id="-",
        oauth_client_secret="-", session_key="-", session_max_age_s=1, login_max_age_s=1, base_url="-",
        request_timeout_s=60, call_timeout_s=15, models={**DEFAULT_MODELS, "tools": base.TOOLS_CHOICE},
    )  # fmt: skip
    ai = AI(lambda: client, config)
    print(f"ASK_SENTENCE: {SENTENCE!r}")
    declared = []
    for tool in tools.TOOLS:
        if tool.name == "rename":
            schema = json.loads(json.dumps(tool.parameters_json_schema))
            schema["properties"]["ask"] = ASK
            tool = dataclasses.replace(
                tool, description=_placed(tool.description), parameters_json_schema=schema
            )
        declared.append(base._recording(tool))
    right = total = 0
    for name, exchanges, text, expected in [*NARROW, *base.CASES]:
        if not base.ONLY.search(name):
            continue
        for run in range(1, base.RUNS + 1):
            deadline = datetime.now(UTC) + timedelta(seconds=30)
            context = ToolContext(session, text, now, deadline, InMemoryStore(), calendar, ai, config)
            found = ai.run_tools("tools", base._system(calendar, now, exchanges), text, declared, context)
            got = found.text if found is not None else None
            ok = _right(got, expected)
            right, total = right + ok, total + 1
            print(f"{'PASS' if ok else 'FAIL'}  {name} #{run}: «{text}» -> {got}")
    print("SPIKE PASSED" if right == total else f"SPIKE FAILED: {right} of {total}")
    return 0 if right == total else 1


if __name__ == "__main__":
    sys.exit(main())
