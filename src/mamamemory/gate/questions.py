"""Один конструктор питання Згоди: документ `questions/{id}`, живе питання розмови й елемент `question` ходу.

Джерело: docs/architecture.md — 2.6 «Згода» (кожне питання має «Так» і «Ні» — без виходу питання не будується),
«Спільні домовленості» («Хід і відповідь»: «Питання будує один конструктор у Згоді, і без дії «Ні» він не
працює»; «Час»: `expire_at` — Firestore Timestamp), 3.2 (`questions/{id}`, `talks/{talk}.live`, таблиця станів:
рядок «показала»), абзац під таблицею slice 3; docs/essence.md — E-17, E-20; «Ні має бути кнопкою»
[власник, 2026-12-04]. Дієслово «Записую…» — з картки 16 (кнопка стає реплікою з дієсловом — 2.12, урок 23).

Стани й кінці питання (картка 17): docs/architecture.md — 3.2 (уся таблиця станів; `talks/{talk}.live`, `notes`),
2.6 («10 хвилин від показу рахує сервер»; «чим би питання не скінчилось, лишає моделі примітку»), 4.8, 4.9 п. 1–2;
docs/essence.md — E-18, E-19, уроки 14–16; «якщо 10 хвилин не відповідає, то теж скасувати автоматично»
[власник, 2026-11-23]. Тексти приміток — сталі `NOTE_NOT_YES`, `NOTE_DECLINED`, `NOTE_SAID_YES`, `NOTE_PRESSED` у
`src/mamamemory/lead.py` гілки `backup/before-rewrite-2026-12-17` дослівно, лише «план» → «питання».

Питання про папку для внесеного (картка 18а): docs/architecture.md — 3.2 (абзац «Питання про папку для
внесеного»: окремого документа немає, стан у самому матеріалі — `state=pending`, `pending_case`, `asked`; елемент
`m:{id матеріалу}`; `talks.live` — останнє показане питання будь-якого виду), 3.1 («Терпимість»: `asked=which` — «У
яку папку покласти?» з «Не треба»), 4.5 п. 5–6, 9.3 Є-21; docs/essence.md — E-50, E-51; основа — `_question` у
`src/mamamemory/cases/__init__.py` гілки `backup/before-rewrite-2026-12-17`.

Пропозиція «Записати?» — додати подію чи задачу (картка 26, `propose`): docs/architecture.md — 2.6 («перевіряє до
показу…; якщо година вже минула — питання не будує, а повертає моделі помилку, і та питає «На коли …?»»; «рядки
питання пише сама»; «У цей час уже є «…».»; нові записи — одне питання «Записати?»), 2.7 (`propose_changes`), 3.2
(`questions/{id}`: `steps[{verb, text, ops[{op, title, start, end, due, line, existed, result}], state}]`), «Спільні
домовленості» («Час»: у базу — ISO UTC; «Запис у Google»: `existed`; «Збій для мами»: «Щоб записати, увійди
знову.»), 4.2 кроки 3–4, 4.3 крок 1, 9.3 Є-14; docs/essence.md — E-28, E-30, E-32, E-33, урок 21; J-5 S3, крок 1a;
«3 так» (+60 хв) і «4 так» [власник, 2026-11-27], «2б так» [власник, 2026-11-22]. Основа — `_propose`, `_check`,
`_describe` у `src/mamamemory/lead.py` гілки `backup/before-rewrite-2026-12-17`; `calendar_add` і `task_add`.

Пропозиція — змінити, видалити, «виконано»; кроки (картка 26а): docs/architecture.md — 2.6, 2.7 (`propose_changes`),
3.2 (`steps`, `cursor`; таблиця станів), «Спільні домовленості» («Хто що каже мамі», «Збій для мами»: «Щоб змінити,
увійди знову.»), 4.4 кроки 3–5, 4.9 крок 3, 9.3 Є-12; docs/essence.md — E-06, E-36–E-38, E-41–E-43, урок 21;
docs/journeys/J-2-zminyty-chy-vydalyty.md S3, S6, S8, S9, AC-63; «підтвердити видалення кожне, це точно» [власник,
2026-11-15], «2б так» [власник, 2026-11-22]. Основа — `OPS`, `_check`, `_title_now`, `_describe` старого `lead.py`:
запис з id перечитується з Google (`read_event` / `read_task`), і назви в рядках — лише з перечитаного; зміни —
крок 0 разом з додаваннями й одним «Записати?»; кожне видалення й «виконано» — свій крок з лічбою. Далі серію веде
й пише картка 28 і 28а.

Натиск ✓ ✗ у рядку задачі (картка 28б, `ask_task`): docs/architecture.md — 2.6 (Згода приймає натиск ✓ ✗ у рядку
задачі), 4.4 п. 2 («Згода будує те саме питання, що й на слова»), 3.2 (таблиця станів: натиск ✓ ✗ — `replaced`).

Задача в список за назвою (картка 36б): docs/architecture.md — 2.6 («Задача в список за назвою»), 3.2 («Списки
задач у питанні й на картці»: рядок `list_task_add` з `list`, `list_title`), «Запис у Google» (`existed` у межах
списку, у новому — порожній), 4.2 крок 4; docs/essence.md — E-28, урок 21; «Так, додай цю таску. Це ж вроді
базовий функціонал Tasks.» [власник, 2026-12-24]. Основи в старому коді немає: він писав лише в `@default`.

Порожній список (картка 36д): docs/architecture.md — 2.6 («Порожній список»: рядок «Новий список «…».» у «Пропоную:
… Записати?»; задача з назвою свого списку — теж лише порожній список; поруч із задачами того самого списку — лише
«Новий список «…»: …»; однакові — один рядок; список уже є — помилка моделі без назв з Google), 2.7 (`propose_changes`:
`list_add`), 3.2 («Списки задач у питанні й на картці»: рядок `list_add`); docs/essence.md — E-35, урок 20; «Але
краще зробити просто пустий список, якщо можливо.» [власник, 2026-12-26].

Видалити список (картка 36е): docs/architecture.md — 2.6 («Видалити список»: список за назвою, `find_list`; немає —
«Не знайшов «…».»; список задач — помилка моделі без назви; окремий крок «Видалити список «…»? Задач у ньому: N.»;
«Ні» — «Добре, «…» лишаю.»), 2.7 (`propose_changes`: `list_delete`), 3.2 (рядок `list_delete`),
4.4; docs/essence.md — E-36, E-38, уроки 20, 22; «Ну і функціонал витрати список не присутній.» [власник,
2026-12-26]; «підтвердити видалення кожне, це точно» [власник, 2026-11-15]. Лише саме (картка 36є; 2.6 «Видалити
список», 4.9 п. 1, 9.1 ризик 23): `list_delete` і ще бодай один рядок пропозиції — помилка моделі «видалення списку —
окремою пропозицією, лише цей один рядок»; тож видалення списку — завжди єдиний крок свого питання, без лічби.

Перенести задачу в інший список (картка 36ж): docs/architecture.md — 2.6 («Перенести задачу в інший список»: задача
за id з `tasks_list` того списку, звідки, — одним читанням на список; список, куди, — `find_list`; немає — помилка
моделі «такого списку немає», задача вже в ньому — «задача вже в цьому списку», без назв; підзадача, чия батьківська
теж переноситься, — без свого рядка; рядки в кроці 0 з «Записати?», один рядок сам — з «?»), 2.7 (`propose_changes`:
`task_move`), 3.2 (рядок `task_move`), 9.2 П20 (`docs/facts.md`: той самий id, підзадачі йдуть з батьківською);
docs/essence.md — урок 21; знімок і слово власника 2026-12-26 (docs/answers.md). Картка 36й (2.6 там само): список,
звідки, якого вже немає, — задача в «Не знайшов», без читання; перенесення й інша зміна тієї самої задачі чи її
підзадачі в одній пропозиції — `MOVE_AND_CHANGE`, питання не будується.

Одне питання на хід (картка 36є; architecture 2.6 «Одне питання на хід», 4.8 п. 3): у `ctx.items` ходу вже є живе
питання (не `m:`) — `propose` (і `folder_create` у `talk/loop.py`) питання не будує й попереднього не гасить
(`asked_in_turn`, `ONE_PER_TURN`).

Крок, який бачив екран (картка 36и): docs/architecture.md — 2.6 («лише на тому кроці й під тим питанням, які бачив
екран»), «Хід і відповідь» (`step` елемента: `cursor` питання; у живого `m:…` — відбиток тексту питання, `zlib.crc32`),
3.2 (таблиця станів; абзац «Питання про папку для внесеного»), 4.9 п. 1, 9.1 ризик 23; docs/essence.md — урок 14.
`item(…, step)`, `live_item` (живе питання на нинішньому кроці, текст — після `said`), `material_step`, `Moved`.

Не робить: нічого не пише в папки й Google; згоди не приймає (це `consent.py`) і не записує (це `apply.py`).
"""

import secrets
import zlib
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from mamamemory.base import clock, config, errors, texts
from mamamemory.models.gemini import Ctx
from mamamemory.plans import cards, read
from mamamemory.store.account import MATERIALS, Account, Material, read_material

QUESTIONS = "questions"
TALKS = "talks"
"""Та сама колекція розмов, що `talk.turn.TALKS` (Згода не імпортує Розмову — напрям залежностей)."""

SHOWN = "shown"
WRITING = "writing"
DONE = "done"
DECLINED = "declined"
REPLACED = "replaced"
EXPIRED = "expired"
ENDED = (DECLINED, REPLACED, EXPIRED)
"""Питання скінчилось без запису: будь-яка дія на нього — «Питання вже не діє.»."""

LIFE = timedelta(minutes=10)
"""Питання `shown`, старше 10 хвилин від `shown_at`, — `expired` (3.2; [власник, 2026-11-23])."""
WRITING_DEAD_EXTRA_S = 5
"""`writing`, старше за `REQUEST_TIMEOUT_S` + 5 с, читається як `shown` (3.2; те саме число, що в
`talk.turn.DEAD_AFTER_EXTRA_S`)."""

NOTE_NOT_YES = "Застосунок: на питання «так» не сказано — нічого не записано; питання більше не чекає."
NOTE_DECLINED = "Застосунок: питання відхилено, нічого не записано; питання більше не чекає."
NOTE_SAID_YES = "Застосунок: людина сказала «так» на питання; виконано: {}"
NOTE_PRESSED = "Застосунок: людина натиснула «Так» під питанням; виконано: {}"

WRITING_VERB = texts.WRITING.text
YES: dict[str, Any] = {"id": "yes", "label": texts.YES.text, "verb": WRITING_VERB}
NO: dict[str, Any] = {"id": "no", "label": texts.NO.text}
ACTIONS: tuple[dict[str, Any], ...] = (YES, NO)
SKIP: dict[str, Any] = {"id": "skip", "label": texts.SKIP.text}
"""«Не треба» під «У яку папку покласти?» — вихід питання, як `no`, без дієслова."""

MATERIAL = "m:"
"""Префікс id питання про папку для внесеного: `m:{id матеріалу}` (3.2)."""
PENDING = "pending"
CREATE = "create"
WHICH = "which"
NOTE_MATERIAL = (
    "Застосунок: людині показано питання «{text}» про матеріал {material}; назве папку — поклади матеріал туди "
    "через material_move."
)
"""Примітка моделі, коли питання про внесене показала не вона (сказане «ні», відкриття): з id матеріалу."""


class NoWayOut(ValueError):
    """Питання без дії «Ні» не будується (2.6)."""


class Moved(LookupError):
    """Натиск чи слово несе крок (`step`), а `cursor` питання в транзакції вже інший (картка 36и; 3.2): нічого не
    записано й не пропущено."""


def build(
    account: Account,
    talk: str,
    turn: str,
    steps: list[dict[str, Any]],
    actions: Sequence[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Пише `questions/{id}` (id — 32 hex) у стані `shown` і id у `talks/{talk}.live`; повертає елемент
    `question` у стані `live` з діями й текстом першого кроку (без `actions` — «Так» з дієсловом першого кроку й
    «Ні», `step_actions`). Без дії `no` — `NoWayOut`, нічого не написано. Одне живе питання на розмову: попереднє
    `shown` стає `replaced` (а старше 10 хвилин — `expired`)."""
    if actions is None:
        actions = step_actions({"steps": steps, "cursor": 0})
    if not any(action.get("id") == NO["id"] for action in actions):
        raise NoWayOut("питання без дії «Ні»")
    if not steps:
        raise ValueError("питання без кроків")
    before = (account.get(f"{TALKS}/{talk}") or {}).get("live")
    if isinstance(before, str) and before and not before.startswith(MATERIAL) and settle(account, before) is not None:
        end(account, before, REPLACED, NOTE_NOT_YES)
    question_id = secrets.token_hex(16)
    now = datetime.now(UTC)
    account.set(
        f"{QUESTIONS}/{question_id}",
        {
            "talk": talk,
            "turn": turn,
            "steps": steps,
            "cursor": 0,
            "shown_at": now.isoformat(),
            "state": SHOWN,
            "writing_at": None,
            "expire_at": now + timedelta(days=config.TALK_KEEP_DAYS),
        },
    )

    def live(current: dict[str, Any] | None) -> dict[str, Any]:
        return {**(current or {}), "live": question_id}

    account.change(f"{TALKS}/{talk}", live)
    text = str(steps[0]["text"])
    return item(question_id, "live", text, [dict(action) for action in actions], step=0)


def item(
    question_id: str, state: str, text: str, actions: list[dict[str, Any]], step: int | None = None
) -> dict[str, Any]:
    """Елемент питання у відповіді ходу (форма «Хід і відповідь»); `step` — крок, який показує елемент (`cursor`
    питання; у живого `m:…` — відбиток тексту, `material_step`), ключ лише коли дано (картка 36и)."""
    shown: dict[str, Any] = {
        "id": question_id,
        "kind": "question",
        "state": state,
        "text": text,
        "actions": actions,
        "speech": text,
    }
    if step is not None:
        shown["step"] = step
    return shown


def live_item(question_id: str, question: dict[str, Any], said: str | None = None) -> dict[str, Any]:
    """Живе питання на нинішньому кроці (картка 36и): текст кроку (`step_text`) — після `said` і нового рядка, коли
    `said` є (підсумок попереднього кроку); «Так» і «Ні» кроку (`step_actions`); `step` — `cursor`."""
    text = step_text(question) if said is None else f"{said}\n{step_text(question)}"
    return item(question_id, "live", text, step_actions(question), step=int(question.get("cursor") or 0))


def material(account: Account, material_id: str) -> Material | None:
    """Матеріал за id (None — немає чи id не сегмент шляху)."""
    if not material_id or "/" in material_id:
        return None
    data = account.get(f"{MATERIALS}/{material_id}")
    return read_material(material_id, data) if data is not None else None


def material_text(found: Material) -> str:
    """Текст питання матеріалу за `asked` (старий `_question`): `which` — «У яку папку покласти?», інакше —
    «Створити папку «…»?» з `pending_case`."""
    if found.asked == WHICH:
        return texts.ASK_WHICH.text
    return texts.FOLDER_CREATE.text.format(name=found.pending_case or "")


def material_step(found: Material) -> int:
    """Відбиток тексту питання матеріалу (`zlib.crc32` від `material_text`; «Хід і відповідь», картка 36и): назва
    папки може змінитися під тим самим id `m:…`."""
    return zlib.crc32(material_text(found).encode("utf-8"))


def material_item(found: Material) -> dict[str, Any]:
    """Елемент `m:{id}`: `pending` з `asked=create` — «Так» і «Ні», з `asked=which` — «Не треба», і відбиток тексту
    (`step`, `material_step`); матеріал не `pending` — `state=done` без дій."""
    question_id = MATERIAL + found.material_id
    if found.state != PENDING:
        return item(question_id, DONE, material_text(found), [])
    actions = [dict(SKIP)] if found.asked == WHICH else [dict(action) for action in ACTIONS]
    return item(question_id, "live", material_text(found), actions, step=material_step(found))


def ask_material(account: Account, talk: str, material_id: str) -> dict[str, Any] | None:
    """Показати питання про папку для внесеного: елемент `m:{id}` (`material_item`); матеріал `pending` — він
    стає живим питанням розмови (`talks/{talk}.live`), а попереднє живе питання-документ — `replaced`. Документа
    `questions` не пише. Матеріалу немає — None."""
    found = material(account, material_id)
    if found is None:
        return None
    shown = material_item(found)
    if found.state != PENDING:
        return shown
    before = (account.get(f"{TALKS}/{talk}") or {}).get("live")
    if isinstance(before, str) and before and not before.startswith(MATERIAL) and settle(account, before) is not None:
        end(account, before, REPLACED, NOTE_NOT_YES)

    def live(current: dict[str, Any] | None) -> dict[str, Any]:
        return {**(current or {}), "live": shown["id"]}

    account.change(f"{TALKS}/{talk}", live)
    return shown


def waiting(account: Account) -> list[Material]:
    """Матеріали, що чекають відповіді про папку (`state=pending`), найновіші спершу (старий `pending`)."""
    found = [read_material(material_id, data) for material_id, data in account.list(MATERIALS)]
    return sorted((m for m in found if m.state == PENDING), key=lambda m: m.created, reverse=True)


def remind(account: Account, talk: str, note: str) -> None:
    """Дописати `note` у `talks/{talk}.notes`, не чіпаючи `live`: модель дістане її на початку свого ходу."""
    if not talk:
        return

    def add(current: dict[str, Any] | None) -> dict[str, Any]:
        current = dict(current or {})
        current["notes"] = [*(current.get("notes") or []), note]
        return current

    account.change(f"{TALKS}/{talk}", add)


def step_text(question: dict[str, Any]) -> str:
    """Текст поточного кроку питання."""
    steps = question.get("steps") or []
    cursor = int(question.get("cursor") or 0)
    return str(steps[cursor].get("text") or "") if 0 <= cursor < len(steps) else ""


def effective(question: dict[str, Any], now: datetime) -> str:
    """Стан питання на `now` за таблицею 3.2: `writing`, старше за `REQUEST_TIMEOUT_S` + 5 с, читається як
    `shown`; `shown`, старше 10 хвилин від `shown_at`, — `expired`."""
    state = str(question.get("state") or "")
    if state == WRITING:
        dead_after = timedelta(seconds=config.load().request_timeout_s + WRITING_DEAD_EXTRA_S)
        writing_at = _moment(question.get("writing_at"))
        if writing_at is None or now - writing_at >= dead_after:
            state = SHOWN
    if state == SHOWN:
        shown_at = _moment(question.get("shown_at"))
        if shown_at is None or now - shown_at > LIFE:
            return EXPIRED
    return state


def minutes_since_shown(question: dict[str, Any], now: datetime) -> float | None:
    """Скільки хвилин минуло від `shown_at` питання."""
    shown_at = _moment(question.get("shown_at"))
    return None if shown_at is None else (now - shown_at).total_seconds() / 60


def settle(account: Account, question_id: str) -> dict[str, Any] | None:
    """Будь-яке звернення до питання: `shown` (чи мертве `writing`), старше 10 хвилин, стає `expired` —
    живе питання розмови знято, примітка `NOTE_NOT_YES`. Повертає документ питання (None — немає)."""
    path = f"{QUESTIONS}/{question_id}"
    now = datetime.now(UTC)
    moved: list[bool] = []

    def expire(current: dict[str, Any] | None) -> dict[str, Any] | None:
        moved.clear()
        if current is None or current.get("state") == EXPIRED or effective(current, now) != EXPIRED:
            return None
        moved.append(True)
        return {**current, "state": EXPIRED}

    expired = account.change(path, expire)
    if moved and expired is not None:
        close_talk(account, str(expired.get("talk") or ""), question_id, NOTE_NOT_YES)
        return expired
    return account.get(path)


def end(account: Account, question_id: str, state: str, note: str) -> bool:
    """Питання, що зараз `shown`, стає `state` (`declined` чи `replaced`) у транзакції: живе питання розмови
    знято, у `notes` — `note`. False — питання вже не `shown`, нічого не змінено."""
    now = datetime.now(UTC)
    moved: list[bool] = []

    def move(current: dict[str, Any] | None) -> dict[str, Any] | None:
        moved.clear()
        if current is None or effective(current, now) != SHOWN:
            return None
        moved.append(True)
        return {**current, "state": state}

    ended = account.change(f"{QUESTIONS}/{question_id}", move)
    if not moved or ended is None:
        return False
    close_talk(account, str(ended.get("talk") or ""), question_id, note)
    return True


def close_talk(account: Account, talk: str, question_id: str, note: str) -> None:
    """Кінець питання в розмові: `talks/{talk}.live` знято, лише якщо там досі це питання; `note` дописано в
    `talks/{talk}.notes` — модель дістане її на початку свого наступного ходу."""
    if not talk:
        return

    def close(current: dict[str, Any] | None) -> dict[str, Any]:
        current = dict(current or {})
        if current.get("live") == question_id:
            current["live"] = None
        current["notes"] = [*(current.get("notes") or []), note]
        return current

    account.change(f"{TALKS}/{talk}", close)


CALENDAR_ADD = "calendar_add"
TASK_ADD = "task_add"
ADD_OPS = (CALENDAR_ADD, TASK_ADD)
"""Додавання (картка 26)."""
LIST_TASK_ADD = "list_task_add"
"""Задача в список за назвою (картка 36б; architecture 3.2 «Списки задач у питанні й на картці»): ім'я операції в
базі дає Згода з `task_add` з `list`; не в `OPS` і не для моделі."""
LIST_ADD = "list_add"
"""Порожній список (картка 36д; architecture 2.6 «Порожній список», 3.2): `title` — назва, як сказала людина."""
WRITE_ADD_OPS = (*ADD_OPS, LIST_TASK_ADD, LIST_ADD)
"""Рядки додавання в питанні: додавання моделі, задача в список за назвою й порожній список (на «Ні» — «Добре, нічого
не записую.», згасло — «Не записано.»)."""
DEFAULT_LIST_NAME = "список задач"
"""Так людина й застосунок називають список задач (`@default`; «у списку задач» [власник, 2026-11-27]): порожнього
списку з такою назвою Згода не пропонує (architecture 2.6 «Порожній список», картка 36д)."""
CALENDAR_UPDATE = "calendar_update"
CALENDAR_DELETE = "calendar_delete"
TASK_UPDATE = "task_update"
TASK_COMPLETE = "task_complete"
TASK_DELETE = "task_delete"
TASK_TO_EVENT = "task_to_event"
LIST_DELETE = "list_delete"
"""Видалити список (картка 36е; architecture 2.6 «Видалити список», 3.2 рядок `list_delete`): `title` — назва точно з
`lists`, без `id`; у рядку кроку `id` — id списку в Google, `title` і `was` — його назва з Google. Лише саме: єдиний
рядок пропозиції й єдиний крок питання (картка 36є; 2.6, 4.9 п. 1)."""
TASK_MOVE = "task_move"
"""Перенести задачу в інший список (картка 36ж; architecture 2.6 «Перенести задачу в інший список», 3.2 рядок
`task_move`, 9.2 П20): `id` — посилання з `tasks_list` того списку, звідки, `list` — назва списку, куди, точно з
`lists` (без неї чи «список задач» — список задач). Зміна кроку 0, не окремий крок."""
EVENT_OPS = (CALENDAR_UPDATE, CALENDAR_DELETE)
TASK_OPS = (TASK_UPDATE, TASK_COMPLETE, TASK_DELETE, TASK_TO_EVENT)
STEP_OPS = (CALENDAR_DELETE, TASK_DELETE, TASK_COMPLETE, LIST_DELETE)
"""Видалення й «виконано» — кожне свій крок питання зі своїм «так» (architecture 4.4, «Де тримається згода»;
видалення списку — картка 36е, 2.6)."""
OPS = (
    *ADD_OPS,
    CALENDAR_UPDATE,
    CALENDAR_DELETE,
    TASK_UPDATE,
    TASK_COMPLETE,
    TASK_DELETE,
    TASK_TO_EVENT,
    LIST_ADD,
    LIST_DELETE,
    TASK_MOVE,
)
"""Усі операції `propose_changes` (architecture 2.7; `OPS` старого `lead.py`, нова `task_to_event` — картка 26а,
`list_add` — картка 36д, `list_delete` — картка 36е, `task_move` — картка 36ж)."""
EVENT_LENGTH = timedelta(minutes=60)
"""Подія без названого кінця — 60 хвилин («3 так» [власник, 2026-11-27]; essence E-32)."""
SIGN_IN_WRITE = "записати"
"""Дія в «Щоб записати, увійди знову.» (essence E-06; J-5 S9)."""
SIGN_IN_CHANGE = "змінити"
"""Дія в «Щоб змінити, увійди знову.» (essence E-06; J-2 S13) — 401 на перечитуванні того, що змінюють."""
NOTE_PROPOSED = "Нічого не записано: застосунок чекає «так» людини."
"""Примітка моделі після показу пропозиції — дослівно з `_propose` старого `lead.py`."""
ONE_PER_TURN = "у цьому ході питання вже показано — решту людина скаже після відповіді на нього"
"""Помилка моделі, коли в ході вже показано питання (architecture 2.6 «Одне питання на хід», картка 36є)."""
MOVE_AND_CHANGE = (
    f"{TASK_MOVE}: іншої зміни задачі, яку переносиш, чи її підзадачі в цій пропозиції не давай — запропонуй без неї, "
    "а людині скажи своїми словами, що цю зміну треба сказати ще раз після відповіді на питання, — застосунок сам "
    "про неї не спитає; коли людина її скаже, id візьми з нового tasks_list: після перенесення старий не діє"
)
"""Помилка моделі без назв на перенесення й іншу зміну тієї самої задачі чи її підзадачі в одній пропозиції (картка
36й; architecture 2.6 «Перенести задачу в інший список», 9.2 П20: після перенесення старе посилання дає 404)."""
LIST_DELETE_ALONE = f"{LIST_DELETE}: видалення списку — окремою пропозицією, лише цей один рядок"
"""Помилка моделі на `list_delete` поруч з іншим рядком (architecture 2.6 «Видалити список», картка 36є)."""


def asked_in_turn(items: Sequence[dict[str, Any]]) -> bool:
    """У елементах ходу вже є питання в стані `live` з id не `m:` (architecture 2.6 «Одне питання на хід», 4.8 п. 3;
    картка 36є): нова пропозиція й `folder_create` тоді питання не будують."""
    return any(
        item.get("kind") == "question"
        and item.get("state") == "live"
        and not str(item.get("id") or "").startswith(MATERIAL)
        for item in items
    )


@dataclass(frozen=True)
class _Add:
    """Перевірена пропозиція: подія (`start`, `end` — aware у поясі людини) чи задача (`due` — дата чи None);
    `no_hour` — `calendar_add` з днем без години, що став задачею з терміном (Є-14); `list` — назва списку задач від
    моделі (лише `task_add`, картка 36б; None — список задач). Порожній список (`list_add`, картка 36д) — `title`
    назва списку від моделі, `list` None."""

    op: str
    title: str
    start: datetime | None = None
    end: datetime | None = None
    due: date | None = None
    no_hour: bool = False
    list: str | None = None


@dataclass(frozen=True)
class _Target:
    """Названий список задачі (картка 36б): `id` — id списку в Google (None — його ще немає, створить Згода після
    «Так»); `title` — назва з Google, а для нового — як сказала людина; `open` — відкриті задачі цього списку (id —
    посилання) для `existed`."""

    id: str | None
    title: str
    open: list[read.Task]


def list_key(name: str) -> str:
    """Ключ назви списку — та сама нормалізація, що в `read.find_list` (регістр, пробіли на краях)."""
    return name.strip().casefold()


@dataclass(frozen=True)
class _Ask:
    """Перевірена зміна запису, якого ще не перечитано (картка 26а): `record` — id зі щойно прочитаного списку (без
    нього — «Не знайшов «title».»); `title` — нова назва (для змін) чи названа; `start`/`end` — aware у поясі людини,
    `due` — дата; `list` — назва списку, куди переносять (`task_move`, картка 36ж; порожня — список задач)."""

    op: str
    record: str
    title: str
    start: datetime | None = None
    end: datetime | None = None
    due: date | None = None
    list: str = ""


@dataclass(frozen=True)
class _Found:
    """Зміна з перечитаним записом: `name` — назва з Google (урок 21); `once` — входження повторюваної події;
    `count` — відкриті задачі списку, який видаляють (`list_delete`, картка 36е; `ask.record` — id списку);
    `target` — список, куди переносять задачу (`task_move`, картка 36ж), з `read_lists`."""

    ask: _Ask
    name: str
    event: read.Event | None = None
    task: read.Task | None = None
    once: bool = False
    count: int = 0
    target: read.TaskList | None = None


def propose(ctx: Ctx, changes: Sequence[Any]) -> dict[str, Any]:
    """Пропозиція моделі `propose_changes` → питання з кроками (3.2 `steps`, `cursor` 0): крок 0 — додавання й зміни
    разом з одним «Записати?» («Записую…»), далі кожне видалення й «виконано» — свій крок з лічбою («Видаляю…»,
    «Позначаю…»). Перевірка до показу (помилка — `{"error"}` моделі, нічого не збережено); додавання — читання
    календаря на час подій (`read.busy`) і відкритих задач (`existed`); зміни — перечитування кожного запису за id
    (назви лише з Google, урок 21); немає, скасовано чи без id — «Не знайшов «…».» перед першим питанням, а не
    знайдено нічого — елемент `text` без питання. Рядки — у поясі розмови (`ctx.zone`). 401 Google —
    `SignInAgain("записати")` на читанні для додавань, `SignInAgain("змінити")` на перечитуванні змін.

    Картка 36є (2.6 «Видалити список», «Одне питання на хід», 4.9 п. 1): у ході вже показано питання (не `m:`) —
    `ONE_PER_TURN` до будь-якого читання; `list_delete` поруч з іншим рядком — `LIST_DELETE_ALONE`; тож видалення
    списку — завжди єдиний крок свого питання. На помилку нічого не прочитано й не збережено."""
    if asked_in_turn(ctx.items):
        return {"error": ONE_PER_TURN}
    if not changes:
        return {"error": "порожня пропозиція: changes — щонайменше одна зміна"}
    tz = ZoneInfo(ctx.zone)
    now = clock.now(ctx.zone)
    checked: list[_Add] = []
    asks: list[_Ask] = []
    problems: list[str] = []
    for change in changes:
        found = _check(change if isinstance(change, dict) else {}, tz, now)
        if isinstance(found, str):
            problems.append(found)
        elif isinstance(found, _Ask):
            asks.append(found)
        else:
            checked.append(found)
    if problems:
        return {"error": "; ".join(problems)}
    if any(ask.op == LIST_DELETE for ask in asks) and len(changes) > 1:
        return {"error": LIST_DELETE_ALONE}
    deadline = cards.monotonic_deadline(ctx.turn_deadline)
    events = [add for add in checked if add.op == CALENDAR_ADD]
    try:
        targeted = _targets(ctx, checked, deadline)
        if isinstance(targeted, str):
            return {"error": targeted}
        checked, targets = targeted
        taken: list[read.Event] = []
        if events:
            low = min(add.start for add in events if add.start is not None)
            high = max(add.end for add in events if add.end is not None)
            taken = read.busy(read.read_events(ctx.account, low, high, deadline))
        plain = any(add.op == TASK_ADD and add.list is None for add in checked)
        open_tasks = read.read_tasks(ctx.account, deadline) if plain else []
    except errors.SignInAgain as error:
        raise errors.SignInAgain(SIGN_IN_WRITE) from error
    reread = _reread(ctx, asks, deadline)
    if isinstance(reread, str):
        return {"error": reread}
    found_all, missing = reread
    steps = _steps(checked, taken, open_tasks, found_all, now, ctx.zone, targets)
    if isinstance(steps, str):
        return {"error": steps}
    not_found = texts.NOT_FOUND.text.format(titles=", ".join(f"«{title}»" for title in missing)) if missing else ""
    if not steps:
        item_id = f"{ctx.turn}-{ctx.call}"
        ctx.items.append(
            {"id": item_id, "kind": "text", "state": "live", "text": not_found, "actions": [], "speech": not_found}
        )
        return {"not_found": missing}
    if not_found:
        steps[0] = {**steps[0], "text": f"{not_found}\n{steps[0]['text']}"}
    shown = build(ctx.account, ctx.talk, ctx.turn, steps)
    ctx.items.append(shown)
    answer: dict[str, Any] = {
        "shown_to_user": str(steps[0]["text"]).split("\n"),
        "steps": len(steps),
        "written": False,
        "note": NOTE_PROPOSED,
    }
    if missing:
        answer["not_found"] = missing
    return answer


def _targets(ctx: Ctx, checked: list[_Add], deadline: float) -> tuple[list[_Add], dict[str, _Target]] | str:
    """Названі списки задач пропозиції (картка 36б; architecture 2.6, 3.2): лише коли хоч один `task_add` має `list`
    чи є `list_add` — `read_lists` раз і кожна назва через `find_list`. Знайдено список задач — задача без `list`, як
    досі; інший список — його відкриті задачі (для `existed`); немає — новий список з назвою, як сказала людина.
    Однакові назви (нормалізація `find_list`) — один список. Повертає задачі (зі знятим `list` там, де це список
    задач) і списки за `list_key`.

    Порожні списки (`list_add`, картка 36д; 2.6 «Порожній список»): той, чию назву має `list` якогось `task_add` цієї
    пропозиції, прибрано (той рядок уже створить чи знайде список); однакові — один; список з такою назвою вже є
    (`find_list`; сам список задач — і за назвою «список задач») — помилка моделі рядком, без назв з Google."""
    empties = [add for add in checked if add.op == LIST_ADD]
    if not empties and not any(add.list for add in checked):
        return checked, {}
    lists = read.read_lists(ctx.account, deadline)
    named = {list_key(add.list) for add in checked if add.list}
    seen: set[str] = set()
    kept: list[_Add] = []
    for add in checked:
        if add.op != LIST_ADD:
            kept.append(add)
            continue
        key = list_key(add.title)
        if key in named or key in seen:
            continue
        if key == DEFAULT_LIST_NAME or read.find_list(lists, add.title) is not None:
            return f"{LIST_ADD} «{add.title}»: такий список уже є"
        seen.add(key)
        kept.append(add)
    checked = kept
    targets: dict[str, _Target] = {}
    plain: set[str] = set()
    for add in checked:
        if not add.list:
            continue
        key = list_key(add.list)
        if key in targets or key in plain:
            continue
        found = read.find_list(lists, add.list)
        if found is None:
            targets[key] = _Target(None, add.list, [])
        elif found.default:
            plain.add(key)
        else:
            targets[key] = _Target(found.id, found.title, read.read_tasks(ctx.account, deadline, list_id=found.id))
    resolved = [replace(add, list=None) if add.list and list_key(add.list) in plain else add for add in checked]
    return resolved, targets


MARKED_OPS = (TASK_COMPLETE, TASK_DELETE)
"""Операції натиску ✓ і ✗ у рядку задачі (картка 28б)."""


def ask_task(account: Account, talk: str, turn: str, op: str, task: read.Task, zone: str) -> dict[str, Any]:
    """Питання на натиск ✓ ✗ у рядку «Задачі в списку» (картка 28б; architecture 2.6 — Згода приймає й натиск ✓ ✗,
    4.4 п. 2 — «Згода будує те саме питання, що й на слова»): одна операція `task_complete` (✓) чи `task_delete`
    (✗) для щойно перечитаної задачі `task` — той самий крок (`_steps`), що з `propose_changes`, і той самий
    конструктор `build`: «Позначити «…» виконаною?» / «Видалити задачу «…»?» з «Так» і «Ні»; живе питання
    розмови — `replaced`."""
    if op not in MARKED_OPS:
        raise ValueError(f"натиск у рядку задачі — лише {', '.join(MARKED_OPS)}")
    found = _Found(_Ask(op, task.id, task.title), task.title, task=task)
    steps = _steps([], [], [], [found], clock.now(zone), zone)
    if isinstance(steps, str) or not steps:
        raise ValueError(f"питання на натиск не склалось: {steps!r}")
    return build(account, talk, turn, steps)


def step_actions(question: dict[str, Any]) -> list[dict[str, Any]]:
    """«Так» і «Ні» поточного кроку: дієслово «Так» — `verb` кроку («Записую…», «Видаляю…», «Позначаю…»)."""
    steps = question.get("steps") or []
    cursor = int(question.get("cursor") or 0)
    verb = (steps[cursor].get("verb") if 0 <= cursor < len(steps) else None) or WRITING_VERB
    return [{**YES, "verb": verb}, dict(NO)]


def kept(question: dict[str, Any]) -> str | None:
    """Назва запису, якщо поточний крок — видалення чи «виконано» (для «Добре, «…» лишаю.», картка 26а); інакше
    None."""
    steps = question.get("steps") or []
    cursor = int(question.get("cursor") or 0)
    ops = (steps[cursor].get("ops") or []) if 0 <= cursor < len(steps) else []
    names = [str(op.get("title") or "") for op in ops if op.get("op") in STEP_OPS]
    return names[0] if names else None


def _reread(ctx: Ctx, asks: list[_Ask], deadline: float) -> tuple[list[_Found], list[str]] | str:
    """Перечитати кожен запис змін за id (`read_event` / `read_task`): немає (404, 410), скасована подія, видалена
    задача чи зміна без id — назва в «Не знайшов»; id цілої серії замість входження — помилка моделі. 401 —
    `SignInAgain("змінити")`.

    Видалити список (`list_delete`, картка 36е; architecture 2.6 «Видалити список», 3.2): `read_lists` раз на
    пропозицію й `find_list` за назвою; немає — назва в «Не знайшов»; сам список задач (`default`, і названий «список
    задач») — помилка моделі без назви, питання не будується; інакше — id списку, назва з Google і число його
    відкритих задач (`read_tasks` цього списку).

    Перенести задачу (`task_move`, картка 36ж; 2.6 «Перенести задачу в інший список») — `_moves`, до решти. Інша
    зміна задачі (`TASK_OPS`), чий голий id чи `parent` перечитаної задачі — серед голих id задач, які переносять, —
    `MOVE_AND_CHANGE` без назв, питання немає (картка 36й; 9.2 П20: після перенесення старе посилання дає 404)."""
    found: list[_Found] = []
    missing: list[str] = []
    lists: list[read.TaskList] | None = None
    moves = [ask for ask in asks if ask.op == TASK_MOVE]
    asks = [ask for ask in asks if ask.op != TASK_MOVE]
    moving: set[str] = set()
    try:
        if moves:
            lists = read.read_lists(ctx.account, deadline)
            moved = _moves(ctx, moves, lists, deadline)
            if isinstance(moved, str):
                return moved
            found.extend(moved[0])
            missing.extend(moved[1])
            moving = {read.split_ref(one.ask.record)[1] for one in moved[0]}
        for ask in asks:
            if ask.op == LIST_DELETE:
                if list_key(ask.title) == DEFAULT_LIST_NAME:
                    return f"{LIST_DELETE}: це список задач, його видалити не можна"
                if lists is None:
                    lists = read.read_lists(ctx.account, deadline)
                named = read.find_list(lists, ask.title)
                if named is None:
                    missing.append(ask.title)
                    continue
                if named.default:
                    return f"{LIST_DELETE}: це список задач, його видалити не можна"
                open_tasks = read.read_tasks(ctx.account, deadline, list_id=named.id)
                found.append(_Found(replace(ask, record=named.id), named.title, count=len(open_tasks)))
                continue
            if not ask.record:
                missing.append(ask.title)
                continue
            if ask.op in EVENT_OPS:
                item = read.read_event(ctx.account, ask.record, deadline)
                event = read.event_of(item, ctx.zone) if item is not None else None
                if item is None or event is None or event.cancelled:
                    missing.append(ask.title or ask.record)
                    continue
                if item.get("recurrence"):
                    return f"{ask.op}: {ask.record!r} — ціла серія; візьми id входження з calendar_list"
                once = bool(item.get("recurringEventId"))
                found.append(_Found(ask, event.title, event=event, once=once))
                continue
            if ask.op in TASK_OPS and read.split_ref(ask.record)[1] in moving:
                return MOVE_AND_CHANGE
            raw = read.read_task(ctx.account, ask.record, deadline)
            if raw is None or raw.get("deleted"):
                missing.append(ask.title or ask.record)
                continue
            task = read.task_of(raw)
            if ask.op in TASK_OPS and task.parent is not None and task.parent in moving:
                return MOVE_AND_CHANGE
            found.append(_Found(ask, task.title, task=task))
    except errors.SignInAgain as error:
        raise errors.SignInAgain(SIGN_IN_CHANGE) from error
    return found, missing


def _moves(
    ctx: Ctx, moves: list[_Ask], lists: list[read.TaskList], deadline: float
) -> tuple[list[_Found], list[str]] | str:
    """Перечитати задачі, які переносять (`task_move`, картка 36ж; architecture 2.6 «Перенести задачу в інший
    список», 9.2 П20): одним `read_tasks` на кожен список, звідки (за посиланням `id`; голий id — список задач);
    задачі там немає (чи `id` немає) — назва в «Не знайшов»; списку, звідки, немає серед `lists` — так само «Не
    знайшов», без `read_tasks` (картка 36й: досі це давало збій усього ходу). Список, куди, — з `lists` (прочитано раз на пропозицію)
    через `find_list`, без назви чи «список задач» — список задач: немає — помилка моделі «такого списку немає»,
    задача вже в ньому — «задача вже в цьому списку» (обидві без назв). Однакові — одна; підзадача, чия батьківська
    теж переноситься, свого рядка не має: Google переносить її разом з батьківською (П20, `docs/facts.md`)."""
    default = next((one for one in lists if one.default), None)
    if default is None:
        raise errors.GoogleFailed("task lists: немає @default")
    read_from: dict[str | None, dict[str, read.Task]] = {}
    found: list[_Found] = []
    missing: list[str] = []
    for ask in moves:
        if not ask.record:
            missing.append(ask.title)
            continue
        source = read.split_ref(ask.record)[0]
        if source is not None and all(one.id != source for one in lists):
            missing.append(ask.title or ask.record)
            continue
        if source not in read_from:
            read_from[source] = {task.id: task for task in read.read_tasks(ctx.account, deadline, list_id=source)}
        task = read_from[source].get(ask.record)
        if task is None:
            missing.append(ask.title or ask.record)
            continue
        plain = not ask.list or list_key(ask.list) == DEFAULT_LIST_NAME
        target = default if plain else read.find_list(lists, ask.list)
        if target is None:
            return f"{TASK_MOVE}: такого списку немає"
        if target.id == (source or default.id):
            return f"{TASK_MOVE}: задача вже в цьому списку"
        if all(one.ask.record != ask.record for one in found):
            found.append(_Found(ask, task.title, task=task, target=target))
    moving = {read.split_ref(one.ask.record) for one in found}
    kept = [
        one
        for one in found
        if one.task is None
        or one.task.parent is None
        or (read.split_ref(one.ask.record)[0], one.task.parent) not in moving
    ]
    return kept, missing


def _steps(
    checked: list[_Add],
    taken: list[read.Event],
    open_tasks: list[read.Task],
    found: list[_Found],
    now: datetime,
    zone: str,
    targets: dict[str, _Target] | None = None,
) -> list[dict[str, Any]] | str:
    """Кроки питання: крок 0 — додавання й зміни (один рядок — «…?», більше — рядки з крапкою й «Записати?»), далі
    по кроку на кожне видалення й «виконано»; `state` першого — `shown`, наступних — порожній. Зміна, яка нічого не
    міняє чи веде в минуле, — причина рядком. `targets` — названі списки задач (`_targets`, картка 36б)."""
    changes = [one for one in found if one.ask.op not in (*STEP_OPS, TASK_MOVE)]
    singles = [one for one in found if one.ask.op in STEP_OPS]
    rows: list[tuple[list[str], list[str]]] = []
    change_ops: list[dict[str, Any]] = []
    problems: list[str] = []
    for one in changes:
        described = _change(one, now, zone)
        if isinstance(described, str):
            problems.append(described)
            continue
        main, extra, op = described
        rows.append((main, extra))
        change_ops.append(op)
    if problems:
        return "; ".join(problems)
    move_rows, move_ops = _move_rows([one for one in found if one.ask.op == TASK_MOVE])
    rows.extend(move_rows)
    change_ops.extend(move_ops)
    steps: list[dict[str, Any]] = []
    if checked or rows:
        text, ops = _first_step(checked, taken, open_tasks, rows, zone, targets or {})
        steps.append({"verb": WRITING_VERB, "text": text, "ops": [*ops, *change_ops], "state": SHOWN})
    for k, one in enumerate(singles, start=1):
        text = _single_text(one, k, len(singles), zone)
        verb = texts.MARKING.text if one.ask.op == TASK_COMPLETE else texts.DELETING.text
        op = _change_op(one, one.name, line=text)
        steps.append({"verb": verb, "text": text, "ops": [op], "state": "" if steps else SHOWN})
    return steps


def _first_step(
    checked: list[_Add],
    taken: list[read.Event],
    open_tasks: list[read.Task],
    rows: list[tuple[list[str], list[str]]],
    zone: str,
    targets: dict[str, _Target],
) -> tuple[str, list[dict[str, Any]]]:
    """Текст і операції додавань кроку 0 (рядки змін — `rows`: головні рядки й рядок-додаток після них)."""
    ops: list[dict[str, Any]] = []
    if checked:
        lines, ops = _describe(checked, taken, open_tasks, zone, alone=not rows, targets=targets)
        if not rows:
            return lines[0] if len(lines) == 1 else (" " if len(lines) == 3 else "\n").join(lines), ops
        lines = lines[:-1]
    else:
        lines = []
    if not checked and len(rows) == 1 and len(rows[0][0]) == 1:
        main, extra = rows[0]
        return " ".join([f"{main[0]}?", *extra]), ops
    for main, extra in rows:
        lines.extend(f"{line}." for line in main)
        lines.extend(extra)
    return "\n".join([*lines, texts.ASK_WRITE.text]), ops


def _change(one: _Found, now: datetime, zone: str) -> tuple[list[str], list[str], dict[str, Any]] | str:
    """Рядки однієї зміни (дати — `clock.day_words`) і її операція: перенести й перейменувати подію (повторювана —
    «лише цього разу (<день>, <ГГ:ХХ>)», змінюється одне входження), змінити назву й термін задачі, поставити задачу
    в календар («Зі списку задач вона зникне.»). Нічого не змінюється — причина рядком."""
    ask, name = one.ask, one.name
    tz = ZoneInfo(zone)
    rename = ask.title if ask.title and ask.title != name else None
    main: list[str] = []
    if ask.op == CALENDAR_UPDATE and one.event is not None:
        event = one.event
        start = ask.start
        end = ask.end or (start + (event.end - event.start) if start is not None else None)
        day, time = _day_and_time(event.start, zone)
        if start is not None and end is not None and (start, end) != (event.start, event.end):
            was = f"{cards.day_and_month(event.start.astimezone(tz).date())}, {event.start.astimezone(tz):%H:%M}"
            to = f"{clock.day_words(start, zone)}, {start:%H:%M}"
            moved = texts.MOVE_ONCE if one.once else texts.MOVE
            main.append(moved.text.format(title=name, was=was, to=to, day=day, time=time))
        else:
            start = end = None
        if rename:
            renamed = texts.RENAME_ONCE if one.once else texts.RENAME
            main.append(renamed.text.format(title=name, to=rename, day=day, time=time))
        if not main:
            return f"{ask.op} «{name}»: нічого не змінюється — назви новий start чи нову title"
        return main, [], _change_op(one, rename or name, "\n".join(main), start=start, end=end)
    if ask.op == TASK_UPDATE and one.task is not None:
        task = one.task
        due = ask.due if ask.due is not None and ask.due != task.due else None
        if due is not None:
            to = _date_words(due)
            if task.due is None:
                main.append(texts.SET_DUE.text.format(title=name, to=to))
            else:
                main.append(texts.MOVE_DUE.text.format(title=name, was=cards.day_and_month(task.due), to=to))
        if rename:
            main.append(texts.RENAME.text.format(title=name, to=rename))
        if not main:
            return f"{ask.op} «{name}»: нічого не змінюється — назви нову title чи due"
        return main, [], _change_op(one, rename or name, "\n".join(main), due=due)
    start = ask.start
    if start is None:
        return f"{ask.op} «{name}»: потрібен start"
    end = ask.end or start + EVENT_LENGTH
    line = texts.TO_EVENT.text.format(title=name, to=f"{clock.day_words(start, zone)}, {start:%H:%M}")
    return [line], [texts.TO_EVENT_GONE.text], _change_op(one, name, line, start=start, end=end)


def _move_rows(moves: list[_Found]) -> tuple[list[tuple[list[str], list[str]]], list[dict[str, Any]]]:
    """Рядки й операції перенесень кроку 0 (картка 36ж; architecture 2.6 «Перенести задачу в інший список», 3.2
    рядок `task_move`): рядок на кожен список, куди, — «Перенести у список «<назва з Google>»: «…», «…»», одна
    задача — «Перенести «<назва з Google>» у список «…»», у список задач — «у список задач». Операція: `id` —
    посилання там, звідки, `title` і `was` — назва з Google, `list` — id списку, куди, `list_title` — його назва з
    Google (у список задач — без ключа), `line` — рядок однієї задачі, `result` None."""
    groups: dict[str, tuple[read.TaskList, list[_Found]]] = {}
    for one in moves:
        if one.target is not None:
            groups.setdefault(one.target.id, (one.target, []))[1].append(one)
    rows: list[tuple[list[str], list[str]]] = []
    ops: list[dict[str, Any]] = []
    for target, group in groups.values():
        rows.append(([_move_line(target, [one.name for one in group])], []))
        for one in group:
            op = {**_change_op(one, one.name, _move_line(target, [one.name])), "list": target.id}
            if not target.default:
                op["list_title"] = target.title
            ops.append(op)
    return rows, ops


def _move_line(target: read.TaskList, names: Sequence[str]) -> str:
    """Рядок перенесення в список `target` (без крапки й «?» — їх ставить `_first_step`)."""
    if len(names) == 1:
        one = texts.MOVE_ONE_TO_TASKS if target.default else texts.MOVE_ONE_TO_LIST
        return one.text.format(title=names[0], list=target.title)
    many = texts.MOVE_TO_TASKS if target.default else texts.MOVE_TO_LIST
    return many.text.format(list=target.title, titles=", ".join(f"«{name}»" for name in names))


def _single_text(one: _Found, k: int, n: int, zone: str) -> str:
    """Питання кроку видалення чи «виконано»: один такий крок — «Видалити задачу «X»?», «Видалити подію «X»
    (<день тижня>, <ГГ:ХХ>)?», «Позначити «X» виконаною?»; кілька — з лічбою «(k з n)»; входження повторюваної
    події — «лише цього разу (<день>, <ГГ:ХХ>)»; список (картка 36е) — лише «Видалити список «X»? Задач у ньому:
    N.», без лічби: видалення списку — єдиний крок свого питання (`propose`; 2.6 «Видалити список», 4.9 п. 1,
    картка 36є)."""
    name = one.name
    if one.ask.op == LIST_DELETE:
        return texts.DELETE_LIST.text.format(list=name, count=one.count)
    if one.ask.op == TASK_COMPLETE:
        if n == 1:
            return texts.COMPLETE.text.format(title=name)
        return texts.COMPLETE_COUNTED.text.format(title=name, k=k, n=n)
    if one.ask.op == CALENDAR_DELETE and one.event is not None:
        day, time = _day_and_time(one.event.start, zone)
        if n == 1:
            deleted = texts.DELETE_EVENT_ONCE if one.once else texts.DELETE_EVENT
            return deleted.text.format(title=name, day=day, time=time)
        if one.once:
            return texts.DELETE_ONCE_COUNTED.text.format(title=name, day=day, time=time, k=k, n=n)
        return texts.DELETE_COUNTED.text.format(title=name, k=k, n=n)
    if n == 1:
        return texts.DELETE_TASK.text.format(title=name)
    return texts.DELETE_COUNTED.text.format(title=name, k=k, n=n)


def _change_op(
    one: _Found,
    title: str,
    line: str,
    start: datetime | None = None,
    end: datetime | None = None,
    due: date | None = None,
) -> dict[str, Any]:
    """Операція кроку для запису з id (3.2): `title` — назва після зміни, `was` — назва з Google зараз (урок 21);
    час — ISO UTC, термін — `YYYY-MM-DD`, порожній `result`."""
    return {
        "op": one.ask.op,
        "id": one.ask.record,
        "title": title,
        "was": one.name,
        "start": start.astimezone(UTC).isoformat() if start else None,
        "end": end.astimezone(UTC).isoformat() if end else None,
        "due": due.isoformat() if due else None,
        "line": line,
        "result": None,
    }


def _day_and_time(moment: datetime, zone: str) -> tuple[str, str]:
    """(«середа», «08:00») у поясі людини."""
    return clock.day_words(moment, zone).split(", ", 1)[0], f"{moment.astimezone(ZoneInfo(zone)):%H:%M}"


def _date_words(day: date) -> str:
    """Дата терміну задачі словами: «понеділок, 21 грудня»."""
    return clock.day_words(datetime(day.year, day.month, day.day, 12, tzinfo=UTC), "UTC")


def proposal(question: dict[str, Any]) -> bool:
    """Питання з `propose_changes` (у поточному кроці є додавання, і задача в список за назвою — картка 36б) — для
    «Добре, нічого не записую.» і «Не записано.» (картка 26)."""
    steps = question.get("steps") or []
    cursor = int(question.get("cursor") or 0)
    ops = (steps[cursor].get("ops") or []) if 0 <= cursor < len(steps) else []
    return any(op.get("op") in WRITE_ADD_OPS for op in ops)


def shown_text(question: dict[str, Any], state: str) -> str:
    """Текст елемента питання в стані `state`: текст поточного кроку; пропозиція в стані `expired` — під ним
    рядок «Не записано.» (J-5 S3, AC-12; картка 26)."""
    text = step_text(question)
    if state == EXPIRED and proposal(question):
        return f"{text}\n{texts.NOT_WRITTEN.text}"
    return text


def _check(change: dict[str, Any], tz: ZoneInfo, now: datetime) -> _Add | _Ask | str:
    """Перевірка до показу (старий `_check`): відома операція, є назва, у події є `start`, дати розбираються; день
    без години — задача з терміном (Є-14); без кінця — +60 хв; кінець не пізніше початку, день до сьогодні чи
    година сьогодні, що вже минула, — причина рядком. Зміни, видалення й «виконано» — `_check_change`. `list_add`
    (картка 36д) — потрібна `title`, назва списку; `task_add` з `list`, чия `title` дорівнює `list` за `list_key`, —
    теж порожній список, без цієї задачі (2.6 «Порожній список»)."""
    op = str(change.get("op") or "")
    if op not in OPS:
        return f"невідома операція {op!r}: лише {', '.join(OPS)}"
    if op not in (*ADD_OPS, LIST_ADD):
        return _check_change(op, change, tz, now)
    title = str(change.get("title") or "").strip()
    if not title:
        return f"{op}: потрібна title" + (" — назва списку, як сказала людина" if op == LIST_ADD else "")
    if op == LIST_ADD:
        return _Add(LIST_ADD, title)
    today = now.date()
    if op == TASK_ADD:
        named = str(change.get("list") or "").strip()
        if named and list_key(title) == list_key(named):
            # задача з назвою свого списку — лише порожній список, без цієї задачі (2.6 «Порожній список», 36д)
            return _Add(LIST_ADD, named)
        raw_due = str(change.get("due") or "").strip()
        try:
            due = date.fromisoformat(raw_due) if raw_due else None
        except ValueError:
            return f"{op} «{title}»: due {raw_due!r} — не дата YYYY-MM-DD"
        if due is not None and due < today:
            return f"{op} «{title}»: {due.isoformat()} уже минуло — спитай «На коли «{title}»?»"
        return _Add(op, title, due=due, list=named or None)
    raw_start = str(change.get("start") or "").strip()
    if not raw_start:
        return f"{op} «{title}»: потрібен start"
    raw_end = str(change.get("end") or "").strip()
    try:
        if "T" not in raw_start:
            day = date.fromisoformat(raw_start)
            if day < today:
                return f"{op} «{title}»: {day.isoformat()} уже минуло — спитай «На коли «{title}»?»"
            return _Add(TASK_ADD, title, due=day, no_hour=True)
        start = _local(raw_start, tz)
        end = _local(raw_end, tz) if raw_end else start + EVENT_LENGTH
    except ValueError:
        return f"{op} «{title}»: start і end — місцевий час YYYY-MM-DDTHH:MM"
    if end <= start:
        return f"{op} «{title}»: end не пізніше start"
    if start.date() < today:
        return f"{op} «{title}»: {start.date().isoformat()} уже минуло — спитай «На коли «{title}»?»"
    if start < now:
        return f"{start:%H:%M} сьогодні вже минула — спитай «На коли «{title}»?»"
    return _Add(op, title, start=start, end=end)


def _check_change(op: str, change: dict[str, Any], tz: ZoneInfo, now: datetime) -> _Ask | str:
    """Перевірка зміни до перечитування (картка 26а): є `id` чи хоч `title`; `start`/`end` — місцевий час з годиною
    (у `calendar_update` і `task_to_event`), `due` — дата (у `task_update`); є що змінювати; кінець пізніше початку;
    не в минуле — причина рядком. `list_delete` (картка 36е) — потрібна `title`, назва списку з `lists`; `id` не
    береться (список Згода знайде за назвою). `task_move` (картка 36ж) — потрібен `id` (без нього, з `title`, —
    «Не знайшов»); `list` — назва списку, куди (порожня — список задач)."""
    record = str(change.get("id") or "").strip()
    title = str(change.get("title") or "").strip()
    if op == LIST_DELETE:
        if not title:
            return f"{op}: потрібна title — назва списку точно з lists (tasks_list)"
        return _Ask(op, "", title)
    if op == TASK_MOVE:
        if not record and not title:
            return f"{op}: потрібен id задачі з tasks_list того списку, звідки переносиш"
        return _Ask(op, record, title, list=str(change.get("list") or "").strip())
    if not record and not title:
        return f"{op}: потрібен id зі щойно прочитаного (calendar_list, tasks_list) або title"
    raw_start = str(change.get("start") or "").strip() if op in (CALENDAR_UPDATE, TASK_TO_EVENT) else ""
    raw_end = str(change.get("end") or "").strip() if op in (CALENDAR_UPDATE, TASK_TO_EVENT) else ""
    raw_due = str(change.get("due") or "").strip() if op == TASK_UPDATE else ""
    named = f"{op} «{title or record}»"
    try:
        if (raw_start and "T" not in raw_start) or (raw_end and "T" not in raw_end):
            raise ValueError("без години")
        start = _local(raw_start, tz) if raw_start else None
        end = _local(raw_end, tz) if raw_end else None
    except ValueError:
        return f"{named}: start і end — місцевий час YYYY-MM-DDTHH:MM"
    try:
        due = date.fromisoformat(raw_due) if raw_due else None
    except ValueError:
        return f"{named}: due {raw_due!r} — не дата YYYY-MM-DD"
    if op == TASK_TO_EVENT and start is None:
        return f"{named}: потрібен start — день і година"
    if op == CALENDAR_UPDATE and start is None and end is not None:
        return f"{named}: end без start — назви й start"
    if op == CALENDAR_UPDATE and start is None and not title:
        return f"{named}: нічого змінювати — назви новий start чи нову title"
    if op == TASK_UPDATE and due is None and not title:
        return f"{named}: нічого змінювати — назви нову title чи due"
    if start is not None and end is not None and end <= start:
        return f"{named}: end не пізніше start"
    if start is not None and start < now:
        return f"{named}: {start:%Y-%m-%d %H:%M} уже минуло — спитай «На коли «{title or record}»?»"
    if due is not None and due < now.date():
        return f"{named}: {due.isoformat()} уже минуло — спитай «На коли «{title or record}»?»"
    return _Ask(op, record, title, start=start, end=end, due=due)


def _describe(
    checked: list[_Add],
    taken: list[read.Event],
    open_tasks: list[read.Task],
    zone: str,
    alone: bool = True,
    targets: dict[str, _Target] | None = None,
) -> tuple[list[str], list[dict[str, Any]]]:
    """Рядки питання (старий `_describe`, форма J-5 S3) і операції кроку. Події — рядком кожна, під нею «У цей
    час уже є «…».» на кожну зайняту подію, що з нею перетинається; задачі — одним рядком «Без часу: …» (термін —
    після своєї назви); один лише день без години (`alone` — без змін у кроці) — «Записати в список задач до
    <день>, без години?» (Є-14). Задачі названих списків (`targets`, картка 36б) — після «Без часу: …» рядком
    кожного списку: «У список «<назва з Google>»: …» чи «Новий список «<як сказала людина>»: …», частини — як у
    «Без часу». Порожні списки (`list_add`, картка 36д) — після рядків названих списків рядком «Новий список «…».»
    кожен; сам — «Пропоную: Новий список «…». Записати?» (2.6 «Порожній список»)."""
    sole = checked[0]
    if alone and len(checked) == 1 and sole.no_hour and sole.due is not None:
        line = texts.TASK_NO_HOUR.text.format(day=cards.day_and_month(sole.due))
        return [line], [_op(sole, line, open_tasks)]
    rows: list[str] = []
    ops: list[dict[str, Any]] = []
    fragments: list[str] = []
    tasks: list[_Add] = []
    listed: dict[str, list[_Add]] = {}
    empties: list[_Add] = []
    for add in checked:
        if add.op == LIST_ADD:
            empties.append(add)
            continue
        if add.list and targets and list_key(add.list) in targets:
            listed.setdefault(list_key(add.list), []).append(add)
            continue
        if add.start is None or add.end is None:
            fragments.append(_fragment(add))
            tasks.append(add)
            continue
        start, end = add.start, add.end
        line = texts.EVENT_LINE.text.format(
            day=clock.day_words(start, zone), start=f"{start:%H:%M}", end=f"{end:%H:%M}", title=add.title
        )
        rows.append(line)
        rows.extend(
            texts.BUSY.text.format(title=event.title) for event in taken if event.start < end and event.end > start
        )
        ops.append(_op(add, line, open_tasks))
    if fragments:
        rows.append(texts.NO_TIME_LINE.text.format(titles=", ".join(fragments)))
        ops.extend(_op(add, texts.NO_TIME_LINE.text.format(titles=_fragment(add)), open_tasks) for add in tasks)
    for key, adds in listed.items():
        target = (targets or {})[key]
        new = target.id is None
        rows.append(list_line(target.title, [_fragment(add) for add in adds], new))
        ops.extend(_list_op(add, target, list_line(target.title, [_fragment(add)], new)) for add in adds)
    for add in empties:
        line = texts.EMPTY_LIST_LINE.text.format(list=add.title)
        rows.append(line)
        ops.append(_empty_list_op(add, line))
    return [texts.PROPOSE.text, *rows, texts.ASK_WRITE.text], ops


def list_line(title: str, fragments: Sequence[str], new: bool) -> str:
    """Рядок названого списку (картка 36б): «У список «…»: …» чи (`new`) «Новий список «…»: …»."""
    line = texts.NEW_LIST_LINE if new else texts.LIST_LINE
    return line.text.format(list=title, titles=", ".join(fragments))


def op_fragment(op: dict[str, Any]) -> str:
    """Частина рядка задачі з рядка питання (`title`, `due`) — та сама, що `_fragment`."""
    raw_due = op.get("due")
    return _fragment_of(str(op.get("title") or ""), date.fromisoformat(str(raw_due)) if raw_due else None)


def _fragment(add: _Add) -> str:
    """Задача в рядку «Без часу: …»: назва, з терміном — «назва (до 24 грудня)»."""
    return _fragment_of(add.title, add.due)


def _fragment_of(title: str, due: date | None) -> str:
    if due is None:
        return title
    return texts.TASK_DUE.text.format(title=title, day=cards.day_and_month(due))


def _list_op(add: _Add, target: _Target, line: str) -> dict[str, Any]:
    """Рядок задачі в список за назвою (3.2): `list_task_add`, `list` — id списку (None — ще не створено),
    `list_title`, `existed` — відкриті задачі цього списку з тією самою назвою (у новому — порожній)."""
    op = _op(add, line, target.open)
    return {**op, "op": LIST_TASK_ADD, "list": target.id, "list_title": target.title}


def _empty_list_op(add: _Add, line: str) -> dict[str, Any]:
    """Рядок порожнього списку (картка 36д; architecture 3.2): `list_add`, `title` і `list_title` — назва, як сказала
    людина, `list` — None (id списку Згода поставить після «Так»), порожній `result`."""
    return {"op": LIST_ADD, "title": add.title, "list_title": add.title, "list": None, "line": line, "result": None}


def _op(add: _Add, line: str, open_tasks: list[read.Task]) -> dict[str, Any]:
    """Операція кроку (3.2): час — ISO UTC, термін — `YYYY-MM-DD`, порожній `result`; у задачі — `existed`: id
    відкритих задач з тією самою назвою («Запис у Google»)."""
    op: dict[str, Any] = {
        "op": add.op,
        "title": add.title,
        "start": add.start.astimezone(UTC).isoformat() if add.start else None,
        "end": add.end.astimezone(UTC).isoformat() if add.end else None,
        "due": add.due.isoformat() if add.due else None,
        "line": line,
        "result": None,
    }
    if add.op == TASK_ADD:
        op["existed"] = [task.id for task in open_tasks if task.title == add.title]
    return op


def _local(value: str, tz: ZoneInfo) -> datetime:
    """Місцевий час людини `YYYY-MM-DDTHH:MM` (з поясом — переведений у її пояс)."""
    moment = datetime.fromisoformat(value)
    return moment.astimezone(tz) if moment.tzinfo else moment.replace(tzinfo=tz)


def _moment(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    try:
        moment = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)
