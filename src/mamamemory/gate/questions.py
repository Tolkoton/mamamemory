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
`_describe` у `src/mamamemory/lead.py` гілки `backup/before-rewrite-2026-12-17`; поки лише `calendar_add` і
`task_add`.

Не робить: нічого не пише в папки й Google; згоди не приймає (це `consent.py`) і не записує (це `apply.py`).
"""

import secrets
from collections.abc import Sequence
from dataclasses import dataclass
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


def build(
    account: Account,
    talk: str,
    turn: str,
    steps: list[dict[str, Any]],
    actions: Sequence[dict[str, Any]] = ACTIONS,
) -> dict[str, Any]:
    """Пише `questions/{id}` (id — 32 hex) у стані `shown` і id у `talks/{talk}.live`; повертає елемент
    `question` у стані `live` з діями й текстом першого кроку. Без дії `no` — `NoWayOut`, нічого не написано.
    Одне живе питання на розмову: попереднє `shown` стає `replaced` (а старше 10 хвилин — `expired`)."""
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
    return item(question_id, "live", text, [dict(action) for action in actions])


def item(question_id: str, state: str, text: str, actions: list[dict[str, Any]]) -> dict[str, Any]:
    """Елемент питання у відповіді ходу (форма «Хід і відповідь»)."""
    return {"id": question_id, "kind": "question", "state": state, "text": text, "actions": actions, "speech": text}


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


def material_item(found: Material) -> dict[str, Any]:
    """Елемент `m:{id}`: `pending` з `asked=create` — «Так» і «Ні», з `asked=which` — «Не треба»; матеріал не
    `pending` — `state=done` без дій."""
    question_id = MATERIAL + found.material_id
    if found.state != PENDING:
        return item(question_id, DONE, material_text(found), [])
    actions = [dict(SKIP)] if found.asked == WHICH else [dict(action) for action in ACTIONS]
    return item(question_id, "live", material_text(found), actions)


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
"""Операції `propose_changes`, які Згода поки приймає (картка 26; решта — картка 26а)."""
EVENT_LENGTH = timedelta(minutes=60)
"""Подія без названого кінця — 60 хвилин («3 так» [власник, 2026-11-27]; essence E-32)."""
SIGN_IN_WRITE = "записати"
"""Дія в «Щоб записати, увійди знову.» (essence E-06; J-5 S9)."""
NOTE_PROPOSED = "Нічого не записано: застосунок чекає «так» людини."
"""Примітка моделі після показу пропозиції — дослівно з `_propose` старого `lead.py`."""


@dataclass(frozen=True)
class _Add:
    """Перевірена пропозиція: подія (`start`, `end` — aware у поясі людини) чи задача (`due` — дата чи None);
    `no_hour` — `calendar_add` з днем без години, що став задачею з терміном (Є-14)."""

    op: str
    title: str
    start: datetime | None = None
    end: datetime | None = None
    due: date | None = None
    no_hour: bool = False


def propose(ctx: Ctx, changes: Sequence[Any]) -> dict[str, Any]:
    """Пропозиція моделі `propose_changes` → одне питання «Записати?» на всі додавання: перевірка до показу
    (помилка — `{"error"}` моделі, нічого не збережено), читання календаря на час подій (лише зайнятий час —
    `read.busy`) і відкритих задач (`existed`), рядки в поясі розмови (`ctx.zone`), `questions/{id}` через `build`,
    елемент питання — у `ctx.items`. 401 Google — `SignInAgain("записати")`."""
    if not changes:
        return {"error": "порожня пропозиція: changes — щонайменше одна подія чи задача"}
    tz = ZoneInfo(ctx.zone)
    now = clock.now(ctx.zone)
    checked: list[_Add] = []
    problems: list[str] = []
    for change in changes:
        found = _check(change if isinstance(change, dict) else {}, tz, now)
        if isinstance(found, str):
            problems.append(found)
        else:
            checked.append(found)
    if problems:
        return {"error": "; ".join(problems)}
    deadline = cards.monotonic_deadline(ctx.turn_deadline)
    events = [add for add in checked if add.op == CALENDAR_ADD]
    try:
        taken: list[read.Event] = []
        if events:
            low = min(add.start for add in events if add.start is not None)
            high = max(add.end for add in events if add.end is not None)
            taken = read.busy(read.read_events(ctx.account, low, high, deadline))
        open_tasks = read.read_tasks(ctx.account, deadline) if len(events) < len(checked) else []
    except errors.SignInAgain as error:
        raise errors.SignInAgain(SIGN_IN_WRITE) from error
    lines, ops = _describe(checked, taken, open_tasks, ctx.zone)
    text = lines[0] if len(lines) == 1 else (" " if len(lines) == 3 else "\n").join(lines)
    step = {"verb": WRITING_VERB, "text": text, "ops": ops, "state": SHOWN}
    shown = build(ctx.account, ctx.talk, ctx.turn, [step])
    ctx.items.append(shown)
    return {"shown_to_user": lines, "written": False, "note": NOTE_PROPOSED}


def proposal(question: dict[str, Any]) -> bool:
    """Питання з `propose_changes` (у поточному кроці є додавання) — для «Добре, нічого не записую.» і «Не
    записано.» (картка 26)."""
    steps = question.get("steps") or []
    cursor = int(question.get("cursor") or 0)
    ops = (steps[cursor].get("ops") or []) if 0 <= cursor < len(steps) else []
    return any(op.get("op") in ADD_OPS for op in ops)


def shown_text(question: dict[str, Any], state: str) -> str:
    """Текст елемента питання в стані `state`: текст поточного кроку; пропозиція в стані `expired` — під ним
    рядок «Не записано.» (J-5 S3, AC-12; картка 26)."""
    text = step_text(question)
    if state == EXPIRED and proposal(question):
        return f"{text}\n{texts.NOT_WRITTEN.text}"
    return text


def _check(change: dict[str, Any], tz: ZoneInfo, now: datetime) -> _Add | str:
    """Перевірка до показу (старий `_check`): відома операція, є назва, у події є `start`, дати розбираються; день
    без години — задача з терміном (Є-14); без кінця — +60 хв; кінець не пізніше початку, день до сьогодні чи
    година сьогодні, що вже минула, — причина рядком."""
    op = str(change.get("op") or "")
    if op not in ADD_OPS:
        return f"невідома операція {op!r}: поки лише {CALENDAR_ADD} і {TASK_ADD}"
    title = str(change.get("title") or "").strip()
    if not title:
        return f"{op}: потрібна title"
    today = now.date()
    if op == TASK_ADD:
        raw_due = str(change.get("due") or "").strip()
        try:
            due = date.fromisoformat(raw_due) if raw_due else None
        except ValueError:
            return f"{op} «{title}»: due {raw_due!r} — не дата YYYY-MM-DD"
        if due is not None and due < today:
            return f"{op} «{title}»: {due.isoformat()} уже минуло — спитай «На коли «{title}»?»"
        return _Add(op, title, due=due)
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


def _describe(
    checked: list[_Add], taken: list[read.Event], open_tasks: list[read.Task], zone: str
) -> tuple[list[str], list[dict[str, Any]]]:
    """Рядки питання (старий `_describe`, форма J-5 S3) і операції кроку. Події — рядком кожна, під нею «У цей
    час уже є «…».» на кожну зайняту подію, що з нею перетинається; задачі — одним рядком «Без часу: …» (термін —
    після своєї назви); один лише день без години — «Записати в список задач до <день>, без години?» (Є-14)."""
    sole = checked[0]
    if len(checked) == 1 and sole.no_hour and sole.due is not None:
        line = texts.TASK_NO_HOUR.text.format(day=cards.day_and_month(sole.due))
        return [line], [_op(sole, line, open_tasks)]
    rows: list[str] = []
    ops: list[dict[str, Any]] = []
    fragments: list[str] = []
    tasks: list[_Add] = []
    for add in checked:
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
    return [texts.PROPOSE.text, *rows, texts.ASK_WRITE.text], ops


def _fragment(add: _Add) -> str:
    """Задача в рядку «Без часу: …»: назва, з терміном — «назва (до 24 грудня)»."""
    if add.due is None:
        return add.title
    return texts.TASK_DUE.text.format(title=add.title, day=cards.day_and_month(add.due))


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
