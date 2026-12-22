"""Інструменти моделі розмови: свій `guide()` і списки `TOOLS` модулів (поки — «Працюю над», картка 15, Папки,
картка 16, і читання календаря й задач, картка 25).

Джерело: docs/architecture.md — 2.7 «Розмова» (таблиця інструментів, рядок `guide()`), «Спільні домовленості»
(«Інструмент для моделі»); docs/essence.md — E-16; основа — `help` у `src/mamamemory/tools.py` і `_shown` у
`src/mamamemory/lead.py` гілки `backup/before-rewrite-2026-12-17`. Опис `guide` — за карткою 13.

`offer_choice(of, ids[])` (картка 20; 2.7 рядок `offer_choice`, 4.7 крок 2; essence E-57, E-58; J-3 S5): поки лише
`of="documents"` — рядки-кнопки «Який показати?»; тексти рядків бере `folders/listing.py` за id; натиск на рядок —
хід `press` з дією `show` (`talk/turn.py`), без моделі. Опис — з `document_find` і `_found_reply` старого коду
(«Знайшла кілька. Який показати?», вибір натиском чи словами), українською.

`propose_changes(changes[])` (картка 26; 2.7 рядок `propose_changes`, «Речення інструкції, а не код», 4.2 кроки
3–4, 4.3 крок 1, 9.3 Є-14; essence E-28, E-30, E-32, E-70; J-5 крок 1a, J-6): поки операції `calendar_add` і
`task_add`; параметри — `CHANGE` старого `lead.py`, опис — з `OWN` (`propose_changes`) і `SYSTEM` старого `lead.py`
(«Подія — коли є час; без часу — задача», «до «так» нічого не записано… кажи «пропоную»», «рядки плану й питання
«Записати?» застосунок додасть сам»), доповнено за карткою 26. Сам нічого не пише: перевіряє, показує й зберігає
питання `gate/questions.py` (`propose`).
"""

from typing import Any

from mamamemory.base import texts
from mamamemory.folders import listing
from mamamemory.folders import tools as folder_tools
from mamamemory.gate import questions
from mamamemory.models.gemini import Ctx, Tool
from mamamemory.plans import tools as plans_tools
from mamamemory.talk.turn import guide_item
from mamamemory.work import tools as work_tools

NO_ARGS: dict[str, Any] = {"type": "object", "properties": {}}


def _shown(ctx: Ctx, item: dict[str, Any], title: str) -> dict[str, Any]:
    """Елемент іде в `items` ходу, а моделі — лише що людині показано (старий `_shown`)."""
    ctx.items.append(item)
    return {"shown_to_user": title}


def _guide(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    return _shown(ctx, guide_item(), "Що я вмію")


guide = Tool(
    "guide",
    "Розгорнути людині «Що я вмію» — що вміє застосунок. Для «що ти вмієш?», «як з тобою працювати?», «допоможи».",
    NO_ARGS,
    _guide,
)

DOCUMENTS = "documents"


def _choice(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    """Вибір з кількох (картка 20 — лише документи): елемент `choice` «Який показати?» з рядками `d:{id}`; тексти
    рядків — із самих матеріалів за id; менше двох чинних файлів — `{"error"}`, нічого не показано."""
    of = str(args.get("of") or "").strip()
    if of != DOCUMENTS:
        return {"error": f"of — лише {DOCUMENTS!r}"}
    ids = [str(value) for value in args.get("ids") or [] if str(value).strip()]
    rows = listing.choice_rows(ctx.account, ids, ctx.zone)
    if len(rows) < 2:
        return {"error": "менше двох файлів з такими id: один показуй document_show, id бери з folder_list"}
    text = texts.WHICH_DOCUMENT.text
    item = {
        "id": f"{ctx.turn}-{ctx.call}",
        "kind": "choice",
        "state": "live",
        "text": text,
        "rows": rows,
        "actions": [],
        "speech": text,
    }
    ctx.items.append(item)
    return {"shown_to_user": text, "offered": [str(row["id"]).removeprefix(listing.DOCUMENT_ROW) for row in rows]}


offer_choice = Tool(
    "offer_choice",
    'Дати людині вибрати, коли підходить кілька: of="documents" — рядки-кнопки «Який показати?» з файлами, ids — '
    "id файлів з folder_list (щонайменше два). Для «покажи документ …», «відкрий …», «де мій …?», коли під її слова "
    "пасує кілька файлів. Тексти рядків застосунок бере сам; натиск покаже документ без тебе; відповісти людина "
    "може й словами («другий», «той, що від 13-го») — тоді покажи його document_show.",
    {
        "type": "object",
        "properties": {
            "of": {"type": "string", "enum": [DOCUMENTS], "description": "що вибирати: documents — документи"},
            "ids": {"type": "array", "items": {"type": "string"}, "description": "id файлів з folder_list"},
        },
        "required": ["of", "ids"],
    },
    _choice,
)

OPS = (questions.CALENDAR_ADD, questions.TASK_ADD)
"""Операції `propose_changes`, поки лише додавання (картка 26; решта `OPS` старого `lead.py` — картка 26а)."""
CHANGE: dict[str, Any] = {
    "type": "object",
    "properties": {
        "op": {"type": "string", "enum": list(OPS)},
        "id": {"type": "string", "description": "id події чи задачі зі списку (для змін; для додавання не треба)"},
        "title": {"type": "string", "description": "назва — словами людини"},
        "start": {
            "type": "string",
            "description": "подія: місцевий час YYYY-MM-DDTHH:MM; день без години після другого питання — YYYY-MM-DD",
        },
        "end": {"type": "string", "description": "подія: місцевий час YYYY-MM-DDTHH:MM, якщо кінець названо"},
        "due": {"type": "string", "description": "задача: день YYYY-MM-DD, якщо названо"},
    },
    "required": ["op", "title"],
}
"""Параметри однієї зміни — `CHANGE` старого `lead.py`."""


def _propose(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    """Пропозицію перевіряє, показує й зберігає Згода (`gate/questions.py`, `propose`); моделі — її відповідь."""
    changes = args.get("changes")
    return questions.propose(ctx, list(changes) if isinstance(changes, list) else [])


propose_changes = Tool(
    "propose_changes",
    "Запропонувати людині нові події в календарі й задачі в списку задач; запишуться лише після її «так». "
    "Єдиний спосіб щось записати в календар чи список задач. Сам нічого не пише: застосунок покаже "
    "«Пропоную: … Записати?» з «Так» і «Ні». Для «додай …», «треба ще …», «нагадай …». Є день і година — подія calendar_add (start; end — лише якщо кінець названо, "
    "інакше застосунок поставить годину). День є, а години немає (чи лише «зранку», «ввечері») — години не "
    "вигадуй: раз спитай «О котрій годині «…»?»; години знову немає — calendar_add зі start лише днем "
    "YYYY-MM-DD, і застосунок спитає, чи записати в список задач. Дня немає — задача task_add (due — якщо "
    "названо день). Після кнопки «Задачу» — одразу task_add. «Нагадай …» — подія в календарі; не обіцяй, що "
    "застосунок нагадає сам. Кілька справ в одній фразі — усі одним викликом, одним списком changes. Година вже минула — застосунок поверне помилку, "
    "тоді спитай «На коли «…»?». До «так» нічого не записано: не кажи «записав» чи «додав», а «пропоную». Рядки "
    "й «Записати?» застосунок покаже сам; сам їх не повторюй.",
    {
        "type": "object",
        "properties": {"changes": {"type": "array", "items": CHANGE}},
        "required": ["changes"],
    },
    _propose,
)

OWN: list[Tool] = [guide, offer_choice, propose_changes]
TOOLS: list[Tool] = [*OWN, *plans_tools.TOOLS, *work_tools.TOOLS, *folder_tools.TOOLS]
"""Усі інструменти моделі розмови: свої й `TOOLS` модулів (картки модулів дописують сюди свої списки)."""
BY_NAME: dict[str, Tool] = {tool.name: tool for tool in TOOLS}
