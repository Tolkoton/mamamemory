"""Smoke of slice find-document, real models, chained.

The owner's real resume text → a real short description → the search on an index built from those
descriptions → the tool choice with the real loop system and MEMORY.md.

(а) `summarize_document` on the resume text (read from Firestore: the account and material below) and on a
TSH lab text — printed; does the resume line say «резюме»? an observation.
(б) `documents.find` on an in-memory store with the case «Робота» (the resume), the case «пані Шмідт» (the
labs) and a photo without a case, described by (а): «моє резюме» → the resume; «аналізи» → the labs;
«рецепт від лікаря» → nothing.
(в) phrases → tool with `_tools_system` + MEMORY.md of that store.
PASS when (б) and (в) all pass, no call raised.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python scripts/smoke_find_document.py
"""

import dataclasses
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from google import genai
from google.cloud import firestore
from google.oauth2.credentials import Credentials

from mamamemory import assistant, cases, memory, tools
from mamamemory.access import Session
from mamamemory.cases import documents
from mamamemory.config import DEFAULT_MODELS, Config, ModelChoice
from mamamemory.integrations.ai import AI
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Reply
from mamamemory.tools import Tool, ToolContext, ToolResult

OWNER = "104839836105981044615"
RESUME = "e5eaf9b17f6c413db4fe4e498681bf60"
LABS = (
    "Labor Dr. Weber. Patientin: Schmidt, Anna. Datum 13.11.2026. TSH 4,9 mU/l (Referenz 0,4–4,0), "
    "fT4 1,1 ng/dl, fT3 3,0 pg/ml. Beurteilung: latente Hypothyreose, Kontrolle in 6 Wochen."
)
PHOTO = "На фото зображено внутрішній кут транспортного засобу зі світлими сидіннями."
TOOL_CASES: list[tuple[str, str]] = [
    ("покажи мені моє резюме", "document_find"),
    ("які в нас є папки і файли?", "documents_list"),
    ("які в мене справи?", "documents_list"),
    ("покажи документ пані Шмідт", "case_show_material"),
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


def _config() -> Config:
    return Config(
        gcp_project=os.environ["GCP_PROJECT"], firestore_database="mamamemory", vertex_location="eu",
        tts_endpoint="eu-texttospeech.googleapis.com", region="europe-west3", oauth_client_id="-",
        oauth_client_secret="-", session_key="-", session_max_age_s=1, login_max_age_s=1, base_url="-",
        request_timeout_s=60, call_timeout_s=15,
        models=_swapped({**DEFAULT_MODELS, "tools": ModelChoice("gemini-4-hydrogen", "low")}),
    )  # fmt: skip


def _resume_text() -> str:
    db = firestore.Client(project=os.environ["GCP_PROJECT"], database="mamamemory")
    data = db.collection("accounts").document(OWNER).collection("materials").document(RESUME).get().to_dict()
    return str((data or {}).get("text") or "")


def _material(
    material_id: str, kind: Literal["photo", "file"], mime: str, text: str, case_id: str | None, day: int
) -> cases.Material:
    return cases.Material(
        material_id, kind, text, "placed" if case_id else "unplaced", case_id, None, f"gs://smoke/{material_id}",
        mime, datetime(2026, 11, day, 10, tzinfo=UTC), False,
    )  # fmt: skip


def _recording(tool: Tool) -> Tool:
    def run(context: ToolContext, args: dict[str, Any]) -> ToolResult:
        return ToolResult(Reply(tool.name), tool.name)

    return dataclasses.replace(tool, run=run)


def main() -> int:
    client = genai.Client(
        vertexai=True, project=os.environ["GCP_PROJECT"], location=os.environ.get("VERTEX_LOCATION", "eu")
    )
    config = _config()
    ai = AI(lambda: client, config)
    now = datetime.now(UTC)
    session = Session(account_id="smoke", google_credentials=_no_google)
    calendar: Any = Calendar()
    store = InMemoryStore()
    resume = _material("cv", "file", "application/pdf", _resume_text(), "c-work", 15)
    labs = _material("lab", "photo", "image/jpeg", LABS, "c-s", 13)
    photo = _material("ph", "photo", "image/jpeg", PHOTO, None, 7)
    print(f"resume text: {len(resume.text.split())} words")
    for material in (resume, labs, photo):
        started = time.monotonic()
        summary = cases.summarize(material, ai=ai)
        took = time.monotonic() - started
        print(f"(а) {took:5.1f}s  {material.material_id}: {summary}")
        cases.save_material(session, store, dataclasses.replace(material, summary=summary))
    store.set(
        "smoke", "cases/c-work", {"name": "Робота", "description": "пошук роботи", "created": now.isoformat()}
    )
    store.set(
        "smoke", "cases/c-s", {"name": "пані Шмідт", "description": "пацієнтка", "created": now.isoformat()}
    )
    right, total = 0, 0
    for what, expected in (("моє резюме", ["cv"]), ("аналізи", ["lab"]), ("рецепт від лікаря", [])):
        store.delete("smoke", documents.RECALL_LAST)
        started = time.monotonic()
        later = datetime.now(UTC) + timedelta(minutes=5)
        reply = documents.find(session, what, store=store, ai=ai, calendar=calendar, deadline=later)
        took = time.monotonic() - started
        got = [d.material_id for d in reply.documents or []]
        ok = got == expected
        right, total = right + ok, total + 1
        mark = "PASS" if ok else "FAIL"
        print(f"(б) {mark}  {took:5.1f}s  «{what}» -> {got} {reply.text!r} (expected {expected})")
    system = assistant._tools_system(calendar, now)
    system += "\n\nПам'ять асистента:\n" + memory.render(session, store=store, now=now, zone="Europe/Berlin")
    print(system.split("Пам'ять асистента:")[1])
    declared = [_recording(tool) for tool in tools.TOOLS]
    for text, name in TOOL_CASES:
        deadline = datetime.now(UTC) + timedelta(seconds=30)
        context = ToolContext(session, text, now, deadline, store, calendar, ai, config)
        started = time.monotonic()
        found = ai.run_tools("tools", system, text, declared, context)
        took = time.monotonic() - started
        chosen = found.text if found is not None else None
        ok = chosen == name
        right, total = right + ok, total + 1
        print(f"(в) {'PASS' if ok else 'FAIL'}  {took:5.1f}s  «{text}» -> {chosen} (expected {name})")
    print("SMOKE PASSED" if right == total else f"SMOKE FAILED: {right} of {total}")
    return 0 if right == total else 1


if __name__ == "__main__":
    sys.exit(main())
