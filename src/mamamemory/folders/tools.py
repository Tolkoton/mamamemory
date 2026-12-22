"""Інструменти папок для моделі розмови: `folder_create(name)`, `folder_list()`, `folder_read(folder)`,
`folder_note(text, folder)`, `material_move(material, folder)`.

Джерело: docs/architecture.md — 2.7 (таблиця інструментів: `folder_create(name)` — питання «Створити папку «…»?»,
Папки → Згода; `folder_list`, `folder_read`, `folder_note`, `material_move`), 2.8, «Спільні домовленості»
(«Інструмент для моделі»: інструмент не створює папку — він повертає питання Згоди; опис українською з групою
синонімів; «Хто що каже мамі»), абзац під таблицею slice 3 (інструмент сам нічого не пише й Згоди не імпортує);
docs/essence.md — E-14, E-47, E-48, E-50, E-53, E-61; опис `folder_create` — з картки 16; описи решти — з
`case_list`, `case_read`, `case_note` у списку `OWN` старого `src/mamamemory/lead.py` і `case_move`,
`case_recall` старого `src/mamamemory/tools.py` (гілка `backup/before-rewrite-2026-12-17`), перекладено
українською, «справа» → «папка», імена в прикладах → «…» (картка 18).

`folder_create` нічого не пише; `gate` не імпортує: опис питання будує й зберігає Розмова через
`gate/questions.py`. `folder_note` і `material_move` пишуть одразу, у власну базу (`folders/notes.py`); те, що
сказано людині, — текст із `base/texts.py` елементом ходу `kind=text` (як `work_note`), моделі —
`{"shown_to_user": …}`. Нова назва папки в `folder_note` чи `material_move` — `{"question": {"material": id}}`
Розмові, і та будує питання (картка 18а; описи дописано за нею: нову назву застосунок спитає сам, на «У яку папку
покласти?» названу папку класти `material_move`). В описі `material_move` дописано, що так само розкладають щойно
внесений файл (картка 19; architecture 4.5 п. 4–5, 9.3 Є-9).

`documents_list()` і `document_show(material)` (картка 20; 2.7, 4.7 кроки 2–3; essence E-57, E-58, E-59) кладуть
картку чи документ у відповідь ходу (`folders/listing.py`), моделі — ті самі рядки з id чи що показано. Описи — з
`documents_list` і `case_show_material`, `document_find` старого `src/mamamemory/tools.py`, перекладено українською,
«справа» → «папка»; окремого пошуку немає — модель шукає файл у `folder_list` (2.7; «справу треба знайти в списку. Не
треба якусь окрему пам'ять» [власник, 2026-11-15]).

Картка 33 (architecture 2.7, «Інструмент для моделі»; essence E-14): в описі `folder_note` — «запиши до папки …, що …»
з прикладу `case_note` старого `src/mamamemory/tools.py` («справа» → «папка», ім'я → «…»), і речення про
двозначну фразу — `BOTH` в описі `case_note` там само (essence E-66), імена → «…».
"""

from typing import Any

from mamamemory.folders import listing, named, notes
from mamamemory.models.gemini import Ctx, Tool

CREATE = "folder_create"


def _create(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("name") or "").strip()
    if not name:
        return {"error": "немає назви папки"}
    if named(ctx.account, name) is not None:
        return {"error": f"папка «{name}» вже є"}
    return {"question": {"op": CREATE, "title": name}}


def _list(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    return listing.overview(ctx.account, ctx.zone)


def _read(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    folder = str(args.get("folder") or "").strip()
    if not folder:
        return {"error": "немає назви папки"}
    return listing.content(ctx.account, folder, ctx.zone, ctx.call_deadline())


def _note(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    text = str(args.get("text") or "").strip()
    folder = str(args.get("folder") or "").strip()
    if not folder:
        return {"error": "немає назви папки"}
    done = notes.add_note(ctx.account, text, folder, ctx.turn, ctx.call, now=ctx.now, deadline=ctx.call_deadline())
    return _shown(ctx, done)


def _move(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    material = str(args.get("material") or "").strip()
    folder = str(args.get("folder") or "").strip()
    if not material:
        return {"error": "немає id матеріалу: візьми його з folder_read чи folder_list"}
    if not folder:
        return {"error": "немає назви папки"}
    done = notes.move(ctx.account, material, folder, deadline=ctx.call_deadline())
    result = _shown(ctx, done)
    if "shown_to_user" in result:
        result["descriptions"] = done.get("descriptions") or {}
    return result


def _documents(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    """Картка «Папки й файли» — у відповідь ходу; моделі — ті самі рядки з id (урок 25)."""
    card = listing.files_card(ctx.account, ctx.zone, ctx.turn_deadline)
    ctx.items.append(card)
    rows = [{"id": row["id"], "text": row["text"]} for row in card.get("rows") or []]
    return {"shown_to_user": str(card["text"]), "rows": rows}


def _show(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    material = str(args.get("material") or "").strip()
    if not material:
        return {"error": "немає id файла: візьми його з folder_list"}
    shown = listing.document(ctx.account, material, ctx.zone)
    if shown is None:
        return {"error": "немає такого файла (нотатка чи невідомий id): візьми id файла з folder_list"}
    ctx.items.append(shown)
    return {"shown_to_user": str(shown["text"])}


def _shown(ctx: Ctx, done: dict[str, Any]) -> dict[str, Any]:
    """Текст для людини — елементом ходу `kind=text`; моделі — лише що показано (або `{"error"}` як є)."""
    if "shown" not in done:
        return done
    shown = str(done["shown"])
    ctx.items.append(
        {"id": f"{ctx.turn}-{ctx.call}", "kind": "text", "state": "live", "text": shown, "actions": [], "speech": shown}
    )
    return {"shown_to_user": shown}


FOLDER = {"type": "string", "description": "назва папки, як людина її назвала"}

folder_create = Tool(
    CREATE,
    "Запропонувати нову папку: застосунок сам спитає «Створити папку «…»?» і створить лише після «так». "
    "Для «зроби папку», «створи папку», «заведи папку».",
    {
        "type": "object",
        "properties": {"name": {"type": "string", "description": "назва нової папки"}},
        "required": ["name"],
    },
    _create,
)

folder_list = Tool(
    "folder_list",
    "Усі папки з описами, скільки в кожній нотаток, і всі файли (фото, документи) з id, коротким описом і датою; "
    "файли без папки — окремо. Для «які в мене папки?», «що де лежить?», «де аналіз …?», а також щоб знайти id "
    "файла для material_move.",
    {"type": "object", "properties": {}},
    _list,
)

folder_read = Tool(
    "folder_read",
    "Уся папка цілою: опис і всі нотатки й файли з id, датою і текстом. Для «що ми знаємо про …?», «що вже "
    "з'ясували по …?», «нагадай про …», «що в папці …?». Розповідай лише з того, що там лежить. Не те, що людина "
    "сама робила (work_read), і не її календар (calendar_list).",
    {
        "type": "object",
        "properties": {"folder": FOLDER},
        "required": ["folder"],
    },
    _read,
)

folder_note = Tool(
    "folder_note",
    "Записати нотатку в папку. Для «запиши в папку …: …», «запиши до папки …, що …», «запиши до …: …», "
    "«запам'ятай, що …», «занотуй у …», "
    "«додай у папку … що …». У наявну папку — одразу, без питання. Нову назву застосунок спитає сам («Створити "
    "папку «…»?»), нотатка тим часом збережена без папки; folder_create для цього не клич. Не задача на потім і "
    "не «працюю над» (work_note). Фраза і про людину, і про дію («… просила передзвонити», «… просив …») "
    "двозначна: не клич жодного інструмента, а перепитай одним коротким питанням. Застосунок сам покаже людині «Записав у папку «…».» чи питання; сам про це не "
    "кажи.",
    {
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "що записати — словами людини"},
            "folder": FOLDER,
        },
        "required": ["text", "folder"],
    },
    _note,
)

material_move = Tool(
    "material_move",
    "Перекласти вже збережену нотатку, фото чи документ в іншу папку або покласти в папку те, що лежить без "
    "папки. Для «переклади … до …», «перенеси … в …», «це не до …, а до …», «поклади це в іншу папку». Коли "
    "застосунок спитав «У яку папку покласти?» і людина назвала папку — поклади матеріал з того питання туди "
    "цим інструментом. Нову назву застосунок спитає сам («Створити папку «…»?»). id матеріалу бери з folder_read "
    "(нотатки й файли папки), folder_list (файли) чи з примітки застосунку. Нову нотатку пише folder_note. "
    "Так само розкладай щойно внесений файл: людина надіслала фото чи документ (id матеріалу — у її "
    "повідомленні) — поклади його цим інструментом у наявну папку, до якої він пасує, без питання; жодна не "
    "пасує — дай нову коротку назву цим самим інструментом (застосунок спитає «Створити папку «…»?», "
    "folder_create для цього не клич); не зрозуміло, куди, — спитай людину. "
    "Застосунок сам покаже людині «Переклав …» чи «Поклав у …»; сам про це не кажи.",
    {
        "type": "object",
        "properties": {
            "material": {"type": "string", "description": "id матеріалу з folder_read чи folder_list"},
            "folder": {"type": "string", "description": "назва папки, куди перекласти"},
        },
        "required": ["material", "folder"],
    },
    _move,
)

documents_list = Tool(
    "documents_list",
    "Показати людині картку «Папки й файли»: усі папки, у кожній її фото й документи, і файли без папки; натиск "
    "на рядок покаже документ. Для «які в мене файли?», «що в мене збережено?», «покажи всі документи», «які є "
    "папки і файли?». Застосунок сам покаже картку; сам рядків не перелічуй.",
    {"type": "object", "properties": {}},
    _documents,
)

document_show = Tool(
    "document_show",
    "Показати людині сам документ (фото чи PDF) прямо в розмові. Для «покажи документ …», «відкрий …», «покажи "
    "аналіз …», «де мій …?», «покажи мені сам документ». Окремого пошуку немає: знайди файл у folder_list за "
    "коротким описом, папкою й датою і передай його id. Підходить кілька — не вгадуй, а дай вибрати: "
    'offer_choice з of="documents". Застосунок сам покаже документ з назвою папки й датою; сам про це не кажи.',
    {
        "type": "object",
        "properties": {"material": {"type": "string", "description": "id файла з folder_list"}},
        "required": ["material"],
    },
    _show,
)

TOOLS: list[Tool] = [folder_list, folder_read, folder_note, folder_create, material_move, documents_list, document_show]
