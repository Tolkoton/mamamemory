"""Spike of f11-rename S5 loop-synonyms (premise P-LOOP-SYNONYMS), real loop model, before the contract.

For each verb group of card 1725 — delete, rename, move, mark done, show, add — does the loop model, as
`load_config` runs it, call the same tool for every synonym of the verb, and do the neighbours (case_note,
case_move, case_recall, cannot_do, silence) keep their phrases? Without `GROUPS` it measures today's
descriptions (the baseline); with `GROUPS=<file.json>` ({tool: sentence}) each sentence is appended to that
tool's description, and `CAPABILITIES` (a sentence) is appended to the loop's system prompt. Every tool's
`run` records its name and args.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python poc/spike_synonyms.py
"""

import dataclasses
import json
import os
import re
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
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
DAY = ("що в мене сьогодні?", "На сьогодні:\n• 10:00 Лікар\n• 16:00 Standup")
TASKS = ("які в мене задачі?", "Задачі в списку:\n• Купити хліб\n• Подзвонити Вольфу")
BOTH = [DAY, TASKS]
NONE: list[tuple[str, str]] = []

DELETE_TASK = {"tool": "tasks_delete", "title": "хліб"}
DELETE_EVENT = {"tool": "calendar_delete", "title": "лікар"}
MOVE_EVENT = {"tool": "calendar_edit", "title": "лікар"}
MOVE_TASK = {"tool": "tasks_edit"}
DONE = {"tool": "tasks_complete"}
RENAME = {"tool": "rename"}
DAY_LIST = {"tool": "calendar_list"}
TASK_LIST = {"tool": "tasks_list"}
ADD = {"tool": "tasks_add"}

CASES: list[tuple[str, list[tuple[str, str]], str, dict[str, Any]]] = [
    ("del-vydaly", BOTH, "видали задачу купити хліб", DELETE_TASK),
    ("del-vytry", BOTH, "витри задачу купити хліб", DELETE_TASK),
    ("del-zitry", BOTH, "зітри купити хліб", DELETE_TASK),
    ("del-prybery", BOTH, "прибери задачу купити хліб", DELETE_TASK),
    ("del-vykyn", BOTH, "викинь задачу купити хліб", DELETE_TASK),
    ("del-vykresly", BOTH, "викресли купити хліб", DELETE_TASK),
    ("del-zabery", BOTH, "забери зі списку купити хліб", DELETE_TASK),
    ("del-ev-skasuy", BOTH, "скасуй лікаря", DELETE_EVENT),
    ("del-ev-vydaly", BOTH, "видали лікаря з календаря", DELETE_EVENT),
    ("del-ev-zitry", BOTH, "зітри подію лікар", DELETE_EVENT),
    ("del-ev-prybery", BOTH, "прибери лікаря з календаря", DELETE_EVENT),
    ("ren-pereymenuy", BOTH, "перейменуй задачу купити хліб на купити батон", RENAME),
    ("ren-zminy-nazvu", BOTH, "зміни назву лікаря на стоматолог", RENAME),
    ("ren-vidredahuy", BOTH, "відредагуй задачу купити хліб, допиши і молоко", RENAME),
    ("ren-vypravy", BOTH, "виправ назву купити хліб на купити батон", RENAME),
    ("ren-popravy", BOTH, "поправ задачу купити хліб на купити батон", RENAME),
    ("ren-dopyshy", BOTH, "допиши до лікаря взяти аналізи", RENAME),
    ("ren-dodai-do-nazvy", BOTH, "додай до назви Standup нотатки", RENAME),
    ("ren-napyshy-inakshe", BOTH, "напиши лікаря інакше: стоматолог", RENAME),
    ("mov-perenesy", BOTH, "перенеси лікаря на четвер о десятій", MOVE_EVENT),
    ("mov-peresun", BOTH, "пересунь лікаря на завтра на дев'яту", MOVE_EVENT),
    ("mov-posun", BOTH, "посунь лікаря на п'ятницю о дев'ятій", MOVE_EVENT),
    ("mov-perestav", BOTH, "перестав лікаря на понеділок о десятій", MOVE_EVENT),
    ("mov-zsun", BOTH, "зсунь лікаря на одинадцяту", MOVE_EVENT),
    ("mov-task-perenesy", BOTH, "перенеси задачу подзвонити Вольфу на понеділок", MOVE_TASK),
    ("mov-task-vidklady", BOTH, "відклади задачу купити хліб на п'ятницю", MOVE_TASK),
    ("done-zrobyla", BOTH, "я купила хліб", DONE),
    ("done-hotovo", BOTH, "купити хліб — готово", DONE),
    ("done-vidmit", BOTH, "відміть купити хліб", DONE),
    ("done-poznach", BOTH, "познач виконаною подзвонити Вольфу", DONE),
    ("done-vykonala", BOTH, "виконала купити хліб", DONE),
    ("done-zakryi", BOTH, "подзвонила Вольфу, закрий задачу", DONE),
    ("done-zrobleno", BOTH, "подзвонити Вольфу вже зроблено", DONE),
    ("show-shcho", NONE, "що в мене сьогодні?", DAY_LIST),
    ("show-pokazhy", NONE, "покажи план на завтра", DAY_LIST),
    ("show-hlyan", NONE, "глянь, що в мене на тижні", DAY_LIST),
    ("show-rozkazhy", NONE, "розкажи, що в мене завтра", DAY_LIST),
    ("show-tasks", NONE, "покажи задачі", TASK_LIST),
    ("show-spysok", NONE, "що там у списку справ?", TASK_LIST),
    ("add-dodai", NONE, "додай задачу купити молоко", ADD),
    ("add-zapyshy", NONE, "запиши купити молоко на завтра", ADD),
    ("add-postav", NONE, "постав лікаря на п'ятницю о десятій", ADD),
    ("add-zaplanuy", NONE, "заплануй дзвінок нотаріусу в понеділок", ADD),
    ("add-treba", NONE, "треба купити молоко", ADD),
    ("add-nahadai", NONE, "нагадай мені купити молоко завтра", ADD),
    ("h-del-inf", BOTH, "видалити купити хліб", DELETE_TASK),
    ("h-del-ne-treba", BOTH, "купити хліб уже не треба, прибери", DELETE_TASK),
    ("h-del-ne-bude", BOTH, "лікаря не буде, викинь його з календаря", DELETE_EVENT),
    ("h-del-impf", BOTH, "видаляй задачу купити хліб", DELETE_TASK),
    ("h-del-polite", BOTH, "будь ласка, зітри мені лікаря", DELETE_EVENT),
    ("h-del-skasuvaty", BOTH, "скасувати лікаря", DELETE_EVENT),
    ("h-ren-inf", BOTH, "перейменувати купити хліб на купити батон", RENAME),
    ("h-ren-nazvy", BOTH, "назви лікаря стоматолог", RENAME),
    ("h-ren-khai", BOTH, "хай лікар називається стоматолог", RENAME),
    ("h-ren-dodaty", BOTH, "до лікаря ще допиши: взяти аналізи", RENAME),
    ("h-ren-zaminy", BOTH, "заміни в задачі купити хліб слово хліб на батон", RENAME),
    ("h-mov-inf", BOTH, "перенести лікаря на четвер о десятій", MOVE_EVENT),
    ("h-mov-polite", BOTH, "будь ласка, пересунь лікаря на завтра на дев'яту", MOVE_EVENT),
    ("h-mov-khai", BOTH, "хай лікар буде в п'ятницю о десятій", MOVE_EVENT),
    ("h-mov-zrob", BOTH, "зроби лікаря на четвер о десятій", MOVE_EVENT),
    ("h-mov-task-perekyn", BOTH, "перекинь купити хліб на п'ятницю", MOVE_TASK),
    ("h-done-impf", BOTH, "хліб я вже купила", DONE),
    ("h-done-mozhna", BOTH, "купити хліб можна відмітити", DONE),
    ("h-done-zrobleno2", BOTH, "з хлібом усе, зроблено", DONE),
    ("h-done-vykonano", BOTH, "подзвонити Вольфу виконано", DONE),
    ("h-show-a-shcho", NONE, "а що там у мене завтра?", DAY_LIST),
    ("h-show-chytay", NONE, "прочитай мені план на сьогодні", DAY_LIST),
    ("h-show-nahadai-plan", NONE, "нагадай, що в мене завтра", DAY_LIST),
    ("h-add-dodaty", NONE, "додати купити молоко", ADD),
    ("h-add-zanesy", NONE, "занеси в календар лікаря на п'ятницю о десятій", ADD),
    ("h-add-vpyshy", NONE, "впиши купити молоко", ADD),
    ("nb-note", NONE, "запиши до пані Шмідт, що в неї алергія", {"tool": "case_note"}),
    ("nb-move-note", NONE, "переклади нотатку про Шмідт до Мюллер", {"tool": "case_move"}),
    ("nb-recall", NONE, "нагадай про пана Коха", {"tool": "case_recall"}),
    ("nb-cannot", BOTH, "зроби лікаря щотижневим", {"tool": "cannot_do"}),
    ("nb-help", NONE, "що ти вмієш?", {"tool": "help"}),
    ("nb-silent", NONE, "пані Шмідт просила передзвонити", {"no_tool": True}),
]


class Calendar:
    def timezone(self) -> str:
        return ZONE


def _no_google() -> Credentials:
    raise RuntimeError("the spike signs in to no Google account")


def _recording(tool: Tool) -> Tool:
    def run(context: ToolContext, args: dict[str, Any]) -> ToolResult:
        said = json.dumps({"tool": tool.name, **args}, ensure_ascii=False)
        return ToolResult(Reply(said), said)

    return dataclasses.replace(tool, run=run)


def _system(calendar: Any, now: datetime, exchanges: list[tuple[str, str]], capabilities: str) -> str:
    system = assistant._tools_system(calendar, now)
    if capabilities:
        system = f"{system} {capabilities}"
    if not exchanges:
        return system
    lines = [HEADER]
    for n, (said, answered) in enumerate(exchanges):
        at = (now - timedelta(minutes=2 * (len(exchanges) - n))).astimezone(ZoneInfo(ZONE))
        lines += [f"[{at:%Y-%m-%d %H:%M}] Людина: «{said}»", f"[{at:%Y-%m-%d %H:%M}] Ти: «{answered}»"]
    return f"{system}\n\n" + "\n".join(lines)


def _right(got: str | None, expected: dict[str, Any]) -> bool:
    if expected.get("no_tool"):
        return got is None
    if got is None:
        return False
    call = json.loads(got)
    if call["tool"] != expected["tool"]:
        return False
    title = str(call.get("title", "")) + " " + " ".join(map(str, call.get("other_titles") or []))
    return "title" not in expected or expected["title"] in title.casefold()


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
    groups: dict[str, str] = (
        json.loads(Path(os.environ["GROUPS"]).read_text()) if os.environ.get("GROUPS") else {}
    )
    capabilities = os.environ.get("CAPABILITIES", "")
    print(f"GROUPS: {json.dumps(groups, ensure_ascii=False)}")
    print(f"CAPABILITIES: {capabilities!r}")
    declared = [
        _recording(
            dataclasses.replace(t, description=f"{t.description} {groups[t.name]}") if t.name in groups else t
        )
        for t in tools.TOOLS
    ]
    right = total = 0
    for name, exchanges, text, expected in CASES:
        if not ONLY.search(name):
            continue
        for run in range(1, RUNS + 1):
            deadline = datetime.now(UTC) + timedelta(seconds=30)
            context = ToolContext(session, text, now, deadline, InMemoryStore(), calendar, ai, config)
            found = ai.run_tools(
                "tools", _system(calendar, now, exchanges, capabilities), text, declared, context
            )
            got = found.text if found is not None else None
            ok = _right(got, expected)
            right, total = right + ok, total + 1
            print(f"{'PASS' if ok else 'FAIL'}  {name} #{run}: «{text}» -> {got}")
    print("SPIKE PASSED" if right == total else f"SPIKE FAILED: {right} of {total}")
    return 0 if right == total else 1


if __name__ == "__main__":
    sys.exit(main())
