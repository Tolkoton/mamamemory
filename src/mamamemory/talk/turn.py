"""Хід з id від телефона: перший запит виконує, повтор з тим самим id віддає збережену відповідь; два ходи однієї
розмови водночас не йдуть; відкриття розмови — хід `open` без моделі й без Google.

Джерело: docs/architecture.md — «Спільні домовленості» («Хід і відповідь», «Журнал», «Час»), 2.7 «Розмова —
`talk`», 3.1 (`settings/guide_shown`), 3.2 (таблиця нових колекцій, «Мертвий хід», абзац про зміст ходів), 4.1
(крок 3), 4.9 (пункт 1); docs/essence.md — E-16, урок 2 (два ходи водночас), урок 26 (повтор того самого id);
«3 не зберігати контекст» [власник, 2026-11-19] — одна розмова на одне відкриття; «А» [власник, 2026-12-04] — id
ходу від телефона. Хід `press` (картка 16) — 2.6, 2.7 (натиск — теж хід), 3.2 (`kind` ходу `press`). Хід `say`
перед моделлю питає Згоду (картка 17) — 2.7 («перед моделлю дивиться, чи фраза — точне слово згоди чи відмови під
живим питанням»). Хід `open` показує питання про папку для внесеного (картка 18а) — 4.1 (крок 3), 3.2 (абзац
«Питання про папку для внесеного», `talks.live`), 9.3 Є-22; docs/essence.md — E-52; число — `_waiting` у
`src/mamamemory/assistant.py` гілки `backup/before-rewrite-2026-12-17`; `press` приймає й id `m:…`. Хід `file`
(картка 19) — 2.7 (хід — і файл), 2.8, 3.1 (id файла = id ходу), 3.2 (`kind` ходу `file`), 4.5 кроки 2–4.
Натиск `show` на рядку `d:{id}` — документ без моделі, і `card` — чинний стан елемента за id для `GET /api/card`
(картка 20) — 2.7 («натиск на документ показує його без моделі»), 2.11 (`GET /api/card`), «Спільні домовленості»
(«Хід і відповідь»), 4.7 кроки 2–3; docs/essence.md — E-57, E-59. Пояс календаря в `talks/{talk}.zone` на ході
`say` (картка 23) — 3.2 (поле `zone`: «читається на першому сказаному ході розмови»), 2.5; docs/essence.md — урок 29.
`card` для `plans:…` і `tasks:…` будує картку планів наново з Google (картка 25) — 2.11 (`GET /api/card`), 2.5.
Натиск «вибрати» на рядку `events:ІД` / `tasks:ІД` (`pick`, картка 26а) — 2.7 (`offer_choice`: натиск на подію чи
задачу повертає вибір моделі), «Хід і відповідь»; хід `press`, модель кличе `talk/loop.py`. Натиск ✓ ✗ у рядку
задачі (`done` / `delete`, картка 28б) — без моделі: перечитати задачу й питання Згоди (`_mark`) — 2.6, 3.2 (таблиця
станів: натиск ✓ ✗ — `replaced`), 4.4 кроки 1–2 і 6, 4.8 п. 3, 4.9 п. 3; docs/essence.md — E-06, E-27, E-40, уроки
22, 23; docs/journeys/J-2-zminyty-chy-vydalyty.md S2. Натиск кнопки меню «Додати / Показати» (`menu`, картка 32) —
2.7 (`offer_menu`, `offer_choice`), 2.12 (меню), 3.2 (`talks/{talk}/turns/{turn}`); docs/essence.md — E-67;
docs/journeys/J-6-ne-zrozumila-meniu.md S3–S7, 3b (`replaced`), 4b; «J-6 так» [власник, 2026-11-27]: підменю й
«Ні» — без моделі, вибір дії — модель з першою фразою, як `pick`. Список задач за назвою (картка 36а) — 2.5, 3.2
(«Списки задач у питанні й на картці»: id рядка — посилання `<id списку>.<id задачі>`, кожна частина перевіряється
як id, `check_ref`; картка `tasks:{хід}:{id списку}`), 4.4 кроки 1–2 і 6; «Так, додай цю таску. Це ж вроді базовий
функціонал Tasks. Так,» [власник, 2026-12-24]. Причина збою моделі чи часу (`reason`) у записі ходу й рядку `turn`
(картка 36к) — «Журнал», 3.2 (поле `reason`), 4.9 п. 4; «Так, тут щось заглючило.» [власник, 2026-12-30].

Не робить: моделі розмови сам не кличе (її хід дає `talk/loop.py`; картка файлів лише дописує опис файлу без нього);
у Google ходить лише читати — по пояс календаря (`plans/read.py`, хід `say`), по картку планів (`card`) і по задачу натиску ✓ ✗ (`_mark`); `lead/…` не
читає й не пише.
"""

import re
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

from mamamemory.base import clock, config, errors, log, texts
from mamamemory.folders import intake, listing
from mamamemory.gate import apply, consent, questions
from mamamemory.plans import cards, read
from mamamemory.store.account import Account, Material

TALKS = "talks"
TURNS = "turns"
GUIDE_SHOWN = "settings/guide_shown"
ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
DEAD_AFTER_EXTRA_S = 5
"""`busy` і `running`, старші за `REQUEST_TIMEOUT_S` + 5 с, — мертвий хід (3.2)."""

RUNNING = "running"
DONE = "done"
FAILED = "failed"

Work = Callable[[dict[str, Any]], dict[str, Any]]
"""Складає відповідь ходу `{items, live}`; у переданий запис ходу кладе `contents`, `calls`, `tools`."""


class BadId(ValueError):
    """Id розмови чи ходу не `[A-Za-z0-9_-]{1,64}`."""


class Busy(Exception):
    """Іде інший хід цієї розмови, молодший за `REQUEST_TIMEOUT_S` + 5 с: «ще записую» — HTTP 409 і
    `{"busy": true}`."""


def check_id(value: str | None, what: str) -> str:
    if value is None or ID.fullmatch(value) is None:
        raise BadId(what)
    return value


def check_ref(value: str | None, what: str) -> str:
    """Id задачі чи посилання `<id списку>.<id задачі>` (картка 36а; architecture 3.2): без «.» — як `check_id`; з
    «.» — рівно дві частини, кожна за `ID`; інакше `BadId`."""
    if value is None or read.REF not in value:
        return check_id(value, what)
    parts = value.split(read.REF)
    if len(parts) != 2 or any(ID.fullmatch(part) is None for part in parts):
        raise BadId(what)
    return value


def run_turn(account: Account, talk: str, turn: str, kind: str, work: Work) -> dict[str, Any]:
    """Хід `talks/{talk}/turns/{turn}`: `done` → збережена `response` без нового виконання; інакше — позначка
    зайнятості транзакцією на `talks/{talk}`, `work`, збереження відповіді й зняття позначки. Збій — хід `failed`
    з видом помилки, позначку знято, помилка йде вгору."""
    check_id(talk, "talk")
    check_id(turn, "turn")
    settings = config.load()
    talk_path = f"{TALKS}/{talk}"
    turn_path = f"{talk_path}/{TURNS}/{turn}"
    base = {"account": account.sub, "talk": talk, "turn": turn, "kind": kind}

    stored = account.get(turn_path)
    if stored is not None and stored.get("state") == DONE:
        return _replay(base, stored)

    started = time.monotonic()
    now = datetime.now(UTC)
    at = now.isoformat()
    dead_after = timedelta(seconds=settings.request_timeout_s + DEAD_AFTER_EXTRA_S)
    expire_at = now + timedelta(days=config.TALK_KEEP_DAYS)
    refused: list[bool] = []

    def take(current: dict[str, Any] | None) -> dict[str, Any] | None:
        refused.clear()
        if current is None:
            current = {"opened_at": at, "live": None, "busy": None, "notes": []}
        busy = current.get("busy")
        if isinstance(busy, dict) and _young(busy.get("at"), now, dead_after):
            refused.append(True)
            return None
        return {**current, "busy": {"turn": turn, "at": at}, "expire_at": expire_at}

    account.change(talk_path, take)
    if refused:
        log.event("turn", **base, revision=settings.revision, busy=True)
        raise Busy(talk)

    # Попередній запит цього ходу міг закінчитись між першим читанням і позначкою: тоді він уже `done`.
    stored = account.get(turn_path)
    if stored is not None and stored.get("state") == DONE:
        _release(account, talk_path, turn, at)
        return _replay(base, stored)

    record: dict[str, Any] = {
        "kind": kind,
        "state": RUNNING,
        "at": at,
        "contents": [],
        "response": None,
        "calls": [],
        "tools": [],
        "seconds": None,
        "error": None,
        "reason": None,
        "revision": settings.revision,
        "expire_at": expire_at,
    }
    account.set(turn_path, record)
    try:
        response = work(record)
    except Exception as error:
        seconds = round(time.monotonic() - started, 3)
        reason = _reason(error)
        account.set(
            turn_path,
            {**record, "state": FAILED, "seconds": seconds, "error": type(error).__name__, "reason": reason},
        )
        _release(account, talk_path, turn, at)
        log.event(
            "turn",
            **base,
            revision=settings.revision,
            seconds=seconds,
            calls=record["calls"],
            tools=record["tools"],
            items=[],
            error=type(error).__name__,
            reason=reason,
        )
        raise
    seconds = round(time.monotonic() - started, 3)
    # спершу `done`, тоді зняти позначку: хто візьме позначку після, побачить збережену відповідь
    account.set(turn_path, {**record, "state": DONE, "response": response, "seconds": seconds})
    _release(account, talk_path, turn, at)
    log.event(
        "turn",
        **base,
        revision=settings.revision,
        seconds=seconds,
        calls=record["calls"],
        tools=record["tools"],
        items=_kinds(response),
        error=None,
        reason=None,
    )
    return response


def _reason(error: Exception) -> str | None:
    """Причина збою для запису ходу й рядка `turn` (3.2, «Журнал», картка 36к): для `ModelFailed` і `TooSlow` —
    їхній текст, який складає сам код (`models/gemini.py`, `talk/loop.py`, `voice/speak.py`), без змісту ходу;
    для інших помилок — None."""
    return str(error) if isinstance(error, errors.ModelFailed | errors.TooSlow) else None


def open_talk(account: Account, talk: str, turn: str) -> dict[str, Any]:
    """Хід `open`: уперше — підказка (і запис `settings/guide_shown`); після неї — найновіше за `created`
    питання про папку для внесеного (`m:…`, живе питання розмови), а якщо таких більше — у його тексті новим рядком
    «Ще N питань чекають.» (N — решта); моделі — примітка з id матеріалу. Без моделі й без Google."""

    def work(record: dict[str, Any]) -> dict[str, Any]:
        items: list[dict[str, Any]] = []
        if account.get(GUIDE_SHOWN) is None:
            items.append(guide_item())
            account.set(GUIDE_SHOWN, {"shown": clock.utc_now()})
        live = None
        pending = questions.waiting(account)
        asked = questions.ask_material(account, talk, pending[0].material_id) if pending else None
        if asked is not None and asked.get("state") == "live":
            rest = len(pending) - 1
            text = str(asked["text"]) + (f"\n{waiting_text(rest)}" if rest else "")
            items.append({**asked, "text": text, "speech": text})
            live = str(asked["id"])
            note = questions.NOTE_MATERIAL.format(text=asked["text"], material=pending[0].material_id)
            questions.remind(account, talk, note)
        return {"items": items, "live": live}

    return run_turn(account, talk, turn, "open", work)


def waiting_text(n: int) -> str:
    """«Ще N питань чекають.» з формою числа (старий `_waiting`)."""
    if n % 10 == 1 and n % 100 != 11:
        return texts.WAITING_ONE.text.format(n=n)
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return texts.WAITING_FEW.text.format(n=n)
    return texts.WAITING_MANY.text.format(n=n)


def press(
    account: Account, talk: str, turn: str, item: str, action: str, *, deadline: float, step: int | None = None
) -> dict[str, Any]:
    """Хід `press` (`{talk, turn, item, action}`, картка 16): натиск кнопки питання — до Згоди
    (`gate/consent.py`), без моделі; ✓ ✗ у рядку задачі — `_mark` (картка 28б); повтор з тим самим id ходу —
    збережена відповідь. `deadline` — момент `time.monotonic()`, дедлайн ходу (читання Google на ✓ ✗). `step` —
    крок намальованого питання (картка 36и) — лише до `consent.press`."""
    if item.startswith(listing.DOCUMENT_ROW):
        return _show(account, talk, turn, item.removeprefix(listing.DOCUMENT_ROW), action)
    if action in MARKS:
        return _mark(account, talk, turn, item, action, deadline)
    check_id(item.removeprefix(questions.MATERIAL), "item")
    check_id(action, "action")

    def work(record: dict[str, Any]) -> dict[str, Any]:
        return consent.press(account, talk, item, action, turn, step)

    return run_turn(account, talk, turn, "press", work)


MARKS = {cards.DONE: questions.TASK_COMPLETE, cards.DELETE: questions.TASK_DELETE}
"""Дія рядка задачі (✓ `done`, ✗ `delete`, `plans/cards.actions`) → операція питання Згоди (картка 28б)."""


def _mark(account: Account, talk: str, turn: str, task_id: str, action: str, deadline: float) -> dict[str, Any]:
    """Натиск ✓ чи ✗ у рядку «Задачі в списку» (картка 28б; architecture 2.6, 4.4 кроки 1–2 і 6, 4.8 п. 3, 4.9
    п. 3): без моделі задача перечитується з Google (`read_task`), і Згода тим самим конструктором, що й для слів,
    будує питання з однією операцією `task_complete` (✓) чи `task_delete` (✗) — воно стає `talks.live`, а живе
    питання розмови — `replaced` з приміткою моделі. Задачі вже немає (404, 410, `deleted`) — «Вже немає «…».» з
    текстом цього рядка зі збережених відповідей розмови (рядка там немає — `NotHere`); уже виконана — «Вже виконано
    «…».»; питання тоді не будується, а живе питання так само `replaced`. Питання про папку `m:…` натиск не гасить.
    401 — `SignInAgain("змінити")`. Рядок задачі названого списку — посилання `<id списку>.<id задачі>` (картка
    36а): задача перечитується за ним, і питання стоїть на ньому."""
    check_ref(task_id, "item")

    def work(record: dict[str, Any]) -> dict[str, Any]:
        try:
            found = read.read_task(account, task_id, deadline)
        except errors.SignInAgain as error:
            raise errors.SignInAgain(questions.SIGN_IN_CHANGE) from error
        if found is None or found.get("deleted"):
            row = _shown_row(account, talk, task_id)
            if row is None:
                raise consent.NotHere(task_id)
            return _not_asked(account, talk, turn, texts.ALREADY_GONE.text.format(title=row))
        task = read.task_of(found, read.split_ref(task_id)[0])
        if found.get("status") == "completed":
            return _not_asked(account, talk, turn, texts.ALREADY_DONE.text.format(title=task.title))
        asked = questions.ask_task(account, talk, turn, MARKS[action], task, _zone(account, talk))
        return {"items": [asked], "live": asked["id"]}

    return run_turn(account, talk, turn, "press", work)


def _not_asked(account: Account, talk: str, turn: str, text: str) -> dict[str, Any]:
    """✓ ✗ без питання («Вже немає…», «Вже виконано…»): живе питання-документ розмови — `replaced` (3.2, 4.8 п. 3),
    питання про папку `m:…` лишається; відповідь — елемент `text` з id ходу."""
    live = consent.live_question(account, talk)
    if live is not None:
        questions.end(account, live, questions.REPLACED, questions.NOTE_NOT_YES)
    shown = {"id": turn, "kind": "text", "state": "live", "text": text, "actions": [], "speech": text}
    return {"items": [shown], "live": (account.get(f"{TALKS}/{talk}") or {}).get("live")}


def _shown_row(account: Account, talk: str, row_id: str) -> str | None:
    """Текст рядка `row_id` з найновішої збереженої відповіді ходу цієї розмови, де він є (`response.items[].rows`);
    None — у розмові такого рядка не показано."""
    turns = sorted(account.list(f"{TALKS}/{talk}/{TURNS}"), key=lambda one: str(one[1].get("at") or ""), reverse=True)
    for _, stored in turns:
        for shown in (stored.get("response") or {}).get("items") or []:
            for row in (shown.get("rows") or []) if isinstance(shown, dict) else []:
                if isinstance(row, dict) and row.get("id") == row_id:
                    return str(row.get("text") or "")
    return None


def is_pick(item: str) -> bool:
    """Рядок вибору з кількох однакових подій чи задач (`events:ІД` / `tasks:ІД`, картка 26а)."""
    return item.startswith((cards.EVENT_ROW, cards.TASK_ROW))


PICKED = "Вибрано: {row}, id {id}."
"""Текст застосунку моделі на натиск «вибрати» (картка 26а; architecture 2.7 `offer_choice`: «натиск на подію чи
задачу повертає вибір моделі»)."""


def pick(
    account: Account,
    talk: str,
    turn: str,
    item: str,
    action: str,
    model: Callable[[dict[str, Any], str], dict[str, Any]],
    *,
    deadline: float,
) -> dict[str, Any]:
    """Натиск «вибрати» на рядку `events:ІД` / `tasks:ІД` (картка 26а): хід `press`, що кличе модель, як `say`, з
    текстом «Вибрано: <рядок>, id <ІД>.»; рядок — з перечитаного (`cards.choice_text`), 401 —
    `SignInAgain("змінити")`. Інша дія — `NotYet`; запису немає, скасований чи минув — `NotHere`."""
    of = "events" if item.startswith(cards.EVENT_ROW) else "tasks"
    record_id = item.removeprefix(cards.EVENT_ROW if of == "events" else cards.TASK_ROW)
    if of == "events":
        check_id(record_id, "item")
    else:
        check_ref(record_id, "item")
    check_id(action, "action")
    if action != cards.PICK:
        raise consent.NotYet(action)

    def work(record: dict[str, Any]) -> dict[str, Any]:
        try:
            row = cards.choice_text(account, of, record_id, _zone(account, talk), deadline)
        except errors.SignInAgain as error:
            raise errors.SignInAgain(questions.SIGN_IN_CHANGE) from error
        if row is None:
            raise consent.NotHere(item)
        return model(record, PICKED.format(row=row, id=record_id))

    return run_turn(account, talk, turn, "press", work)


MENU = "menu:"
"""Префікс id меню «Додати / Показати» (картка 32): `menu:ХІД` — меню ходу ХІД, де модель кликала `offer_menu`;
`menu:ХІД:add` і `menu:ХІД:show` — його підменю."""
ADD = "add"
SHOW = "show"
NO = questions.NO["id"]
FILE = "file"
MENU_LEVELS: dict[str, tuple[texts.Text, tuple[dict[str, Any], ...]]] = {
    "": (
        texts.MENU,
        ({"id": ADD, "label": texts.ADD.text}, {"id": SHOW, "label": texts.SHOW_MENU.text}, questions.NO),
    ),
    ADD: (
        texts.MENU_ADD,
        (
            {"id": "event", "label": texts.EVENT.text, "verb": texts.THINKING.text},
            {"id": "task", "label": texts.TASK.text, "verb": texts.THINKING.text},
            {"id": FILE, "label": texts.FILE.text},
            questions.NO,
        ),
    ),
    SHOW: (
        texts.MENU_SHOW,
        (
            {"id": "plan", "label": texts.PLAN.text, "verb": texts.THINKING.text},
            {"id": "tasks", "label": texts.TASKS.text, "verb": texts.THINKING.text},
            {"id": "documents", "label": texts.DOCUMENTS.text, "verb": texts.THINKING.text},
            questions.NO,
        ),
    ),
}
"""Рівні меню (architecture 2.12; J-6 S3–S5, «J-6 так» [власник, 2026-11-27]): текст і кнопки; «Подію», «Задачу»,
«План», «Задачі», «Документи» кличуть модель — під реплікою «Думаю…» (J-6 S6), решта — без моделі."""
CHOSEN = {
    "event": "додати подію",
    "task": "додати задачу",
    "plan": "показати план",
    "tasks": "показати задачі",
    "documents": "показати документи",
}
"""Дія меню, що кличе модель → ДІЯ в тексті застосунку `MENU_PICKED` (картка 32)."""
MENU_PICKED = "Вибрано в меню: {action}. Перша фраза: «{said}»."
"""Текст застосунку моделі на вибір у меню (картка 32; architecture 2.7 `offer_menu`, E-67: «вибір фіксує дію, а
перша фраза стає її змістом»)."""
NOTES = re.compile(r"(\[[^\n]*\]\n)*")
"""Примітки застосунку перед фразою (`[примітка]` рядками, `talk/loop.py`): у першу фразу меню не йдуть."""


def is_menu(item: str) -> bool:
    """Кнопка меню «Додати / Показати» (`menu:…`, картка 32)."""
    return item.startswith(MENU)


def menu_item(said_turn: str, level: str = "", state: str = "live") -> dict[str, Any]:
    """Елемент `menu` ходу `said_turn`: рівень `""` — «Не зрозумів, що зробити. Що треба?» з «Додати» «Показати»
    «Ні»; `add` — «Що додати?»; `show` — «Що показати?» (картка 32)."""
    text, actions = MENU_LEVELS[level]
    item_id = MENU + said_turn + (f":{level}" if level else "")
    return {
        "id": item_id,
        "kind": "menu",
        "state": state,
        "text": text.text,
        "actions": [dict(action) for action in actions],
        "speech": text.text,
    }


def menu(
    account: Account,
    talk: str,
    turn: str,
    item: str,
    action: str,
    model: Callable[[dict[str, Any], str], dict[str, Any]],
) -> dict[str, Any]:
    """Хід `press` на кнопці меню `menu:ХІД…` (картка 32; architecture 2.7 `offer_menu`, 2.12; J-6 S3–S7, 3b, 4b):
    `add` / `show` — підменю, `no` — «Добре, нічого не роблю.», `file` — лише стан меню (вибір файла відкриває
    екран), усе без моделі; «Подію», «Задачу», «План», «Задачі», «Документи» — `model(record, текст)` з «Вибрано в
    меню: ДІЯ. Перша фраза: «…».», як `say` (так само, як `pick`); фраза — сказане в ході ХІД, як його зберіг
    `talk/history.py` (без рядків-приміток). Натиснуте меню в кожній відповіді — `done`; у розмові вже є новіший хід
    `say`, ніж ХІД, — меню `replaced`, і нічого не робиться. Дії немає на цьому рівні — `NotYet`; ходу ХІД чи рівня
    немає — `NotHere`."""
    said_turn, _, level = item.removeprefix(MENU).partition(":")
    check_id(said_turn, "item")
    check_id(action, "action")
    if level not in MENU_LEVELS:
        raise consent.NotHere(item)
    if action not in {str(one["id"]) for one in MENU_LEVELS[level][1]}:
        raise consent.NotYet(action)

    def work(record: dict[str, Any]) -> dict[str, Any]:
        said = account.get(f"{TALKS}/{talk}/{TURNS}/{said_turn}")
        if said is None:
            raise consent.NotHere(item)
        live = (account.get(f"{TALKS}/{talk}") or {}).get("live")
        if _newer_say(account, talk, str(said.get("at") or "")):
            return {"items": [menu_item(said_turn, level, questions.REPLACED)], "live": live}
        pressed = menu_item(said_turn, level, DONE)
        if action in (ADD, SHOW):
            return {"items": [pressed, menu_item(said_turn, action)], "live": live}
        if action == NO:
            text = texts.NOTHING_DONE.text
            shown = {"id": turn, "kind": "text", "state": "live", "text": text, "actions": [], "speech": text}
            return {"items": [pressed, shown], "live": live}
        if action == FILE:
            return {"items": [pressed], "live": live}
        answer = model(record, MENU_PICKED.format(action=CHOSEN[action], said=_first_said(said)))
        return {**answer, "items": [pressed, *(answer.get("items") or [])]}

    return run_turn(account, talk, turn, "press", work)


def _newer_say(account: Account, talk: str, at: str) -> bool:
    """У розмові є хід `say`, пізніший за `at`."""
    return any(
        stored.get("kind") == "say" and str(stored.get("at") or "") > at
        for _, stored in account.list(f"{TALKS}/{talk}/{TURNS}")
    )


def _first_said(said: dict[str, Any]) -> str:
    """Сказане в ході: текст першого запису людини в його `contents` (`history.said`) без рядків-приміток."""
    for content in said.get("contents") or []:
        if isinstance(content, dict) and content.get("role") == "user":
            text = "".join(str(part.get("text") or "") for part in content.get("parts") or [] if isinstance(part, dict))
            return NOTES.sub("", text, count=1).strip()
    return ""


def _show(account: Account, talk: str, turn: str, material_id: str, action: str) -> dict[str, Any]:
    """Натиск `show` на рядку `d:{id}` картки чи вибору (картка 20; 4.7 кроки 2–3, E-59): елемент документа без
    моделі; живе питання розмови лишається. Інша дія — `NotYet`; файла акаунта з таким id немає — `NotHere`."""
    check_id(material_id, "item")
    check_id(action, "action")
    if action != listing.SHOW["id"]:
        raise consent.NotYet(action)

    def work(record: dict[str, Any]) -> dict[str, Any]:
        shown = listing.document(account, material_id, _zone(account, talk))
        if shown is None:
            raise consent.NotHere(material_id)
        return {"items": [shown], "live": (account.get(f"{TALKS}/{talk}") or {}).get("live")}

    return run_turn(account, talk, turn, "press", work)


def card(account: Account, item_id: str, talk: str | None, deadline: datetime) -> dict[str, Any] | None:
    """Чинний стан елемента за id (`GET /api/card`, картка 20; «Хід і відповідь»): `files` — картка «Папки й
    файли»; `plans:…` і `tasks:…` — картка планів, наново з Google (картка 25, `_plans_card`); `m:{id}` — питання
    про папку матеріалу (картка 18а); id питання — елемент з `questions/{id}` у його
    нинішньому стані (`shown` до 10 хвилин — живе з «Так» і «Ні»); `guide` — «Що я вмію»; інакше None. Пояс дат —
    `talks/{talk}.zone`, якщо розмову названо й пояс там є."""
    if item_id == listing.FILES:
        return listing.files_card(account, _zone(account, talk), deadline)
    if item_id.startswith((cards.SCHEDULE, cards.TASKS)):
        return _plans_card(account, item_id, talk, cards.monotonic_deadline(deadline))
    if item_id == "guide":
        return guide_item()
    if item_id.startswith(questions.MATERIAL):
        found = questions.material(account, item_id.removeprefix(questions.MATERIAL))
        return questions.material_item(found) if found is not None else None
    if ID.fullmatch(item_id) is None:
        return None
    question = questions.settle(account, item_id)
    if question is None:
        return None
    if questions.effective(question, datetime.now(UTC)) == questions.SHOWN:
        return questions.live_item(item_id, question)
    return apply.summary(question, item_id)


def _plans_card(account: Account, item_id: str, talk: str | None, deadline: float) -> dict[str, Any] | None:
    """Картка `plans:{хід}:{перший день}:{останній день}` чи `tasks:{хід}` наново з Google тими самими функціями
    `plans/cards.py` (картка 25); пояс — `read_zone` (не прочитався — `talks/{talk}.zone`); 401 —
    `SignInAgain("показати план")`. Id не тієї форми — None. Картка названого списку `tasks:{хід}:{id списку}`
    (картка 36а): обидві частини за `ID`, список наново з `read_lists` за id; такого вже немає — None."""
    if item_id.startswith(cards.TASKS):
        turn, colon, list_id = item_id.removeprefix(cards.TASKS).partition(":")
        if ID.fullmatch(turn) is None:
            return None
        if not colon:
            return cards.tasks_card(account, turn, deadline)
        if ID.fullmatch(list_id) is None:
            return None
        try:
            lists = read.read_lists(account, deadline)
        except errors.SignInAgain as error:
            raise errors.SignInAgain(cards.SIGN_IN_ACTION) from error
        except errors.GoogleFailed:
            return cards.tasks_failed(item_id)
        named = next((one for one in lists if one.id == list_id), None)
        return cards.tasks_card(account, turn, deadline, named) if named is not None else None
    parts = item_id.removeprefix(cards.SCHEDULE).split(":")
    if len(parts) != 3 or ID.fullmatch(parts[0]) is None:
        return None
    try:
        start_day, end_day = date.fromisoformat(parts[1]), date.fromisoformat(parts[2])
    except ValueError:
        return None
    try:
        zone = read.read_zone(account, deadline)
    except errors.SignInAgain as error:
        raise errors.SignInAgain(cards.SIGN_IN_ACTION) from error
    except errors.GoogleFailed:
        zone = _zone(account, talk)
    return cards.schedule_card(account, parts[0], start_day, end_day, zone, deadline)


def _zone(account: Account, talk: str | None) -> str:
    if not talk or ID.fullmatch(talk) is None:
        return clock.DEFAULT_ZONE
    return str((account.get(f"{TALKS}/{talk}") or {}).get("zone") or clock.DEFAULT_ZONE)


def say(
    account: Account,
    talk: str,
    turn: str,
    text: str,
    model: Work,
    *,
    deadline: float,
    shown: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Хід `say` (картки 13, 17, 23): розмова ще не знає поясу — спершу `_learn_zone`; тоді Згода (`consent.said`) —
    точне слово згоди, відмови чи перепитування під живим питанням цієї розмови стає ходом Згоди без моделі; інакше
    (живе питання тоді `replaced`) — `model`. `deadline` — момент `time.monotonic()`, дедлайн ходу. `shown` —
    останнє живе питання на екрані `{question, step}` (картка 36и) — до `consent.said`."""

    def work(record: dict[str, Any]) -> dict[str, Any]:
        _learn_zone(account, talk, deadline)
        answered = consent.said(account, talk, text, turn, shown)
        if answered is not None:
            return answered
        return model(record)

    return run_turn(account, talk, turn, "say", work)


def _learn_zone(account: Account, talk: str, deadline: float) -> None:
    """Пояс календаря людини в `talks/{talk}.zone`, якщо його там ще немає (3.2: «читається на першому сказаному
    ході розмови»; урок 29), — до складання інструкції, тож «Зараз: …» і таблиця днів беруть його. Не прочитався —
    будь-який збій, `SignInAgain` так само, — хід іде з `clock.DEFAULT_ZONE`, `zone` не пишеться, і наступний
    сказаний хід спробує знову (картка 23)."""
    talk_path = f"{TALKS}/{talk}"
    if (account.get(talk_path) or {}).get("zone"):
        return
    try:
        zone = read.read_zone(account, deadline)
    except Exception:  # noqa: BLE001 — будь-який збій читання поясу: хід іде з поясом за замовчуванням (картка 23)
        return

    def write(current: dict[str, Any] | None) -> dict[str, Any] | None:
        if current is None or current.get("zone"):
            return None
        return {**current, "zone": zone}

    account.change(talk_path, write)


def file(
    account: Account,
    talk: str,
    turn: str,
    data: bytes,
    mime: str | None,
    model: Callable[[dict[str, Any], Material], dict[str, Any]],
    *,
    deadline: datetime,
) -> dict[str, Any]:
    """Хід `file` (картка 19; 2.7, 3.2 `kind` ходу `file`, 4.5 кроки 2–4): id ходу = id матеріалу. Тип і розмір —
    ще до ходу (`BadFile`, нічого не записано); у ході — `intake.take_file` (спершу оригінал і запис, потім текст і
    опис, урок 47), тоді `model(record, матеріал)` — цикл моделі; повтор з тим самим id — збережена відповідь."""
    intake.check(data, mime)
    check_id(talk, "talk")
    check_id(turn, "turn")

    def work(record: dict[str, Any]) -> dict[str, Any]:
        material = intake.take_file(account, turn, data, mime or "", now=datetime.now(UTC), deadline=deadline)
        return model(record, material)

    return run_turn(account, talk, turn, "file", work)


def guide_item() -> dict[str, Any]:
    """Елемент «Що я вмію» — одна функція для відкриття й інструмента `guide` (картка 13)."""
    guide = texts.GUIDE.text
    return {"id": "guide", "kind": "guide", "state": "live", "text": guide, "actions": [], "speech": guide}


def _replay(base: dict[str, Any], stored: dict[str, Any]) -> dict[str, Any]:
    response: dict[str, Any] = stored.get("response") or {}
    log.event(
        "turn",
        **base,
        revision=stored.get("revision"),
        seconds=stored.get("seconds"),
        calls=stored.get("calls") or [],
        tools=stored.get("tools") or [],
        items=_kinds(response),
        error=stored.get("error"),
        reason=stored.get("reason"),
        stored=True,
    )
    return response


def _release(account: Account, talk_path: str, turn: str, at: str) -> None:
    """Знімає позначку зайнятості, лише якщо вона досі цього запиту."""

    def release(current: dict[str, Any] | None) -> dict[str, Any] | None:
        if current is None or current.get("busy") != {"turn": turn, "at": at}:
            return None
        return {**current, "busy": None}

    account.change(talk_path, release)


def _young(value: Any, now: datetime, dead_after: timedelta) -> bool:
    try:
        since = datetime.fromisoformat(str(value))
    except ValueError:
        return False
    if since.tzinfo is None:
        since = since.replace(tzinfo=UTC)
    return now - since < dead_after


def _kinds(response: dict[str, Any]) -> list[str]:
    return [str(item.get("kind")) for item in response.get("items") or [] if isinstance(item, dict)]
