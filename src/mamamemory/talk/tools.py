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

Картка 26а (2.7 рядки `propose_changes` і `offer_choice`, «Речення інструкції, а не код», «Інструмент для моделі»,
4.4 кроки 3–5; essence E-14 — групи слів дослівно, E-36–E-38, E-41–E-43; J-2 S9; «Всі, що в майбутньому показати.»
[власник, 2026-11-15]; «2б так» [власник, 2026-11-22]): решта операцій `OPS` старого `lead.py` і `task_to_event`;
опис доповнено з `SYSTEM` старого `lead.py` («id для змін і видалень бери лише зі списку»). `offer_choice` — ще й
`of="events"` і `of="tasks"`: рядки «Котрий «…»?» / «Котра «…»?» з перечитаного (`plans/cards.py`), дія «вибрати»
повертає вибір моделі (`talk/turn.py`, `pick`).

Картка 31 (architecture 2.7, 4.3 крок 4, 9.3 Є-16 закрито; essence E-46; «3 так» [власник, 2026-11-27]): в описі
`propose_changes` — «план тижня — одна пропозиція з усіма задачами»; слова й «лише на прохання, навіть якщо фраза
називає задачі» — з опису `plan_week` у `src/mamamemory/tools.py` гілки `backup/before-rewrite-2026-12-17`.

Картка 33 (architecture 2.7 — абзац про групи синонімів, «Інструмент для моделі», 9.3 Є-15; essence E-14): в описі
`propose_changes` групи слів стоять біля своїх операцій; «викресли», «закресли» — у групі «виконано» (Є-15:
питання «Позначити «…» виконаною?», задача лишається в Google). «допиши …» — нинішня назва й дописане в кінці — з
параметра `append` інструмента `rename` у `src/mamamemory/tools.py` гілки `backup/before-rewrite-2026-12-17`.
Речення «фраза і про людину, і про дію двозначна: не клич жодного інструмента» — `BOTH` в описі `tasks_add` того
ж файла (essence E-66: перепитати одним коротким питанням); «повторюваною, нагадування, колір, гості, опис, місце —
не клич жодної операції» — з опису `cannot_do` того ж файла (essence E-45; що сказати — речення інструкції).

`offer_menu()` (картка 32; architecture 2.7 рядок `offer_menu`, 2.12, 9.3 Є-18 — лише коли модель не зрозуміла;
essence E-67; J-6 S2 — ввічлива фраза без справи → коротка відповідь без меню, «Відкрите» — скарги про застосунок
без меню; «J-6 так» [власник, 2026-11-27]): без параметрів; кладе елемент `menu:ХІД` з «Додати» «Показати» «Ні»
(`talk/turn.py`, `menu_item`), моделі — лише що показано. Опис — за карткою 32; «у фразі немає дії, лише ім'я чи
день» і «не перепитуй своїми словами» — J-6 крок 1, AC-1 (фраза з ім'ям і днем без дії) (меню замінює перепитування «Не зрозуміла. Скажіть «що
ти вмієш?»…») і essence E-67 («Статус»: на викладеній ревізії модель перепитує своїми словами).

Картка 36б (architecture 2.7 — рядок `propose_changes` і речення «Список задач за назвою»; «Так, додай цю таску. Це
ж вроді базовий функціонал Tasks.» [власник, 2026-12-24]): у `CHANGE` — `list` (лише `task_add`) з групою слів; в
описі `propose_changes` — речення 2.7 і «видалити чи перейменувати список і перенести задачу в інший — не можна».

Картка 36д (architecture 2.6 «Порожній список», 2.7 — рядок `propose_changes` і речення «Список задач за назвою»;
«Але краще зробити просто пустий список, якщо можливо.» [власник, 2026-12-26]): у `CHANGE` — `op` `list_add` (`OPS`),
`title` — у `list_add` назва списку, `list` — новий лише тоді, коли людина каже, що в нього покласти; в описі
`propose_changes` — створення порожнього списку; видалити список — і далі не можна (до картки 36е).

Картка 36е (architecture 2.6 «Видалити список», 2.7 — рядок `propose_changes` і речення «Список задач за назвою»,
3.2 рядок `list_delete`; «Ну і функціонал витрати список не присутній.» [власник, 2026-12-26]): у `CHANGE` — `op`
`list_delete` (`OPS`), `title` — у `list_delete` назва списку точно з `lists`; в описі `propose_changes` — видалити
список (`list_delete` з `title`, без `id`); перейменувати список і перенести задачу в інший — і далі не можна.
"""

from typing import Any

from mamamemory.base import errors, texts
from mamamemory.folders import listing
from mamamemory.folders import tools as folder_tools
from mamamemory.gate import questions
from mamamemory.models.gemini import Ctx, Tool
from mamamemory.plans import cards
from mamamemory.plans import tools as plans_tools
from mamamemory.talk.turn import guide_item, menu_item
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
EVENTS = "events"
TASKS = "tasks"
CHOICES = (DOCUMENTS, EVENTS, TASKS)


def _choice(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    """Вибір з кількох: документи (картка 20) — елемент `choice` «Який показати?» з рядками `d:{id}`, тексти рядків —
    із самих матеріалів за id; однакові події чи задачі (картка 26а) — «Котрий «X»?» / «Котра «X»?» з рядками
    `events:ІД` / `tasks:ІД` з перечитаного в Google (`cards.choice_rows`; події — лише майбутні), дія «вибрати»;
    401 — `SignInAgain("змінити")`. Менше двох чинних рядків — `{"error"}`, нічого не показано."""
    of = str(args.get("of") or "").strip()
    if of not in CHOICES:
        return {"error": f"of — лише {', '.join(CHOICES)}"}
    ids = [str(value) for value in args.get("ids") or [] if str(value).strip()]
    if of == DOCUMENTS:
        rows = listing.choice_rows(ctx.account, ids, ctx.zone)
        if len(rows) < 2:
            return {"error": "менше двох файлів з такими id: один показуй document_show, id бери з folder_list"}
        text = texts.WHICH_DOCUMENT.text
    else:
        try:
            rows = cards.choice_rows(ctx.account, of, ids, ctx.zone, cards.monotonic_deadline(ctx.turn_deadline))
        except errors.SignInAgain as error:
            raise errors.SignInAgain(questions.SIGN_IN_CHANGE) from error
        except errors.GoogleFailed:
            return {"error": "календар чи список задач не відповів"}
        if len(rows) < 2:
            return {
                "error": "менше двох чинних (майбутніх) записів з такими id: один пропонуй propose_changes з його id"
            }
        title = str(rows[0]["text"]).rsplit(" — ", 1)[0]
        which = texts.WHICH_EVENT if of == EVENTS else texts.WHICH_TASK
        text = which.text.format(title=title)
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
    if of == DOCUMENTS:
        offered = [str(row["id"]).removeprefix(listing.DOCUMENT_ROW) for row in rows]
        return {"shown_to_user": text, "offered": offered}
    prefix = cards.EVENT_ROW if of == EVENTS else cards.TASK_ROW
    offered_rows = [{"id": str(row["id"]).removeprefix(prefix), "text": row["text"]} for row in rows]
    return {"shown_to_user": text, "rows": offered_rows}


offer_choice = Tool(
    "offer_choice",
    'Дати людині вибрати, коли підходить кілька: of="documents" — рядки-кнопки «Який показати?» з файлами, ids — '
    "id файлів з folder_list (щонайменше два). Для «покажи документ …», «відкрий …», «де мій …?», коли під її слова "
    "пасує кілька файлів. Тексти рядків застосунок бере сам; натиск покаже документ без тебе; відповісти людина "
    "може й словами («другий», «той, що від 13-го») — тоді покажи його document_show. "
    'of="events" чи of="tasks" — кілька однакових подій (id з calendar_list від сьогодні на 365 днів) чи задач (id '
    "з tasks_list), коли треба змінити, перенести, видалити чи позначити виконаною одну з них: застосунок покаже "
    "всі майбутні рядками-кнопками «Котрий «…»?» / «Котра «…»?». Вибір натиском прийде тобі текстом «Вибрано: …, id "
    "…» — тоді propose_changes з цим id; відповісти людина може й словами («та, що в четвер»).",
    {
        "type": "object",
        "properties": {
            "of": {
                "type": "string",
                "enum": list(CHOICES),
                "description": "що вибирати: documents — документи, events — події, tasks — задачі",
            },
            "ids": {
                "type": "array",
                "items": {"type": "string"},
                "description": "id файлів з folder_list, подій з calendar_list чи задач з tasks_list",
            },
        },
        "required": ["of", "ids"],
    },
    _choice,
)

OPS = questions.OPS
"""Операції `propose_changes` — `OPS` старого `lead.py`, нова `task_to_event` (картка 26а), `list_add` (картка 36д) і
`list_delete` (картка 36е; architecture 2.7)."""
CHANGE: dict[str, Any] = {
    "type": "object",
    "properties": {
        "op": {"type": "string", "enum": list(OPS)},
        "id": {
            "type": "string",
            "description": "id події чи задачі лише зі щойно прочитаного calendar_list чи tasks_list (для змін, "
            "видалень і «виконано»; для додавання не треба); не знайшов у списку — без id, лише title",
        },
        "title": {
            "type": "string",
            "description": "назва — словами людини; у calendar_update і task_update — нова назва, якщо її змінюють, "
            "інакше нинішня; у list_add — назва списку, як сказала людина; у list_delete — назва списку точно з "
            "lists",
        },
        "start": {
            "type": "string",
            "description": "подія (calendar_add, calendar_update, task_to_event): місцевий час YYYY-MM-DDTHH:MM; у "
            "calendar_add день без години після другого питання — YYYY-MM-DD",
        },
        "end": {
            "type": "string",
            "description": "подія: місцевий час YYYY-MM-DDTHH:MM, якщо кінець названо (перенесена без end зберігає "
            "тривалість)",
        },
        "due": {"type": "string", "description": "задача (task_add, task_update): день YYYY-MM-DD, якщо названо"},
        "list": {
            "type": "string",
            "description": "лише task_add: назва списку задач у Google Tasks. Наявний список («додай у «…» …», «додай "
            "у список «…» …») — точно як у lists з tasks_list; новий — як сказала людина, лише коли вона просить "
            "створити список («створи список …», «зроби список …», «заведи список …») і каже, що в нього покласти; "
            "нічого не називає — не task_add, а list_add. «Список задач» і покупки без назви списку — без list",
        },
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
    "Запропонувати людині нові події в календарі й задачі в списку задач, а також змінити, перенести, видалити чи "
    "позначити виконаним наявне; запишеться лише після її «так». "
    "Єдиний спосіб щось записати, змінити чи видалити в календарі чи списку задач. Сам нічого не пише: застосунок "
    "покаже питання з «Так» і «Ні». Для «додай …», «треба ще …», «нагадай …». Фраза і про людину, і про дію "
    "(«… просила передзвонити», «… просив …») двозначна: не клич жодного інструмента, а перепитай одним коротким "
    "питанням. Є день і година — подія calendar_add "
    "(start; end — лише якщо кінець названо, "
    "інакше застосунок поставить годину). День є, а години немає (чи лише «зранку», «ввечері») — години не "
    "вигадуй: раз спитай «О котрій годині «…»?»; години знову немає — calendar_add зі start лише днем "
    "YYYY-MM-DD, і застосунок спитає, чи записати в список задач. Дня немає — задача task_add (due — якщо "
    "названо день). Після кнопки «Задачу» — одразу task_add. Список задач за назвою: людина просить створити "
    "список («створи список …», «зроби список …», «заведи список …») і каже, що в нього покласти, — task_add з "
    "list на кожну задачу, назва — як сказала людина, а створить його застосунок після «Так»; нічого в нього не "
    "називає — list_add з title — назвою списку, як сказала людина: порожній список, задачі з назвою списку не "
    "вигадуй; назвала список, який є серед lists з tasks_list («додай у "
    "«…» …»), — list точно тією назвою з lists (спершу прочитай назви tasks_list); інакше — без list, у список "
    "задач, як досі (покупки теж); не певен, котрий список, — спитай. Видалити список («видали / витри / зітри / "
    "прибери список …») — list_delete з title точно тією назвою з lists, без id (спершу прочитай назви "
    "tasks_list); такого в lists немає чи це сам список задач — однаково list_delete з title, як сказала людина: "
    "застосунок сам скаже «Не знайшов …», а про список задач відповість помилкою — тоді скажи своїми словами, що "
    "його видалити не можна; інакше застосунок сам спитає «Видалити список «…»?» з числом задач у ньому. Перейменувати список і "
    "перенести задачу в інший — не можна: не клич жодної операції. «Нагадай …» — подія в календарі; не обіцяй, що "
    "застосунок нагадає сам. Кілька справ в одній фразі — усі одним викликом, одним списком changes. "
    "Наявне — за групами слів. Видалити — calendar_delete (id) подію, task_delete (id) задачу: видали, витри, "
    "зітри, прибери, викинь, забери, скасуй. Змінити назву — calendar_update (id, нова title) подію, task_update "
    "(id, нова title) задачу: зміни, перейменуй, відредагуй, виправ, поправ, допиши, додай до назви («допиши …» — "
    "нова title: нинішня назва і дописане в кінці). Перенести — calendar_update (id; новий start, end) подію, "
    "task_update (id; новий due) задачу: перенеси, пересунь, перестав, посунь, зсунь. Виконано — task_complete "
    "(id) задачу: я зробила, готово, відміть, познач, викресли, закресли; «викресли» і «закресли» — це виконано, "
    "не видалення: застосунок спитає «Позначити «…» виконаною?», задача лишиться серед виконаних. Зробити "
    "наявну подію чи задачу повторюваною, дати їй нагадування, колір, гостей, опис чи місце не можна: тоді не клич "
    "жодної операції — це не нова задача, а те, чого ти ще не вмієш. task_to_event "
    "(id, start, end — якщо названо) — поставити задачу в календар на годину. id — лише зі щойно прочитаного: "
    "calendar_list від сьогодні на 365 днів, tasks_list; не знайшов — дай операцію з title без id, застосунок "
    "сам скаже «Не знайшов …» (not_found у відповіді — уже сказано, сам цього не повторюй); кілька однакових — "
    "спершу offer_choice. Кілька видалень чи «виконано» — усі одним "
    "викликом: застосунок спитає про кожне окремо. "
    "Година вже минула — застосунок поверне помилку, "
    "тоді спитай «На коли «…»?». До «так» нічого не записано: не кажи «записав», «додав», «видалив», а "
    "«пропоную». Рядки й питання застосунок покаже сам; сам їх не повторюй. "
    "«Сплануй тиждень», «сплануй мені тиждень», «давай планувати» (лише на прохання, навіть якщо ця фраза називає "
    "задачі): план тижня — одна пропозиція з усіма задачами, кожна — task_to_event з її id і start у вільний час "
    "7 днів від сьогодні в межах дня; без названого кінця — 60 хвилин.",
    {
        "type": "object",
        "properties": {"changes": {"type": "array", "items": CHANGE}},
        "required": ["changes"],
    },
    _propose,
)


def _menu(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    """Меню «Додати / Показати» цього ходу (картка 32): елемент `menu:ХІД`; натиск — хід `press` (`talk/turn.py`)."""
    return _shown(ctx, menu_item(ctx.turn), "меню: Додати / Показати")


offer_menu = Tool(
    "offer_menu",
    "Показати людині меню: застосунок сам спитає «Не зрозумів, що зробити. Що треба?» з кнопками «Додати» і "
    "«Показати», а вибір прийде тобі разом з її першою фразою. Кликати, лише коли не зрозумів, що людина хоче — "
    "додати чи показати (у фразі немає дії, лише назва, ім'я чи день): тоді клич одразу, нічого не читаючи й не "
    "перепитуючи своїми словами; питання й кнопки застосунок покаже сам; сам їх не повторюй. На "
    "«привіт», «дякую» і скарги відповідай своїми словами, без меню.",
    NO_ARGS,
    _menu,
)

OWN: list[Tool] = [guide, offer_choice, propose_changes, offer_menu]
TOOLS: list[Tool] = [*OWN, *plans_tools.TOOLS, *work_tools.TOOLS, *folder_tools.TOOLS]
"""Усі інструменти моделі розмови: свої й `TOOLS` модулів (картки модулів дописують сюди свої списки)."""
BY_NAME: dict[str, Tool] = {tool.name: tool for tool in TOOLS}
