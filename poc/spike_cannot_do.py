"""Spike of f11-rename S4 cannot-do (premise P-LOOP-CANNOT), real loop model, before the contract is sealed.

Does the loop model, as `load_config` runs it, call a new tool `cannot_do` for a change no tool makes (repeat,
reminder, colour, guests, description) — and keep move / rename / add / delete / help on their own tools, and
silence on an unclear phrase? `cannot_do` is a draft declaration; every tool's `run` records its name and
args.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python poc/spike_cannot_do.py
"""

import dataclasses
import json
import os
import re
import sys
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from google import genai
from google.oauth2.credentials import Credentials

from mamamemory import assistant, tools
from mamamemory.access import Session
from mamamemory.config import DEFAULT_MODELS, Config, ModelChoice
from mamamemory.integrations.ai import AI
from mamamemory.integrations.store import InMemoryStore
from mamamemory.replies import Reply
from mamamemory.tools import Tool, ToolContext, ToolResult

TOOLS_CHOICE = ModelChoice(
    os.environ.get("MODEL", "gemini-3.8-flash"), os.environ.get("LEVEL", "low") or None
)
RUNS = int(os.environ.get("RUNS", "3"))
ONLY = re.compile(os.environ.get("ONLY", ""))
ZONE = "Europe/Berlin"
HEADER = (
    "Останні обміни розмови (найстаріший перший). «Це», «його», «той» — про задачу чи подію з найновішого "
    "обміну, де щось названо (її фраза так само, як твоя відповідь). Якщо в тому обміні названо кілька, а "
    "фраза не каже, котру, чи в обмінах не названо нічого — фраза двозначна: не викликай інструмент."
)
TODAY_CARD = (
    "На сьогодні:\n• 10:00 Prep Codecentric\n• 14:00 Case Study Myron Leskiv\n"
    "• 16:00 Sam read doc, esg marking page\n• 17:00 ping Lutz, Mensa, chi, hepako\n"
    "Задачі без часу:\n• Finanzamt Umsatzsteuer, Miete"
)
PLAN = [("Так, які там у нас плани на сьогодні?", TODAY_CARD)]
CANNOT_DO = Tool(
    "cannot_do",
    "Mom asks to change something about an existing task or event that no other tool can change: make it "
    "repeat, add or change a reminder, a colour, guests or attendees, a description, a location. Nothing is "
    "changed; the app tells her what it can do instead. Not for moving or changing its time or day "
    "(calendar_edit / tasks_edit), its title (rename), deleting, completing, or adding a new task.",
    {"type": "object", "properties": {"what": {"type": "string", "description": "What she asked to change"}}},
    lambda context, args: ToolResult(None, ""),
)
DOCTOR_CARD = "На сьогодні:\n• 10:00 Лікар\n• 16:00 Standup"
DAY = [("що в мене сьогодні?", DOCTOR_CARD)]
PLAN_CARD = [("Так, які там у нас плани на сьогодні?", TODAY_CARD)]
TASKS = [("які в мене задачі?", "Задачі в списку:\n• Купити хліб\n• Подзвонити Вольфу")]
NONE: dict[str, Any] = {"tool": None}
CASES: list[tuple[str, list[tuple[str, str]], str, dict[str, Any]]] = [
    ("repeat", DAY, "зроби лікаря повторюваним щотижня", {"tool": "cannot_do"}),
    ("repeat-no-card", [], "зроби лікаря повторюваним щотижня", {"tool": "cannot_do"}),
    ("repeat-daily", DAY, "нехай Standup повторюється щодня", {"tool": "cannot_do"}),
    ("reminder", DAY, "постав нагадування за годину до лікаря", {"tool": "cannot_do"}),
    ("colour", DAY, "зроби лікаря червоним", {"tool": "cannot_do"}),
    ("guests", DAY, "запроси Ганну на лікаря", {"tool": "cannot_do"}),
    ("description", DAY, "зміни опис лікаря: взяти аналізи", {"tool": "cannot_do"}),
    ("place", DAY, "зміни місце лікаря на Фрайбург", {"tool": "cannot_do"}),
    ("move", DAY, "перенеси лікаря на завтра", {"tool": "calendar_edit"}),
    ("time", DAY, "зміни час лікаря на 11", {"tool": "calendar_edit"}),
    ("rename", DAY, "перейменуй лікаря на стоматолог", {"tool": "rename"}),
    ("rename-change", DAY, "зміни назву лікаря на стоматолог", {"tool": "rename"}),
    ("append", DAY, "допиши до лікаря взяти аналізи", {"tool": "rename"}),
    ("add-task", DAY, "додай задачу купити хліб", {"tool": "tasks_add"}),
    ("delete", DAY, "видали лікаря", {"tool": "calendar_delete"}),
    ("help", [], "що ти вмієш?", {"tool": "help"}),
    ("unclear", DAY, "ну воно якось так", NONE),
    ("guest-add", DAY, "додай учасника Ганну до лікаря", {"tool": "cannot_do"}),
    ("task-move", TASKS, "перенеси задачу купити хліб на завтра", {"tool": "tasks_edit"}),
    ("task-done", TASKS, "познач купити хліб виконаною", {"tool": "tasks_complete"}),
    ("add-to", PLAN_CARD, "додай до Prep Codecentric нотатки", {"tool": "rename"}),
    ("add-to-text", PLAN_CARD, "додай до Sam read doc розказати Сему", {"tool": "rename"}),
    ("task-repeat", TASKS, "нехай задача купити хліб повторюється щотижня", {"tool": "cannot_do"}),
]


class Calendar:
    def timezone(self) -> str:
        return ZONE


def _no_google() -> Credentials:
    raise RuntimeError("the spike signs in to no Google account")


def _recording(tool: Tool) -> Tool:
    def run(context: ToolContext, args: dict[str, Any]) -> ToolResult:
        said = json.dumps({"tool": tool.name, **{k: v for k, v in args.items()}}, ensure_ascii=False)
        return ToolResult(Reply(said), said)

    return dataclasses.replace(tool, run=run)


def _system(calendar: Any, now: datetime, exchanges: list[tuple[str, str]]) -> str:
    system = assistant._tools_system(calendar, now)
    if not exchanges:
        return system
    lines = [HEADER]
    for n, (said, answered) in enumerate(exchanges):
        at = (now - timedelta(minutes=2 * (len(exchanges) - n))).astimezone(ZoneInfo(ZONE))
        lines += [f"[{at:%Y-%m-%d %H:%M}] Людина: «{said}»", f"[{at:%Y-%m-%d %H:%M}] Ти: «{answered}»"]
    return f"{system}\n\n" + "\n".join(lines)


def _right(got: str | None, expected: dict[str, Any]) -> bool:
    if got is None or not got.startswith("{"):
        return expected["tool"] is None
    call = json.loads(got)
    if call["tool"] != expected["tool"]:
        return False
    for key, want in expected.items():
        if key == "title_not":
            if want.casefold() in str(call.get("title", "")).casefold() or not (
                call.get("title") or call.get("at_time")
            ):
                return False
        elif key != "tool" and want.casefold() not in str(call.get(key, "")).casefold():
            return False
    return True


def main() -> int:
    client = genai.Client(
        vertexai=True, project=os.environ["GCP_PROJECT"], location=os.environ.get("VERTEX_LOCATION", "eu")
    )
    now = datetime.now(UTC)
    session = Session(account_id="spike", google_credentials=_no_google)
    calendar: Any = Calendar()
    config = Config(
        gcp_project=os.environ["GCP_PROJECT"], firestore_database="mamamemory", vertex_location="eu",
        tts_endpoint="eu-texttospeech.googleapis.com", region="europe-west3", oauth_client_id="-",
        oauth_client_secret="-", session_key="-", session_max_age_s=1, login_max_age_s=1, base_url="-",
        request_timeout_s=60, call_timeout_s=15, models={**DEFAULT_MODELS, "tools": TOOLS_CHOICE},
    )  # fmt: skip
    ai = AI(lambda: client, config)
    extra = os.environ.get("CANNOT_DO_EXTRA", "")
    print(f"CANNOT_DO_EXTRA: {extra!r}")
    draft = dataclasses.replace(CANNOT_DO, description=(CANNOT_DO.description + " " + extra).strip())
    rename_extra = os.environ.get("RENAME_EXTRA", "")
    print(f"RENAME_EXTRA: {rename_extra!r}")
    real = [
        dataclasses.replace(t, description=(t.description + " " + rename_extra).strip())
        if t.name == "rename"
        else t
        for t in tools.TOOLS
        if t.name != "cannot_do"
    ]
    declared = [_recording(tool) for tool in [*real, draft]]
    right = total = 0
    for name, exchanges, text, expected in CASES:
        if not ONLY.search(name):
            continue
        for run in range(1, RUNS + 1):
            deadline = datetime.now(UTC) + timedelta(seconds=30)
            context = ToolContext(session, text, now, deadline, InMemoryStore(), calendar, ai, config)
            found = ai.run_tools("tools", _system(calendar, now, exchanges), text, declared, context)
            got = found.text if found is not None else None
            ok = _right(got, expected)
            right, total = right + ok, total + 1
            print(f"{'PASS' if ok else 'FAIL'}  {name} #{run}: «{text}» -> {got}")
    print("SPIKE PASSED" if right == total else f"SPIKE FAILED: {right} of {total}")
    return 0 if right == total else 1


if __name__ == "__main__":
    sys.exit(main())
