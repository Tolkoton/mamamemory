"""Інструменти «працюю над» для моделі розмови: `work_note(text)` і `work_read()`.

Джерело: docs/architecture.md — 2.7 (таблиця інструментів: `work_note`, `work_read`), 2.9 «Працюю над»,
«Спільні домовленості» («Інструмент для моделі», «Хто що каже мамі», «Час»), 4.6 крок 2, 4.7 крок 3;
docs/essence.md — E-62, E-63, урок 28; основа описів — `journal_working_on` і `journal_ask` у
`src/mamamemory/tools.py` гілки `backup/before-rewrite-2026-12-17`, перекладено українською; текст «нічого» —
`NOTHING` у `src/mamamemory/cases/worklog.py` тієї ж гілки.

`work_note` пише одразу, без питання й без Google; до папок запис не прив'язується.
"""

from typing import Any

from mamamemory.base import clock, texts
from mamamemory.models.gemini import Ctx, Tool
from mamamemory.work import entries

NOTHING = "Поки нічого не записано про це."


def _note(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    text = str(args.get("text") or "").strip()
    if not text:
        return {"error": "немає тексту: що людина робить"}
    entry = entries.add(ctx.account, text, entries.entry_id(ctx.turn, ctx.call), ctx.now)
    shown = texts.WORK_SAVED.text.format(text=entry.text, when=clock.when(entry.at, ctx.zone))
    ctx.items.append(
        {"id": f"{ctx.turn}-{ctx.call}", "kind": "text", "state": "live", "text": shown, "actions": [], "speech": shown}
    )
    return {"shown_to_user": shown}


def _read(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    found = entries.recent(ctx.account)
    return {"entries": [{"when": clock.when(entry.at, ctx.zone), "text": entry.text} for entry in found]}


work_note = Tool(
    "work_note",
    "Записати в журнал роботи, над чим людина зараз працює, — одразу, без питання. Для «зараз працюю над звітом», "
    "«я зараз роблю …», «сиджу над …». Не нотатка в папку (folder_note) і не задача на потім. Застосунок сам "
    "покаже людині «Записав: …» з датою й часом; сам про записане не кажи.",
    {
        "type": "object",
        "properties": {"text": {"type": "string", "description": "над чим людина працює — її словами"}},
        "required": ["text"],
    },
    _note,
)

work_read = Tool(
    "work_read",
    "Що людина робила чи над чим працювала — з її журналу роботи: до 100 найновіших записів, найновіші спершу, "
    "кожен з датою й часом. Для «що я робила вчора?», «над чим я працювала?», «що я робила з договором?». "
    "Відповідай лише із цих записів, називаючи дату й час, не з календаря (calendar_list). Записів про це немає — "
    f"«{NOTHING}»",
    {"type": "object", "properties": {}},
    _read,
)

TOOLS: list[Tool] = [work_note, work_read]
