"""Smoke of slice recent-turns, real model: does the loop, with the system `_with_memory` builds, resolve
«це», «його» from the stored exchanges and stay silent when they are ambiguous?

Twelve cases, one run each (repeats are the spike's, `scripts/spike_recent_turns.py`). The exchanges are
written by `recent.remember` into an in-memory store that also holds a non-empty «Фокус» of MEMORY.md (a case,
the case just talked about, a worklog entry), so the system is the production one. The models are the ones
`load_config` gives the server. Every tool's `run` records its name and titles instead of reading Google.
PASS on 12 of 12.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python scripts/smoke_recent_turns.py
"""

import dataclasses
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from google import genai
from google.oauth2.credentials import Credentials

from mamamemory import assistant, recent, tools
from mamamemory.access import Session
from mamamemory.cases import documents, worklog
from mamamemory.config import EU_TTS_ENDPOINT, FIRESTORE_DATABASE, Config, load_config
from mamamemory.integrations.ai import AI
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Reply
from mamamemory.tools import Tool, ToolContext, ToolResult

ZONE = "Europe/Berlin"
WHY = "Так, а чому не витерся Finanzamt?"
WIPE = "Витри, витри це завдання. Воно є в списку, його не має там бути."
NOT_UNDERSTOOD = assistant.CANNOT_TEXT
LIST = "\n".join(
    [
        "Задачі в списку:",
        "• Finanzamt Umsatzsteuer, Miete — до 1 грудня",
        "• Купити мішки для сміття",
        "• Купити мило",
        "• aSXSA",
    ]
)
ONE = "Задачі в списку:\n• Купити мило"
TWO = "Задачі в списку:\n• Купити мило\n• aSXSA"
NOTE = ("запиши до пані Шмідт, що в неї алергія на пеніцилін", "Поклала в «пані Шмідт».")
# name, exchanges, phrase, expected: None — no tool; "a|b" — any of these tools («-» — none);
# "tasks_delete:x|y" — that tool with every part in its titles.
CASES: list[tuple[str, list[tuple[str, str]], str, str | None]] = [
    ("why-then-wipe", [(WHY, NOT_UNDERSTOOD)], WIPE, "tasks_delete:finanzamt"),
    ("one-row-card", [("Покажи задачі", ONE)], "видали його", "tasks_delete:мило"),
    ("nothing-named", [], "видали його", None),
    ("unrelated", [("Покажи задачі", ONE)], "ну не знаю", "-|help"),
    ("list-then-his", [("Покажи задачі", TWO)], "видали його", None),
    ("owner-walk", [("Покажи всі завдання", LIST), (WHY, NOT_UNDERSTOOD)], WIPE, "tasks_delete:finanzamt"),
    ("list-then-first", [("Покажи задачі", TWO)], "видали першу", "tasks_delete:мило"),
    ("list-then-all", [("Покажи задачі", TWO)], "видали їх усі", "tasks_delete:мило|asxsa"),
    ("note-then-correct", [NOTE], "це не до Шмідт, а до Коха", "case_move"),
    ("move-no-exchanges", [], "переклади це до пана Коха", "case_move"),
    ("tomorrow", [], "що в мене завтра?", "calendar_list"),
    ("delete-named", [], "видали задачу купити ліки", "tasks_delete:купити ліки"),
]


class Calendar:
    def timezone(self) -> str:
        return ZONE


def _no_google() -> Credentials:
    raise RuntimeError("the smoke signs in to no Google account")


def _recording(tool: Tool) -> Tool:
    """The same declaration; `run` answers with the tool's name and the titles it got."""

    def run(context: ToolContext, args: dict[str, Any]) -> ToolResult:
        said = f"{tool.name}|{args.get('title', '')}|{args.get('other_titles', '')}"
        return ToolResult(Reply(said), said)

    return dataclasses.replace(tool, run=run)


def _memory(session: Session, store: InMemoryStore, now: datetime) -> None:
    """A «Фокус» that survives closing the app: a worklog entry and the case just talked about."""
    created = (now - timedelta(days=3)).isoformat()
    store.set(
        session.account_id,
        "cases/c-1",
        {"name": "пані Шмідт", "description": "пацієнтка", "created": created},
    )
    store.set(
        session.account_id, "cases/c-2", {"name": "пан Кох", "description": "пацієнт", "created": created}
    )
    store.set(session.account_id, documents.RECALL_LAST, {"case_id": "c-1"})
    worklog.add(session, "звіт для каси", "w-1", store=store, now=now - timedelta(hours=1))


def _right(got: str | None, expected: str | None) -> bool:
    if expected is None:
        return got is None
    if ":" in expected:
        name, parts = expected.split(":")
        return (
            got is not None
            and got.startswith(f"{name}|")
            and all(p in got.casefold() for p in parts.split("|"))
        )
    return any(
        (got is None) if name == "-" else (got or "").startswith(f"{name}|") for name in expected.split("|")
    )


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
    ai = AI(lambda: client, config)
    now = datetime.now(UTC)
    calendar: Any = Calendar()
    declared = [_recording(tool) for tool in tools.TOOLS]
    right = 0
    for name, exchanges, text, expected in CASES:
        session = Session(account_id=f"smoke-{name}", google_credentials=_no_google)
        store = InMemoryStore()
        _memory(session, store, now)
        conversation = f"smoke-{name}"
        for n, (said, answered) in enumerate(exchanges):
            at = now - timedelta(minutes=2 * (len(exchanges) - n))
            recent.remember(session, store, conversation, said, Reply(answered), at)
        system = assistant._with_memory(session, store, calendar, now, conversation)
        deadline = datetime.now(UTC) + timedelta(seconds=30)  # per case: the loop gives up at its deadline
        context = ToolContext(session, text, now, deadline, store, calendar, ai, config)
        started = time.monotonic()
        found = ai.run_tools("tools", system, text, declared, context)
        got = found.text if found is not None else None
        ok = _right(got, expected)
        right += ok
        took = time.monotonic() - started
        print(f"{'PASS' if ok else 'FAIL'}  {took:5.1f}s  {name}: «{text}» -> {got} (expected {expected})")
    print("SMOKE PASSED" if right == len(CASES) else f"SMOKE FAILED: {right} of {len(CASES)}")
    return 0 if right == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
