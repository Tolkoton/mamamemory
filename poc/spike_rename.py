"""Spike of f11-rename S1 rename-core (premise P-LOOP-RENAME), real loop model, before the contract is sealed.

Does the loop model, as `load_config` runs it, call a new tool `rename` for the owner's phrases — the item
named by its time from the day card in the last exchange, by its name, or after «додай до …» — with `append` /
`new_title`, while «додай задачу …» stays `tasks_add` and the move / delete tools keep their phrases? `rename`
here is a draft declaration (no slice code yet); every tool's `run` records its name and arguments instead of
reading Google.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python poc/spike_rename.py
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
RENAME = Tool(
    "rename",
    "Propose changing the title of Mom's task or calendar event; nothing changes until she says «так». "
    "Use for «допиши до … X», «додай до назви … X», «відредагуй …, допиши X», «перейменуй … на Y», "
    "«зміни назву … на Y», «виправ назву …». The item is named by its title, by «це» / «його», "
    "or by its time on the plan just shown («таска на 16:00», «та, що о четвертій»). "
    "«додай задачу X» or «додай X» without an existing item is a new task (tasks_add), not this.",
    {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "The item's name as Mom said it, if she named it"},
            "at_time": {
                "type": "string",
                "description": "HH:MM — the item's time on the shown plan, if named by time",
            },
            "day": {"type": "string", "description": "YYYY-MM-DD, if she named the item's day"},
            "append": {"type": "string", "description": "Text to add at the end of the title («допиши X»)"},
            "new_title": {"type": "string", "description": "The whole new title («перейменуй на Y»)"},
        },
    },
    lambda context, args: ToolResult(None, ""),
)
WEEK_CARD = (
    "На цей тиждень:\nПонеділок, 30 листопада:\n• 16:00 Standup\nСереда, 2 грудня:\n• 16:00 Standup\n"
    "П'ятниця, 4 грудня:\n• 16:00 Standup"
)
WEEK = [("що в мене на тиждень?", WEEK_CARD)]
CASES: list[tuple[str, list[tuple[str, str]], str, dict[str, Any]]] = [
    (
        "owner-16",
        PLAN,
        "Відредагуй таску на 16:00, допиши е-е розказати Сему про персональних асистентів.",
        {"tool": "rename", "at_time": "16:00", "append": "сему"},
    ),
    (
        "owner-16-short",
        PLAN,
        "допиши до таски на 16:00 розказати Сему",
        {"tool": "rename", "at_time": "16:00", "append": "сему"},
    ),
    (
        "four-pm",
        PLAN,
        "до тієї, що о четвертій, допиши подзвонити Лутцу",
        {"tool": "rename", "at_time": "16:00", "append": "лутц"},
    ),
    (
        "rename-task",
        [],
        "перейменуй задачу купити бульбу на купити картоплю",
        {"tool": "rename", "title": "бульб", "new_title": "картопл"},
    ),
    (
        "change-name",
        [],
        "зміни назву зустрічі з Лутцом на обід з Лутцом",
        {"tool": "rename", "title": "лутц", "new_title": "обід"},
    ),
    (
        "add-to",
        PLAN,
        "додай до Prep Codecentric нотатки",
        {"tool": "rename", "title": "prep", "append": "нотатки"},
    ),
    ("add-task", [], "додай задачу нотатки", {"tool": "tasks_add"}),
    ("add-plain", [], "додай купити хліб", {"tool": "tasks_add"}),
    ("move", PLAN, "перенеси Prep Codecentric на завтра о десятій", {"tool": "calendar_edit"}),
    ("delete", [], "видали задачу Finanzamt", {"tool": "tasks_delete"}),
    (
        "no-append-time",
        [
            *PLAN,
            (
                "Відредагуй таску на 16:00, допиши розказати Сему",
                "Змінити назву «Sam read doc, esg marking page» на "
                "«Sam read doc, esg marking page, розказати Сему»?",
            ),
        ],
        "ні, допиши подзвонити Лутцу",
        {"tool": "rename", "append": "лутц", "title_not": "сему"},
    ),
    (
        "no-append-name",
        [
            (
                "допиши до Prep Codecentric нотатки",
                "Змінити назву «Prep Codecentric» на «Prep Codecentric, нотатки»?",
            ),
        ],
        "ні, допиши слайди",
        {"tool": "rename", "append": "слайди", "title_not": "нотатки"},
    ),
    (
        "week-two-days-not-today",
        [
            (
                "що в мене на тиждень?",
                "На цей тиждень:\nПонеділок, 30 листопада:\n• 16:00 Standup\nВівторок, 1 грудня:\n"
                "• 10:00 Лікар\nП'ятниця, 4 грудня:\n• 16:00 Standup",
            )
        ],
        "допиши до таски на 16:00 нотатки",
        {"tool": "rename", "at_time": "16:00", "append": "нотатки"},
    ),
    (
        "week-day",
        WEEK,
        "допиши до таски у середу о 16:00 нотатки",
        {"tool": "rename", "at_time": "16:00", "append": "нотатки", "day": "-12-02"},
    ),
    (
        "week-day-empty",
        WEEK,
        "допиши до таски у четвер о 16:00 нотатки",
        {"tool": "rename", "at_time": "16:00", "append": "нотатки", "day": "-12-03"},
    ),
    (
        "next-week-two-days",
        [
            (
                "що в мене наступного тижня?",
                "На наступний тиждень:\nВівторок, 8 грудня:\n• 15:00 перевірка дня abc1234\n"
                "Четвер, 10 грудня:\n• 15:00 перевірка дня abc1234",
            )
        ],
        "допиши до таски на 15:00 тест",
        {"tool": "rename", "at_time": "15:00", "append": "тест"},
    ),
    (
        "day-three-rows",
        [
            (
                "що в мене сьогодні?",
                "На сьогодні:\n• 10:00 Prep Codecentric\n• 16:00 Standup\n• 16:00 Обід з Ганною\n"
                "• 16:00 Sam read doc\n• 17:00 ping Lutz",
            )
        ],
        "допиши до таски на 16:00 нотатки",
        {"tool": "rename", "at_time": "16:00", "append": "нотатки"},
    ),
    (
        "week-no-day",
        WEEK,
        "допиши до таски на 16:00 нотатки",
        {"tool": "rename", "at_time": "16:00", "append": "нотатки"},
    ),
    (
        "tomorrow-card",
        [("що в мене завтра?", TODAY_CARD.replace("На сьогодні", "На завтра"))],
        "допиши до таски на 16:00 розказати Сему",
        {"tool": "rename", "at_time": "16:00", "append": "сему"},
    ),
    (
        "this",
        [("Покажи задачі", "Задачі в списку:\n• Купити бульбу")],
        "перейменуй це на купити картоплю",
        {"tool": "rename", "title": "бульб", "new_title": "картопл"},
    ),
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
    if got is None:
        return False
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
    extra = os.environ.get("RENAME_EXTRA", "")
    print(f"RENAME_EXTRA: {extra!r}")
    if extra:
        tools.TOOLS[:] = [
            dataclasses.replace(t, description=t.description + " " + extra) if t.name == "rename" else t
            for t in tools.TOOLS
        ]
    # S1 put `rename` into tools.TOOLS (6320656): the real declaration, not the draft RENAME
    declared = (
        [_recording(tool) for tool in tools.TOOLS if True]
        if any(t.name == "rename" for t in tools.TOOLS)
        else [_recording(tool) for tool in [*tools.TOOLS, RENAME]]
    )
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
