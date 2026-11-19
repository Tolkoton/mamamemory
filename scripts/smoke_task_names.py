"""Smoke of slice task-names, real model: do broken and distorted names reach the right task, and is the
missing one named, when the model fills the delete tool and the real `_propose_tasks` searches a fake list?

Three cases, one run each; the owner's walk phrase «Fitter завдання Finanzamt Umsatzsteuermittel» is printed,
not scored (what the model puts in `title` is the model's). The tools are the real ones over a fake Google
(the search as `GoogleWork.find_tasks`, nothing written); the models are the ones `load_config` gives the
server. The model's `title` / `other_titles` and the time of each call are printed. PASS on 3 of 3.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python scripts/smoke_task_names.py
"""

import os
import sys
import time
from datetime import UTC, date, datetime, timedelta
from typing import Any

from google import genai
from google.oauth2.credentials import Credentials

from mamamemory import assistant, matching, tools
from mamamemory.access import Session
from mamamemory.config import EU_TTS_ENDPOINT, FIRESTORE_DATABASE, Config, load_config
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_work import TaskItem
from mamamemory.integrations.store import InMemoryStore
from mamamemory.tools import ToolContext

ZONE = "Europe/Berlin"
FIN = "Finanzamt Umsatzsteuer, Miete"
TASKS = [
    TaskItem("t-1", "aSXSA"),
    TaskItem("t-2", FIN, date(2026, 12, 1)),
    TaskItem("t-3", "Купити мило"),
    TaskItem("t-4", "Купити бульбу"),
]
# phrase, the parts the first question must hold, the parts it must not hold (None — not scored)
CASES: list[tuple[str, list[str], list[str] | None]] = [
    ("Видали задачі купити бульбу і AS XSA", ["«Купити бульбу»", "(1 з 2)"], ["Не знайшла"]),
    ("видали Finanzamt Umsatzsteuermittel", [f"Може, «{FIN}»? Видалити її?"], ["Не знайшла"]),
    (
        "видали купити бульбу і купити слона",
        ["Не знайшла «", "слона»", "«Купити бульбу»"],
        ["Купити мило", "(1 з"],
    ),
    ("Fitter завдання Finanzamt Umsatzsteuermittel", [], None),
]


class Calendar:
    """The task list of the smoke: searched as `GoogleWork.find_tasks` does; nothing is written."""

    def timezone(self) -> str:
        return ZONE

    def find_tasks(self, text: str) -> list[TaskItem]:
        return [t for t in TASKS if matching.matches(text, t.title)]

    def list_open_tasks(self) -> list[TaskItem]:
        return list(TASKS)


class RecordingAI(AI):
    """The real loop; the arguments of every function call of the current run are kept for the printout."""

    calls: list[str] = []

    def _model_step(self, task_type: str, contents: list[Any], config: Any) -> Any:
        response = super()._model_step(task_type, contents, config)
        content = response.candidates[0].content if response.candidates else None
        for part in (content.parts or []) if content else []:
            if part.function_call:
                self.calls.append(f"{part.function_call.name}({dict(part.function_call.args or {})})")
        return response


def _no_google() -> Credentials:
    raise RuntimeError("the smoke signs in to no Google account")


def _config() -> Config:
    """`load_config` over the server's regions, secrets stubbed: the loop's model as on the server."""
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


def main() -> int:
    config = _config()
    client = genai.Client(vertexai=True, project=config.gcp_project, location=config.vertex_location)
    ai = RecordingAI(lambda: client, config)
    calendar: Any = Calendar()
    now = datetime.now(UTC)
    right = scored = 0
    for text, holds, lacks in CASES:
        session = Session(account_id="smoke", google_credentials=_no_google)
        ai.calls.clear()
        deadline = datetime.now(UTC) + timedelta(seconds=30)
        context = ToolContext(session, text, now, deadline, InMemoryStore(), calendar, ai, config)
        started = time.monotonic()
        found = ai.run_tools("tools", assistant._tools_system(calendar, now), text, tools.TOOLS, context)
        got = found.text if found is not None else None
        took = time.monotonic() - started
        if lacks is None:
            print(f"NOTE  {took:5.1f}s  «{text}» -> {got} | calls {ai.calls}")
            continue
        ok = got is not None and all(p in got for p in holds) and not any(p in got for p in lacks)
        right, scored = right + ok, scored + 1
        print(f"{'PASS' if ok else 'FAIL'}  {took:5.1f}s  «{text}» -> {got} | calls {ai.calls}")
    print("SMOKE PASSED" if right == scored else f"SMOKE FAILED: {right} of {scored}")
    return 0 if right == scored else 1


if __name__ == "__main__":
    sys.exit(main())
