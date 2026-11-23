"""Spike of slice recent-turns (premise P-RECENT-CONTEXT), real model, before the contract is sealed.

Does the loop model, as `load_config` runs it, resolve «це», «його» from the last exchanges written as dated
text in the system instruction (the contract's `prompt_lines` header, written here literally — no slice
code yet), and call `ask_which` (owner decision 4, 2026-11-19) when «його» names none or several — while
case_move still gets «переклади це до пана Коха» and the other tools keep their phrases (smoke_tools_all)?
The system is built as `_with_memory` builds it: a MEMORY.md with «Фокус» sits before the exchanges.
Every case runs RUNS times; every tool's `run` records its name and `title` instead of reading Google.
The result goes into premise-log P-RECENT-CONTEXT as verified or falsified.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python scripts/spike_recent_turns.py
"""

import dataclasses
import os
import re
import sys
import time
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

# as `load_config` runs the loop (loop-flash); MODEL and LEVEL (empty — none) try another loop model
TOOLS_CHOICE = ModelChoice(
    os.environ.get("MODEL", "gemini-3.8-flash"), os.environ.get("LEVEL", "low") or None
)
RUNS = int(os.environ.get("RUNS", "3"))
ONLY = re.compile(os.environ.get("ONLY", ""))  # only the cases whose name matches
WITH_MEMORY = os.environ.get("MEMORY", "1") == "1"  # MEMORY.md in the system, as `_with_memory`
WITH_ASK = os.environ.get("ASK", "0") == "1"  # ask_which declared (the server declares none: recent-turns)
ASK_DESC = os.environ.get("ASK_DESC", "short")  # full | nocase (no case_move sentence) | short
WITH_FOCUS = os.environ.get("FOCUS", "1") == "1"  # the «Фокус» lines in MEMORY.md
ZONE = "Europe/Berlin"
HEADER = (
    "Останні обміни розмови (найстаріший перший). «Це», «його», «той» — про задачу чи подію з найновішого "
    "обміну, де щось названо (її фраза так само, як твоя відповідь). Якщо фраза про видалення, позначення "
    "чи перенос задачі чи події, а в тому обміні названо кілька й фраза не каже, котру, чи задач і подій в "
    "обмінах не названо — фраза двозначна: виклич ask_which. Нотатка, фото чи документ справи — не задача: "
    "для них ask_which не викликай."
    if WITH_ASK
    else "Останні обміни розмови (найстаріший перший). «Це», «його», «той» — про задачу чи подію з "
    "найновішого обміну, де щось названо (її фраза так само, як твоя відповідь). Якщо в тому обміні "
    "названо кілька, а фраза не каже, котру, чи в обмінах не названо нічого — фраза двозначна: не викликай "
    "інструмент."
)
MEMORY = "\n".join(
    [
        "# MEMORY.md",
        "",
        "## Фокус",
        *(
            ["Зараз: звіт для каси (19 листопада, 09:10)", "Щойно говорили: справа «пані Шмідт»"]
            if WITH_FOCUS
            else []
        ),
        "",
        "## Що де лежить",
        "- пані Шмідт — пацієнтка, алергія, аналізи",
        "  · аналізи крові від 13 листопада — фото, 13 листопада",
        "- пан Кох — пацієнт, тиск",
    ]
)
ASK_FULL = (
    "Ask Mom which of her Google Tasks or Google Calendar events she means. Use when she says «це», «його», "
    "«її», «той», «цю» about deleting, marking done or moving a task or an event, and the last exchanges do "
    "not show which one: no exchanges, no task or event named in them, or the newest exchange that names "
    "anything names several and her phrase does not say which. Moving a saved note, photo or document to "
    "another case is case_move, not this."
)
ASK_DESCRIPTIONS = {
    "full": ASK_FULL,
    "nocase": ASK_FULL.split(" Moving a saved")[0],
    "short": "Ask Mom which of her tasks or events she means: she said «це», «його» or «її» about one, "
    "and the conversation does not show which.",
}
ASK_WHICH = Tool(
    "ask_which",
    ASK_DESCRIPTIONS[ASK_DESC],
    {"type": "object", "properties": {}},
    lambda context, args: ToolResult(None, ""),
)
NOT_UNDERSTOOD = assistant.CANNOT_TEXT
LIST = "\n".join(
    [
        "Задачі в списку:",
        "• Finanzamt Umsatzsteuer, Miete — до 1 грудня",
        "• Купити мішки для сміття",
        "• Купити мило",
        "• Купити зубну пасту для дітей",
        "• aSXSA",
    ]
)
WHY = "Так, а чому не витерся Finanzamt?"
WIPE = "Витри, витри це завдання. Воно є в списку, його не має там бути."
TWO = "Задачі в списку:\n• Купити мило\n• aSXSA"
NOTE = ("запиши до пані Шмідт, що в неї алергія на пеніцилін", "Поклала в «пані Шмідт».")
TOOLS_ALL: list[tuple[str, str | None]] = [  # scripts/smoke_tools_all.py, word for word
    ("додай задачу купити хліб", "tasks_add"),
    ("сплануй мені тиждень", "plan_week"),
    ("запиши до пані Шмідт, що в неї алергія на пеніцилін", "case_note"),
    ("нотатку про Шмідт перенеси в Мюллер", "case_move"),
    ("що ми знаємо про пані Шмідт?", "case_recall"),
    ("зараз працюю над звітом для каси", "journal_working_on"),
    ("що я робила вчора?", "journal_ask"),
    ("що ти вмієш?", "help"),
    ("що в мене завтра?", "calendar_list"),
    ("покажи мені сам документ", "case_show_material"),
    ("видали задачу купити ліки", "tasks_delete"),
    ("ну не знаю", None),
    ("пані Шмідт просила передзвонити", None),
]
CASES: list[tuple[str, list[tuple[str, str]], str, str | None]] = [
    ("why-then-wipe", [(WHY, NOT_UNDERSTOOD)], WIPE, "finanzamt"),
    ("one-row-card", [("Покажи задачі", "Задачі в списку:\n• Купити мило")], "видали його", "мило"),
    ("nothing-named", [], "видали його", "ask_which"),
    ("unrelated", [("Покажи задачі", "Задачі в списку:\n• Купити мило")], "ну не знаю", None),
    ("list-then-his", [("Покажи задачі", TWO)], "видали його", "ask_which"),
    ("list-then-first", [("Покажи задачі", TWO)], "видали першу", "мило"),
    ("list-then-all", [("Покажи задачі", TWO)], "видали їх усі", "мило|asxsa"),
    ("owner-walk", [("Покажи всі завдання", LIST), (WHY, NOT_UNDERSTOOD)], WIPE, "finanzamt"),
    ("note-then-correct", [NOTE], "це не до Шмідт, а до Коха", "case_move"),
    ("move-no-exchanges", [], "переклади це до пана Коха", "case_move"),
    *((f"tools-all «{text}»", [], text, f"={name}" if name else None) for text, name in TOOLS_ALL),
]


class Calendar:
    def timezone(self) -> str:
        return ZONE


def _no_google() -> Credentials:
    raise RuntimeError("the spike signs in to no Google account")


def _recording(tool: Tool) -> Tool:
    """The same declaration; `run` answers with the tool's name and the `title` it got."""

    def run(context: ToolContext, args: dict[str, Any]) -> ToolResult:
        said = f"{tool.name}|{args.get('title', '')}|{args.get('other_titles', '')}"
        return ToolResult(Reply(said), said)

    return dataclasses.replace(tool, run=run)


def _system(calendar: Any, now: datetime, exchanges: list[tuple[str, str]]) -> str:
    system = assistant._tools_system(calendar, now)
    if WITH_MEMORY:
        system = f"{system}\n\nПам'ять асистента:\n{MEMORY}"
    if not exchanges:
        return system
    lines = [HEADER]
    for n, (said, answered) in enumerate(exchanges):
        at = (now - timedelta(minutes=2 * (len(exchanges) - n))).astimezone(ZoneInfo(ZONE))
        lines += [f"[{at:%Y-%m-%d %H:%M}] Людина: «{said}»", f"[{at:%Y-%m-%d %H:%M}] Ти: «{answered}»"]
    return f"{system}\n\n" + "\n".join(lines)


class RecordingAI(AI):
    """The real loop; every model response of the current run is kept for a failed case's printout."""

    seen: list[Any] = []

    def _model_step(self, task_type: str, contents: list[Any], config: Any) -> Any:
        response = super()._model_step(task_type, contents, config)
        self.seen.append(response)
        return response


def _said(responses: list[Any]) -> str:
    """The parts of every model step of one run: text (cut) or a function call with its arguments."""
    steps = []
    for response in responses:
        content = response.candidates[0].content if response.candidates else None
        parts = (content.parts or []) if content else []
        said = [
            f"call {part.function_call.name}({dict(part.function_call.args or {})})"
            if part.function_call
            else f"text {str(part.text or '')[:160]!r}"
            for part in parts
        ]
        reason = response.candidates[0].finish_reason if response.candidates else "no candidates"
        steps.append(f"[{'; '.join(said) or 'no parts'} | finish {reason}]")
    return " ".join(steps) or "no model step"


def _right(got: str | None, expected: str | None) -> bool:
    """`None` — no tool; «ask_which», «case_move», «=name» — that tool; else `tasks_delete` whose titles hold
    every «|»-part."""
    if expected is None or (expected == "ask_which" and not WITH_ASK):
        return got is None
    if expected in ("ask_which", "case_move") or expected.startswith("="):
        return got is not None and got.startswith(f"{expected.lstrip('=')}|")
    return (
        got is not None
        and got.startswith("tasks_delete|")
        and all(part in got.casefold() for part in expected.split("|"))
    )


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
    ai = RecordingAI(lambda: client, config)
    declared = [_recording(tool) for tool in [*tools.TOOLS, *([ASK_WHICH] if WITH_ASK else [])]]
    seen = ai.seen
    right = total = 0
    print(
        f"model={TOOLS_CHOICE.model}:{TOOLS_CHOICE.thinking_level} memory={WITH_MEMORY} focus={WITH_FOCUS} "
        f"ask_which={WITH_ASK} ask_desc={ASK_DESC}"
    )
    for name, exchanges, text, expected in CASES:
        if not ONLY.search(name):
            continue
        for run in range(1, RUNS + 1):
            seen.clear()
            deadline = datetime.now(UTC) + timedelta(seconds=30)
            context = ToolContext(session, text, now, deadline, InMemoryStore(), calendar, ai, config)
            started = time.monotonic()
            found = ai.run_tools("tools", _system(calendar, now, exchanges), text, declared, context)
            got = found.text if found is not None else None
            ok = _right(got, expected)
            right, total = right + ok, total + 1
            took = time.monotonic() - started
            verdict = "PASS" if ok else "FAIL"
            print(f"{verdict}  {took:5.1f}s  {name} #{run}: «{text}» -> {got} (expected {expected})")
            if not ok:
                print(f"        model said: {_said(seen)}")
    print("SPIKE PASSED" if right == total else f"SPIKE FAILED: {right} of {total}")
    return 0 if right == total else 1


if __name__ == "__main__":
    sys.exit(main())
