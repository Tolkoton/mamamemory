"""Планування задач (S3 F1 → several-tasks F2): розбір, короткі питання, показ одного плану, «так» → події.

Без FastAPI. Залежності — параметрами. Чернетка одна на акаунт (`DRAFT_PATH`) зі списком задач; переходи —
`plan.decide` у `store.transact`. Одна задача F1 — список з однієї. F2: межі часу, пріоритети, Tasks, правки
показаного плану голосом (`answer_plan`). Не робить: переїзду записаних подій, кількох правок за раз.
"""

import hashlib
import json
import re
import unicodedata
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal, cast
from zoneinfo import ZoneInfo

from mamamemory import matching, trace
from mamamemory.access import Session
from mamamemory.config import Config
from mamamemory.errors import LoginExpired, MissingScopes
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_work import Event, GoogleWork, event_id
from mamamemory.integrations.store import Store
from mamamemory.planning import plan
from mamamemory.planning import schedule as schedule  # показ запланованого — `planning.schedule`
from mamamemory.planning.placement import Interval, Limits, Placement, TaskSpec, _ceil_step, place_many
from mamamemory.replies import PlanView, Question, Reply

DRAFT_PATH = "plans/current"
TASK_ID = "t1"
HORIZON = timedelta(days=7)
STALE_AFTER = timedelta(hours=24)
CLOCK_TIME = re.compile(r"(?:(?:о|об|в|на)\s+)?(?P<hours>\d{1,2})[:.](?P<minutes>\d{2})")
"""Гола година з необов'язковим «о», «об», «в», «на» (when-answer-all)."""
REQUEST_VERBS = ("додай", "додати", "додайте", "додавай")  # [тех] нове прохання — не відповідь

ASK_DURATION = "Скільки часу це займе?"
WRITTEN_TEXT = "Записала в календар."
TASKS_LATER = "Ці задачі запишу в список задач пізніше."
PARTLY_WRITTEN = "Записано не повністю — ось решта:"
NOT_UNDERSTOOD = "Не зрозуміла задачу, скажіть ще раз."
NOT_ACTUAL = "Це питання вже не актуальне."
NO_FREE_TIME = "Не знайшла вільного часу цього тижня."
NAMED_OUTSIDE = "Цей час уже минув або він далі ніж за тиждень."
ALREADY_WRITTEN = "Цей план уже записано."
WRITING_NOW = "Записую, хвилинку."
SIGN_IN_AGAIN = "Щоб показати план, увійди знову."
PLAN_SHOWN = "План уже показано — натисніть «так» під ним."
ASK_PRIORITIES = "Що з цього найважливіше?"
CHOOSE_TIMED = "Назвіть і ті, що поставити на час."
TO_TASKS = "Задачі без часу — у списку задач: {}."
BUSY_AT = "У цей час уже є {}."
PLAN_WRITTEN = "План записано."
NO_WEEK_TASKS = "Задач на тиждень немає — скажіть, що треба зробити."
ASK_WHICH_TASK = "Яку задачу додати?"
ADD_REQUEST_WORDS = frozenset(
    "додай додати додайте додавай таску таск задачу завдання справу нову ще одну будь ласка".split()
)
PLAN_REQUEST_WORDS = frozenset(
    "що в у мене мені мої мій які який на цей цьому цього наступний наступного весь цілий давай "
    "дні днів два три і а ще є маю буде".split()
)
ADD_DEFAULT_MIN = 60  # PROVISIONAL — owner ratification pending (add-simply)
ASK_LIMITS_FIRST = "Коли ви взагалі можете робити задачі? Наприклад: будні з дев'ятої до шостої."
LIMITS_PATH = "planning/limits"
NOT_UNDERSTOOD_EDIT = "Не зрозуміла правку. Скажіть, що змінити: час, назву чи прибрати."
CANNOT_CHANGE = (
    "Не виходить змінити. «так» — записати, як є: {}; «ні» — нічого не записувати, і скажіть усе заново."
)
DECLINED_TEXT = "Добре, нічого не записую."
GIVE_UP_TEXT = "Добре, нічого не записую. Скажіть усе заново."
PLAN_YES = frozenset({"так", "да", "записуй", "так записуй"})
PLAN_NO = frozenset({"ні", "не треба", "не", "стоп", "ні не треба", "нічого", "скасуй", "відміни"})
"""Слова відмови під пропозицією; «ні» — ще й текст кнопки «ні» сторінки (`message.js` `noButton`)."""
PLAN_REPEAT = frozenset({"що", "повтори", "ще раз", "не почула"})
WHEN_NO = frozenset({"не треба", "ні", "нічого", "скасуй", "відміни", "скасувати", "стоп"})
"""Відмова під «Коли…?» і «Яку задачу додати?» (when-exits); «скасувати» — і кнопка «Скасувати»."""
WHEN_YES = frozenset({"так"})
WHEN_REPEAT = frozenset({"що", "повтори", "яку саме", "зачекай", "ще раз"})
WHEN_EXAMPLE = "Скажіть день і годину, наприклад «у п'ятницю о десятій»."
OFFER_UNTIMED = "Записати без часу, у список задач?"
OFFER_DAY = "Записати в список задач до {}, без години?"
PAST_TODAY = "{} сьогодні вже минула. На коли «{}»?"
CANCEL_CHOICES = ["Скасувати"]
YES_NO_CHOICES = ["так", "ні"]
PLAN_EMPTY = "План порожній — нічого записувати."
EDIT_KINDS = ("move", "not_before", "remove", "untimed", "end", "duration", "rename", "merge", "split")
YES_WORDS = frozenset({"так", "да", "добре", "давай", "ок", "окей", "записуй", "запиши", "записуйте", "а"})
YES_CORE = frozenset({"так", "да", "записуй", "запиши", "записуйте"})
PLAN_OPS = (
    "Для edit: number — номер рядка (один рядок — 1); op — move (інший день чи початок; "
    "з названим кінцем — і end_local: «з 11-ї до 14-ї»), "
    "end (новий кінець без нового початку: «до 14-ї»), duration (тривалість, «на три години»), "
    "not_before, remove (прибрати рядок, зокрема за його годиною: «прибери ту, що о 12-й»), "
    "untimed, rename (нова назва рядка: «назви …», «перейменуй на …»; title — нова назва без лапок), "
    "merge («це одна зустріч», «це одне»: кілька рядків — одна подія; numbers — номери цих рядків, "
    "null — усі), split («це дві окремі», «це різні»: один рядок — кілька подій; titles — назва кожної). "
)
"""Речення op підказки `parse_edit` (спайк `poc/spike_plan_edit_more.py`, прогін 4)."""
SAME_AGAIN = (
    "Та сама справа, сказана знову (та сама людина, місце чи назва, той самий день, наприклад "
    "«В неділю з 11-ї до 14-ї зустріч з Ганною» при рядку «Зустріч з Ганною …»), — edit move "
    "цього рядка з новими start_local і end_local, не add; "
)
DECLINED_RULE = (
    "Мама вже відповіла «ні» на цю пропозицію. Фраза, що називає справу (людину, місце, подію чи "
    "задачу, навіть ту саму, що в пропозиції), — add; edit — лише правка без справи («з 11-ї до "
    "14-ї», «перенеси на суботу», «назви …»); "
)

TASK_DRAFT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "needs_time": {
            "type": "boolean",
            "description": "false — задача без часу (купити, колись цього тижня)",
        },
        "start_local": {"type": ["string", "null"], "description": "YYYY-MM-DDTHH:MM:SS, якщо названо час"},
        "day": {"type": ["string", "null"], "description": "YYYY-MM-DD, якщо названо лише день"},
        "duration_min": {"type": ["integer", "null"]},
    },
    "required": ["title", "needs_time", "start_local", "day", "duration_min"],
}
TASKS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"tasks": {"type": "array", "items": TASK_DRAFT_SCHEMA}},
    "required": ["tasks"],
}
IS_ANSWER_HINT = (
    "чи мама взагалі відповідає на це питання; питання про плани, справи, роботу, нова задача — false"
)
IS_ANSWER_TRUE = (
    "true — будь-яка відповідь на це питання, зокрема задача зі списку номером чи назвою, прохання поставити "
    "на час, «так», «все однаково», «не знаю»"
)
PRIORITIES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "is_answer": {"type": "boolean", "description": IS_ANSWER_HINT},
        "same": {"type": "boolean", "description": "true — «все однаково», «не важливо», «не знаю»"},
        "order": {
            "type": "array",
            "items": {"type": "integer"},
            "description": "номери зі списку, від найважливішого",
        },
        "timed": {
            "type": "array",
            "items": {"type": "integer"},
            "description": "номери задач, які мама просить поставити на час",
        },
    },
    "required": ["is_answer", "same", "order"],
}
LIMITS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "is_answer": {"type": "boolean", "description": IS_ANSWER_HINT},
        "same_as_last": {"type": "boolean", "description": "true — «так», «як минулого разу»"},
        "days": {"type": "array", "items": {"type": "integer"}, "description": "0 — понеділок … 6 — неділя"},
        "start_local": {"type": ["string", "null"], "description": "HH:MM"},
        "end_local": {"type": ["string", "null"], "description": "HH:MM"},
    },
    "required": ["is_answer", "same_as_last", "days", "start_local", "end_local"],
}
ANSWER_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": ["edit", "add", "new_command", "unclear"]},
        "number": {"type": ["integer", "null"], "description": "номер рядка пропозиції"},
        "op": {
            "type": ["string", "null"],
            "enum": [*EDIT_KINDS, None],
        },
        "day": {"type": ["string", "null"], "description": "YYYY-MM-DD, якщо названо день"},
        "start_local": {
            "type": ["string", "null"],
            "description": "YYYY-MM-DDTHH:MM:SS, якщо названо годину",
        },
        "end_local": {"type": ["string", "null"], "description": "HH:MM — новий кінець"},
        "duration_min": {"type": ["integer", "null"], "description": "тривалість у хвилинах"},
        "not_before_local": {"type": ["string", "null"], "description": "HH:MM для «не раніше»"},
        "title": {"type": ["string", "null"], "description": "нова назва для rename"},
        "numbers": {
            "type": ["array", "null"],
            "items": {"type": "integer"},
            "description": "рядки для merge",
        },
        "titles": {
            "type": ["array", "null"],
            "items": {"type": "string"},
            "description": "частини для split",
        },
    },
    "required": [
        "kind",
        "number",
        "op",
        "day",
        "start_local",
        "end_local",
        "duration_min",
        "not_before_local",
        "title",
        "numbers",
        "titles",
    ],
}
WHEN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "is_answer": {"type": "boolean"},
        "day": {"type": ["string", "null"]},
        "start_local": {"type": ["string", "null"]},
    },
    "required": ["is_answer", "day", "start_local"],
}
_WHEN_ROW: dict[str, Any] = {
    "day": {"type": ["string", "null"]},
    "start_local": {"type": ["string", "null"]},
    "end_local": {"type": ["string", "null"]},
    "from_now": {"type": "boolean"},
}
WHEN_ALL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "is_answer": {"type": "boolean"},
        **_WHEN_ROW,
        "others": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"task_id": {"type": "string"}, **_WHEN_ROW},
                "required": ["task_id", *_WHEN_ROW],
            },
        },
    },
    "required": ["is_answer", *_WHEN_ROW, "others"],
}
"""Відповідь на «коли?» режиму «додай задачу» (when-answer-all): запитана задача — поля верхнього рівня, як у
`WHEN_SCHEMA`; інші задачі без часу, названі у відповіді, — `others`."""

DURATION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"duration_min": {"type": ["integer", "null"]}},
    "required": ["duration_min"],
}

WEEKDAYS = ("понеділок", "вівторок", "середа", "четвер", "пʼятниця", "субота", "неділя")
MONTHS = (
    "січня", "лютого", "березня", "квітня", "травня", "червня",
    "липня", "серпня", "вересня", "жовтня", "листопада", "грудня",
)  # fmt: skip


@dataclass(frozen=True)
class Deps:
    calendar: GoogleWork
    store: Store
    now: datetime
    config: Config
    account_id: str
    zones: dict[str, ZoneInfo] = field(default_factory=dict, compare=False, repr=False)


@dataclass(frozen=True)
class Shown:
    """Розстановка незаписаних задач і поля показу для чернетки."""

    placement: Placement
    fields: dict[str, Any]
    clashes: dict[str, list[str]] = field(default_factory=dict)
    """Задача з названою годиною → назви чужих подій, що перетинають її час (proposal-content)."""


def start(
    session: Session,
    text: str,
    *,
    ai: AI,
    calendar: GoogleWork,
    store: Store,
    now: datetime,
    config: Config,
    week: bool | None = None,
    replace_asking: bool = False,
) -> Reply:
    """Flow: розбір задач → дописати до незаписаної чернетки чи нова → наступне питання або показ плану.

    `week` (add-or-plan): `False` — «додай задачу» (без Tasks і без питання про важливість); `True` — «сплануй
    тиждень» (і без надиктованих задач); `None` — як F2 (маршрутизація завжди передає `True` чи `False`)."""
    deps = Deps(calendar, store, now, config, session.account_id)
    current = store.get(session.account_id, DRAFT_PATH)
    if current is not None and plan.is_fresh_write(current, now, config.request_timeout_s):
        return Reply(WRITING_NOW)
    drafts = _parse_tasks(ai, text, now, _zone(deps))
    if week is False and drafts and all(_is_add_request(d["title"]) for d in drafts):
        return Reply(
            ASK_WHICH_TASK, Question("which_task", uuid.uuid4().hex, None), choices=list(CANCEL_CHOICES)
        )
    if week:
        drafts = [d for d in drafts if not _is_plan_request(d["title"])]
    if not drafts and week is not True:
        return Reply(NOT_UNDERSTOOD)
    abandoned = current is not None and (
        (current.get("state") == plan.ASKING and (replace_asking or _stale(current, now)))
        # J-5 S3, S5: «додай …» без відповіді 10 хвилин знято, наступна справа — нова (S6, bug 002)
        or (
            current.get("mode") == "add"
            and current.get("state") in (plan.ASKING, plan.SHOWN)
            and _silent(current, now)
        )
        or (
            current.get("state") == plan.SHOWN
            and bool(current.get("declined_at") or current.get("passed_at"))
        )
    )
    if (
        current is not None
        and not abandoned
        and current.get("state") in (plan.ASKING, plan.SHOWN, plan.WRITING)
    ):
        _transact(deps, "release_stale", plan_id=current["plan_id"])
        added = _new_tasks(drafts, _next_order(current), from_add=week is False)
        draft = _with_tasks(current, tasks_of(current) + added)
        if week and current.get("mode") == "add":
            draft = _with_week_tasks(deps, draft | {"mode": "week"})
        if len(_open_tasks(draft)) >= 2:
            draft = {k: v for k, v in draft.items() if k != "priorities_answered"}
    else:
        draft = {
            "plan_id": uuid.uuid4().hex,
            "tasks": _new_tasks(drafts, 0, from_add=week is False),
            "mode": "add" if week is False else "week",
        }
        if week is not False:
            draft = _with_week_tasks(deps, draft)
        if not tasks_of(draft):
            return Reply(NO_WEEK_TASKS)
    if draft.get("mode") == "add" and _saved_limits(deps) is not None:
        draft = draft | {"limits_answered": True}
    return _advance(deps, draft)


def _with_week_tasks(deps: Deps, draft: dict[str, Any]) -> dict[str, Any]:
    """Режим «сплануй тиждень»: відкриті задачі Google Tasks додаються до чернетки (без повторів за id)."""
    if not deps.config.use_tasks:
        return draft
    tasks = tasks_of(draft)
    known = {t.get("origin_tasks_id") for t in tasks}
    fresh = [t for t in _from_tasks(deps.calendar, len(tasks)) if t.get("origin_tasks_id") not in known]
    order = _next_order(draft)
    renumbered = [t | {"task_id": f"t{len(tasks) + n + 1}", "order": order + n} for n, t in enumerate(fresh)]
    return _with_tasks(draft, tasks + renumbered)


def _is_add_request(title: str) -> bool:
    """Сама просьба «додай таску» без задачі (add-simply): у назві лише слова просьби."""
    words = re.findall(r"[\w'ʼ]+", title.casefold())
    return bool(words) and all(w in ADD_REQUEST_WORDS for w in words)


def _is_plan_request(title: str) -> bool:
    """Сама просьба «спланувати тиждень», яку розбір повернув як задачу (add-or-plan): у назві лише слова
    просьби й періоду, жодної справи («запланувати відпустку на тиждень» — задача, не просьба)."""
    words = re.findall(r"[\w'ʼ]+", title.casefold())
    asks = any(w.startswith(("сплан", "план")) for w in words) or "що" in words
    period = any(w.startswith(("тижд", "тижн", "дні", "днів")) for w in words)
    return asks and period and all(w in PLAN_REQUEST_WORDS or w.startswith(("сплан", "план", "тижд", "тижн"))
                                   for w in words)  # fmt: skip


def answer_duration(
    session: Session,
    plan_id: str,
    text: str,
    *,
    ai: AI,
    calendar: GoogleWork,
    store: Store,
    now: datetime,
    config: Config,
) -> Reply:
    """Flow: та сама чернетка, що питає тривалість → тривалість задачі, про яку питали → далі; не розібрано —
    те саме питання."""
    found = try_answer_duration(
        session, plan_id, text, ai=ai, calendar=calendar, store=store, now=now, config=config
    )
    return found if found is not None else _repeat(session, calendar, store, now, config)


def new_request(text: str) -> bool:
    """Перше слово фрази — нове прохання з `REQUEST_VERBS`: це не відповідь на коротке питання плану."""
    words = text.split()
    return bool(words) and _without_edge_marks(words[0]).casefold() in REQUEST_VERBS


def clock_time(text: str) -> tuple[int, int] | None:
    """Уся фраза — однозначна година («12:30», «о 09:05», «на 18.00.»): `(година, хвилини)`; інакше `None`.
    Година 1–11 без нуля попереду («3:00») — не однозначна: «найближчу» з двох розбирає модель."""
    found = CLOCK_TIME.fullmatch(_without_edge_marks(text.strip()).casefold())
    if found is None:
        return None
    hours, minutes = int(found["hours"]), int(found["minutes"])
    plain = hours == 0 or 12 <= hours or found["hours"].startswith("0")
    return (hours, minutes) if plain and hours <= 23 and minutes <= 59 else None


def _without_edge_marks(word: str) -> str:
    """Слово без розділових знаків (Unicode P*) на краях."""
    start, end = 0, len(word)
    while start < end and unicodedata.category(word[start]).startswith("P"):
        start += 1
    while end > start and unicodedata.category(word[end - 1]).startswith("P"):
        end -= 1
    return word[start:end]


def try_answer_duration(
    session: Session,
    plan_id: str,
    text: str,
    *,
    ai: AI,
    calendar: GoogleWork,
    store: Store,
    now: datetime,
    config: Config,
) -> Reply | None:
    """Як `answer_duration`, але фраза, що не є тривалістю, — `None` (чернетка без змін; stuck-question)."""
    if new_request(text):
        return None
    deps = Deps(calendar, store, now, config, session.account_id)
    draft = store.get(session.account_id, DRAFT_PATH)
    if draft is not None and _too_old_to_answer(draft, now):
        return None
    if draft is None or draft.get("plan_id") != plan_id or draft.get("state") != plan.ASKING:
        return Reply(NOT_ACTUAL)
    current = _asked(config, draft)
    if current is None or current.kind != "duration":
        return _current_reply(deps, draft)
    duration = ai.generate_json("parse_duration", _duration_prompt(text), DURATION_SCHEMA).get("duration_min")
    if not isinstance(duration, int) or duration <= 0:
        return None
    tasks = tasks_of(draft)
    asked = _missing_duration(tasks)[0]["task_id"]
    updated = [t | {"duration_min": duration} if t["task_id"] == asked else t for t in tasks]
    return _advance(deps, _with_tasks(draft, updated))


def try_answer_when(
    session: Session,
    plan_id: str,
    text: str,
    *,
    ai: AI,
    calendar: GoogleWork,
    store: Store,
    now: datetime,
    config: Config,
) -> Reply | None:
    """Відповідь на «Коли «X»?» режиму «додай задачу» (add-simply, when-answer-all): дата й час — задачам, які
    вона називає (однозначна гола година з відомим днем — без моделі); лише день — питання години; нічого — те
    саме питання; не відповідь — `None` (чернетка без змін). when-exits: відмова, «так» на «Записати без
    часу» і
    перепитування — словами, без моделі; відповідь без часу — промах (приклад, далі «Записати без часу»); час
    сьогодні, що минув, — питання ще раз."""
    deps = Deps(calendar, store, now, config, session.account_id)
    draft = store.get(session.account_id, DRAFT_PATH)
    words = matching.normal(text)
    current = draft is not None and draft.get("plan_id") == plan_id and draft.get("state") == plan.ASKING
    if words in WHEN_NO:
        if current and draft is not None:
            _drop_asking(deps, draft)
        trace.step("short", None, "when")
        return Reply(DECLINED_TEXT)
    if current and draft is not None and _missing_when(draft):
        asked_now = _missing_when(draft)[0]
        if words in WHEN_YES and asked_now.get("untimed_offered"):
            trace.step("short", None, "when")
            return _untimed_yes(deps, draft, asked_now)
        if words in WHEN_REPEAT:
            trace.step("short", None, "when")
            return _question_reply(deps, draft)
    if new_request(text):
        trace.step("short", None, "when")
        return None
    if draft is not None and _too_old_to_answer(draft, now):
        trace.step("short", None, "when")
        return None
    if draft is None or draft.get("plan_id") != plan_id or draft.get("state") != plan.ASKING:
        trace.step("short", None, "when")
        return Reply(NOT_ACTUAL)
    current = _asked(config, draft)
    if current is None or current.kind != "when":
        trace.step("short", None, "when")
        return _current_reply(deps, draft)
    missing = _missing_when(draft)
    asked, tz = missing[0], _zone(deps)
    trace.step("short", {"draft": draft, "zone": tz.key, "now": now}, "when")
    updated = _clock_answer(asked, text, now, tz)
    if updated is None:
        answer = ai.generate_json(
            "parse_when", _when_all_prompt(text, asked, missing, now, tz), WHEN_ALL_SCHEMA
        )
        if answer.get("is_answer") is not True:
            return None
        updated = _when_updates(asked, missing, answer, now, tz)
    # Відомий день без години («не знаю» під «О котрій годині …?») нічого не додає — промах (bug 001).
    known = {t["task_id"]: t for t in tasks_of(draft)}
    updated = {k: v for k, v in updated.items() if v != known.get(k)}
    if not updated:
        return _missed_when(deps, draft, asked)
    fresh = {k: _answered_when(v) for k, v in updated.items()}
    return _advance(deps, _with_tasks(draft, [fresh.get(t["task_id"], t) for t in tasks_of(draft)]))


def _answered_when(task: dict[str, Any]) -> dict[str, Any]:
    """Відповідь з днем чи годиною скидає лічильник промахів і пропозицію «без часу» цієї задачі."""
    return {k: v for k, v in task.items() if k not in ("when_misses", "untimed_offered")}


def _missed_when(deps: Deps, draft: dict[str, Any], asked: dict[str, Any]) -> Reply:
    """Відповідь без дня й часу: перший промах — питання з прикладом, другий і далі — «Записати без
    часу…?»."""
    misses = int(asked.get("when_misses") or 0) + 1
    marked = asked | {"when_misses": misses} | ({"untimed_offered": True} if misses >= 2 else {})
    draft = _with_tasks(draft, [marked if t["task_id"] == asked["task_id"] else t for t in tasks_of(draft)])
    deps.store.set(deps.account_id, DRAFT_PATH, draft)
    return _question_reply(deps, draft)


def _untimed_yes(deps: Deps, draft: dict[str, Any], asked: dict[str, Any]) -> Reply:
    """«так» на «Записати без часу»: задача без часу (з днем — термін у Tasks); коли в чернетці більше нічого
    з
    часом — запис одразу (J-5 S5), інакше звичайний наступний крок (I4: подія — лише після показаної
    пропозиції)."""
    day = asked["constraints"].get("day")
    untimed = {k: v for k, v in asked.items() if k not in ("untimed_offered", "when_misses")} | {
        "needs_time": False
    }
    untimed = untimed | ({"due_day": day} if day else {})
    draft = _with_tasks(draft, [untimed if t["task_id"] == asked["task_id"] else t for t in tasks_of(draft)])
    if any(t["needs_time"] for t in _open_tasks(draft)):
        return _advance(deps, draft)
    draft = draft | {"asked_at": deps.now.isoformat(), "t0": deps.now.isoformat()}
    if "horizon_end" not in draft:
        draft = draft | {"horizon_end": (deps.now + HORIZON).isoformat()}
    found = _refresh(deps, draft)
    if isinstance(found, Reply):
        return found
    shown = _without_shown(draft) | found.fields | {"state": plan.SHOWN}
    deps.store.set(deps.account_id, DRAFT_PATH, shown)
    return _write(deps, shown, found)


def _drop_asking(deps: Deps, draft: dict[str, Any]) -> None:
    """Відмова під «Коли…?»: чернетка знята з усіма задачами; де вже щось записано — не видалена, а
    покинута."""
    if any(_written(t) for t in tasks_of(draft)):
        deps.store.set(deps.account_id, DRAFT_PATH, draft | {"asked_at": "1970-01-01T00:00:00+00:00"})
    else:
        deps.store.delete(deps.account_id, DRAFT_PATH)


def _past_task(deps: Deps, draft: dict[str, Any]) -> dict[str, Any] | None:
    """Задача з годиною сьогодні, раніше за поточну хвилину в поясі календаря (when-exits I3)."""
    tz = _zone(deps)
    local = deps.now.astimezone(tz).replace(tzinfo=None, second=0, microsecond=0)
    for task in _open_tasks(draft):
        start = task.get("start_local")
        if task["needs_time"] and start and not task.get("from_now"):
            moment = datetime.fromisoformat(start)
            if moment.date() == local.date() and moment < local:
                return task
    return None


def _past_reply(deps: Deps, draft: dict[str, Any], past: dict[str, Any]) -> Reply:
    """Минулий час сьогодні: задача без часу й дня, перша в питаннях «коли?»; «<H:MM> сьогодні вже
    минула…»."""
    moment = datetime.fromisoformat(past["start_local"])
    cleared = {k: v for k, v in past.items() if k not in ("start_local", "end_local", "when_set")} | {
        "start_local": None,
        "ask_first": True,
        "constraints": past["constraints"] | {"day": None},
    }
    draft = _with_tasks(draft, [cleared if t["task_id"] == past["task_id"] else t for t in tasks_of(draft)])
    draft = _without_shown(draft) | {"state": plan.ASKING, "asked_at": deps.now.isoformat()}
    deps.store.set(deps.account_id, DRAFT_PATH, draft)
    text = PAST_TODAY.format(f"{moment.hour}:{moment:%M}", past["title"])
    return Reply(text, Question("when", draft["plan_id"], None), choices=list(CANCEL_CHOICES))


def _clock_answer(
    asked: dict[str, Any], text: str, now: datetime, tz: ZoneInfo
) -> dict[str, dict[str, Any]] | None:
    """Однозначна гола година і відомий день запитаної задачі — її відповідь без моделі; інакше `None`."""
    clock, day = clock_time(text), asked["constraints"].get("day")
    if clock is None or not day:
        return None
    start = f"{day}T{clock[0]:02d}:{clock[1]:02d}:00"
    return {asked["task_id"]: _when_row(asked, {"start_local": start}, now, tz) or asked}


def _when_updates(
    asked: dict[str, Any], missing: list[dict[str, Any]], answer: dict[str, Any], now: datetime, tz: ZoneInfo
) -> dict[str, dict[str, Any]]:
    """Задачі, яким відповідь щось поставила: запитана — з полів верхнього рівня, інші без часу — з першого
    свого рядка `others`; невідомі `task_id`, повтори й `others`, що не масив, — пропущено."""
    rows = [(asked, answer)]
    rest = {t["task_id"]: t for t in missing if t["task_id"] != asked["task_id"]}
    others = answer.get("others")
    for row in others if isinstance(others, list) else []:
        task_id = row.get("task_id") if isinstance(row, dict) else None
        if isinstance(task_id, str) and task_id in rest:
            rows.append((rest.pop(task_id), row))
    found = ((task["task_id"], _when_row(task, row, now, tz)) for task, row in rows)
    return {task_id: task for task_id, task in found if task is not None}


def _when_row(
    task: dict[str, Any], row: dict[str, Any], now: datetime, tz: ZoneInfo
) -> dict[str, Any] | None:
    """Одна задача з рядком відповіді: день і час (як `_when_task`); «від зараз» чи поточна хвилина —
    `from_now`; кінець того самого дня, пізніший за початок, — `end_local` і тривалість."""
    updated = _when_task(task, row)
    start = _start_local(row.get("start_local"))
    if updated is None or start is None:
        return updated
    if row.get("from_now") is True or start[:16] == f"{now.astimezone(tz):%Y-%m-%dT%H:%M}":
        updated = updated | {"from_now": True}
    end = _start_local(row.get("end_local"))
    minutes = _minutes_between(start, end) if end is not None else None
    return updated | {"end_local": end, "duration_min": minutes} if minutes is not None else updated


def _minutes_between(start: str, end: str) -> int | None:
    """Цілі хвилини від початку до кінця того самого дня; кінець не пізніший чи іншого дня — `None`."""
    if end[:10] != start[:10]:
        return None
    minutes = int((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds() // 60)
    return minutes if minutes > 0 else None


def _when_task(task: dict[str, Any], answer: dict[str, Any]) -> dict[str, Any] | None:
    """Задача з відповіддю на «коли?»: дата й час, лише день чи `None` (нічого не названо)."""
    start_local, day = _start_local(answer.get("start_local")), _day(answer.get("day"))
    if start_local is not None:
        day = start_local[:10]
        return task | {"start_local": start_local, "constraints": task["constraints"] | {"day": day}}
    if day is not None:
        return task | {"constraints": task["constraints"] | {"day": day}}
    return None


def _when_prompt(text: str, task: dict[str, Any], now: datetime, tz: ZoneInfo) -> str:
    """Підказка розбору відповіді на «коли?»: «зараз» у зоні календаря, дні тижня, задача й відомий день."""
    now = now.astimezone(tz)
    days = "; ".join(
        f"{WEEKDAYS[(now + timedelta(days=n)).weekday()]} — {(now + timedelta(days=n)).date().isoformat()}"
        for n in range(8)
    )
    day = task["constraints"].get("day")
    known = f" День уже відомий: {day}." if day else ""
    return (
        f"Асистент спитав маму, коли зробити задачу «{task['title']}».{known}\n"
        f"Зараз {now.isoformat()} (зона {tz.key}). Дні: {days}. "
        "Назва дня тижня без «наступного» — найближчий такий день, сьогоднішній теж.\n"
        "is_answer — чи мама взагалі відповідає, коли (день, година, «будь-коли», «не знаю» — true; "
        "питання про плани, нова задача, інша справа — false); "
        "start_local — дата й час (YYYY-MM-DDTHH:MM), лише якщо мама назвала годину "
        "(з відомим днем — цього дня), інакше null; "
        "day — дата (YYYY-MM-DD), якщо мама назвала день, інакше null.\n"
        f"Мама: {text}"
    )


def _when_all_prompt(
    text: str, asked: dict[str, Any], missing: list[dict[str, Any]], now: datetime, tz: ZoneInfo
) -> str:
    """Підказка розбору відповіді на «коли?» з усіма задачами без часу (when-answer-all): те, що несе
    `_when_prompt`, перелік задач без часу і правила «від зараз», кінця й годин без «ранку» чи «вечора»."""
    now = now.astimezone(tz)
    days = "; ".join(
        f"{WEEKDAYS[(now + timedelta(days=n)).weekday()]} — {(now + timedelta(days=n)).date().isoformat()}"
        for n in range(8)
    )
    day = asked["constraints"].get("day")
    known = f" День уже відомий: {day}." if day else ""
    rows = "\n".join(
        f"- {t['task_id']}: «{t['title']}»"
        + (f", день уже відомий: {t['constraints']['day']}" if t["constraints"].get("day") else "")
        for t in missing
    )
    return (
        f"Асистент спитав маму, коли зробити задачу «{asked['title']}» ({asked['task_id']}).{known}\n"
        f"Задачі без часу:\n{rows}\n"
        f"Зараз {now.isoformat()} (зона {tz.key}). Дні: {days}. "
        "Назва дня тижня без «наступного» — найближчий такий день, сьогоднішній теж. Година без «ранку» чи "
        "«вечора» — найближча така година від «зараз» у цей день (о 1:00 вдень — 13:00).\n"
        "is_answer — чи мама відповідає, коли (будь-яка година чи день, навіть уже минулі, «будь-коли»,"
        " «не знаю» — true; питання, нова задача, інша справа — false). Поля верхнього рівня — про "
        "задачу, про яку питали; others — рядок на кожну іншу задачу зі списку, для якої мама назвала "
        "день чи годину (задачу впізнай за змістом, навіть іншими словами): task_id. Відповідь лише "
        "годиною без назви задачі — про ту, про яку питали. У кожному рядку: day — дата (YYYY-MM-DD), "
        "якщо названо день, інакше відомий день чи null; start_local — дата й час початку (YYYY-MM-"
        "DDTHH:MM), лише якщо названо годину чи «зараз», інакше null; end_local — дата й час кінця, "
        "лише якщо мама назвала, до котрої, інакше null; from_now — true, коли задача починається "
        "«зараз», «від зараз», «одразу».\n"
        f"Мама: {text}"
    )


def confirm(
    session: Session,
    plan_id: str,
    fingerprint: str,
    *,
    calendar: GoogleWork,
    store: Store,
    now: datetime,
    config: Config,
) -> Reply:
    """Flow гілок M3: (4) записано / свіжий запис → повідомлення; (5) застарілий запис → «показано»;
    (0) свої події вже є → записані; (1) перерахунок решти; (2) той самий відбиток → запис;
    (3) інший відбиток → новий план (решта)."""
    deps = Deps(calendar, store, now, config, session.account_id)
    draft = store.get(session.account_id, DRAFT_PATH)
    if draft is None or draft.get("plan_id") != plan_id:
        return Reply(NOT_ACTUAL)
    if draft.get("state") == plan.ASKING:
        return _question_reply(deps, draft)
    if draft.get("state") == plan.WRITTEN:
        return Reply(ALREADY_WRITTEN)
    if plan.is_fresh_write(draft, now, config.request_timeout_s):
        return Reply(WRITING_NOW)
    _transact(deps, "release_stale", plan_id=plan_id)
    draft = _found_own(deps, draft)
    if draft.get("state") == plan.WRITTEN:
        return Reply(_found_text(deps, draft))
    if _only_tasks_left(deps, draft) and fingerprint == draft.get("fingerprint"):
        rest = Shown(Placement([], []), {"fingerprint": fingerprint})
        return _write(deps, draft, rest, events=any(_written(t) for t in tasks_of(draft)))
    found = _refresh(deps, draft)
    if isinstance(found, Reply):
        return found
    if found.fields["fingerprint"] != fingerprint:
        return _store_shown(deps, draft, found, t0=now)
    return _write(deps, draft, found)


def next_question(
    draft: dict[str, Any], *, ask_limits: bool = False, ask_priorities: bool = False
) -> Question | None:
    """Наступне коротке питання над чернеткою (F2): важливість → тривалості → межі; `None` — показ плану.

    «Додай задачу» (`mode == "add"`, add-simply) — лише «коли?» для задачі на час без названого часу."""
    if draft.get("mode") == "add":
        return Question("when", draft["plan_id"], None) if _missing_when(draft) else None
    if ask_priorities and len(_listed(draft)) >= 2 and not draft.get("priorities_answered"):
        return Question("priorities", draft["plan_id"], None)
    if _missing_duration(tasks_of(draft)):
        return Question("duration", draft["plan_id"], None)
    if ask_limits and not draft.get("limits_answered"):
        return Question("limits", draft["plan_id"], None)
    return None


def _asked(config: Config, draft: dict[str, Any]) -> Question | None:
    return next_question(draft, ask_limits=config.ask_limits, ask_priorities=config.ask_priorities)


def answer_plan(
    session: Session,
    plan_id: str,
    fingerprint: str | None,
    text: str,
    *,
    ai: AI,
    calendar: GoogleWork,
    store: Store,
    now: datetime,
    config: Config,
) -> Reply | None:
    """Flow однієї точки розбору фрази під пропозицією (plan-edit-exits, J-5 S3): «так» / «ні» / «що?» —
    словами, без моделі; інакше один `parse_edit`: правка — новий показ; ще одна справа чи нова команда —
    `None` (фраза йде шляхом без питання); незрозуміле — «Не зрозуміла правку…», «Не виходить змінити…»,
    третє — кінець. Нічого не пише в Calendar чи Tasks, крім «так»."""
    deps = Deps(calendar, store, now, config, session.account_id)
    draft = store.get(session.account_id, DRAFT_PATH)
    if draft is None or draft.get("plan_id") != plan_id:
        return Reply(NOT_ACTUAL)
    if plan.is_fresh_write(draft, now, config.request_timeout_s):
        return Reply(WRITING_NOW)
    _transact(deps, "release_stale", plan_id=plan_id)
    draft = store.get(session.account_id, DRAFT_PATH) or draft
    if draft.get("state") != plan.SHOWN:
        return _current_reply(deps, draft)
    words = matching.normal(text)
    if plan_yes(text):
        if not fingerprint:
            return Reply(NOT_ACTUAL)
        return confirm(session, plan_id, fingerprint, calendar=calendar, store=store, now=now, config=config)
    if words in PLAN_NO:
        return _declined(deps, draft, DECLINED_TEXT)
    refused = bool(draft.get("declined_at"))
    if words in PLAN_REPEAT:
        return _declined_reply(draft, DECLINED_TEXT) if refused else _shown_again(deps, draft)
    answer = ai.generate_json("parse_edit", _answer_prompt(draft, text, now, _zone(deps)), ANSWER_SCHEMA)
    return _answered_refused(deps, draft, answer) if refused else _answered(deps, draft, answer)


def plan_yes(text: str) -> bool:
    """Згода словами (plan-edit-more Q1): кожне слово фрази — з `YES_WORDS`, і хоч одне — з `YES_CORE`
    («А, так, записуй» — так; «добре», «ну так», «так, тільки до 14-ї» — ні)."""
    words = matching.normal(text).split()
    return bool(words) and set(words) <= YES_WORDS and not YES_CORE.isdisjoint(words)


def _answered_refused(deps: Deps, draft: dict[str, Any], answer: dict[str, Any]) -> Reply | None:
    """Під відхиленою пропозицією: правка, що застосовується, — новий показ (він знімає відмову); решта —
    `None` без запису в чернетку і без промаху (J-5 S6)."""
    tasks = _edited(draft, answer) if answer.get("kind") == "edit" else None
    if tasks is None:
        return None
    return _after_edit(deps, _with_tasks(draft, tasks) | {"misses": 0})


def answer_which_task(session: Session, text: str) -> Reply | None:
    """«Яку задачу додати?» (when-exits): слово відмови — «Добре, нічого не записую.»; інше — `None` (фраза
    йде шляхом без питання — як нова справа)."""
    return Reply(DECLINED_TEXT) if matching.normal(text) in WHEN_NO else None


def _answered(deps: Deps, draft: dict[str, Any], answer: dict[str, Any]) -> Reply | None:
    """Вид відповіді моделі → дія: правка, що застосовується, — показ; справа — `None` без `passed_at`; нова
    команда — `None` з `passed_at`; інакше — промах."""
    kind = answer.get("kind")
    if kind == "add":
        _mark_answer(deps, draft, {"misses": 0})
        return None
    if kind == "new_command":
        _mark_answer(deps, draft, {"misses": 0, "passed_at": deps.now.isoformat()})
        return None
    tasks = _edited(draft, answer) if kind == "edit" else None
    if tasks is None:
        return _missed(deps, draft)
    _mark_answer(deps, draft, {"misses": 0})  # показ зливає поля збереженої чернетки — скинути там
    return _after_edit(deps, _with_tasks(draft, tasks) | {"misses": 0})


def _missed(deps: Deps, draft: dict[str, Any]) -> Reply:
    """Промах поспіль: перший — «Не зрозуміла правку…», другий — «Не виходить змінити…», обидва з пропозицією;
    третій — кінець без питання."""
    misses = int(draft.get("misses") or 0) + 1
    if misses >= 3:
        return _declined(deps, draft, GIVE_UP_TEXT)
    marked = _mark_answer(deps, draft, {"misses": misses})
    if marked.outcome != "marked":
        return _busy_reply(marked)
    shown = _shown_again(deps, marked.write or draft)
    if shown.plan is None:
        return shown
    rows = "; ".join(_when(item) for item in shown.plan.items) or shown.plan.title
    return replace(shown, text=NOT_UNDERSTOOD_EDIT if misses == 1 else CANNOT_CHANGE.format(rows))


def _declined(deps: Deps, draft: dict[str, Any], said: str) -> Reply:
    """Відмова: пропозиція незаписана й покинута для нової справи (`declined_at`); відповідь без питання."""
    marked = _mark_answer(deps, draft, {"misses": 0, "declined_at": deps.now.isoformat()})
    return _declined_reply(draft, said) if marked.outcome == "marked" else _busy_reply(marked)


def _declined_reply(draft: dict[str, Any], said: str) -> Reply:
    """Відповідь на «ні» над живою пропозицією: її питання, без `plan`, `state="ideal"` — сторінка ставить
    нову пару «так» «ні» пропозиції (plan-edit-more Seam п. 4)."""
    return Reply(said, Question("plan", draft["plan_id"], draft.get("fingerprint")), state="ideal")


def _mark_answer(deps: Deps, draft: dict[str, Any], fields: dict[str, Any]) -> plan.Decision:
    """Поля чернетки (`misses`, `declined_at`, `passed_at`) — лише поверх «показано» того самого плану."""
    return _transact(deps, "mark", plan_id=draft["plan_id"], fields=fields)


def _shown_again(deps: Deps, draft: dict[str, Any]) -> Reply:
    """Та сама відповідь показу, що й пропозиція (текст, питання, план), — не `PLAN_SHOWN`."""
    found = _refresh(deps, draft)
    if isinstance(found, Reply):
        return found
    if found.fields["fingerprint"] != draft.get("fingerprint"):
        outcome = _transact(deps, "show", plan_id=draft["plan_id"], shown=found.fields)
        if outcome.outcome != "shown":
            return _busy_reply(outcome)
    return _plan_reply(draft, found)


def _after_edit(deps: Deps, draft: dict[str, Any]) -> Reply:
    """Після правки: порожній план — «записано»; бракує тривалості — питання; інакше показ (гілка 3 S3)."""
    draft = draft | {"asked_at": deps.now.isoformat()}
    if not _open_tasks(draft):
        outcome = _transact(deps, "edited", plan_id=draft["plan_id"], draft=draft | {"state": plan.WRITTEN})
        return Reply(PLAN_EMPTY) if outcome.outcome == "edited" else _busy_reply(outcome)
    if _asked(deps.config, draft) is not None:
        asking = _without_shown(draft) | {"state": plan.ASKING}
        outcome = _transact(deps, "edited", plan_id=draft["plan_id"], draft=asking)
        return _question_reply(deps, draft) if outcome.outcome == "edited" else _busy_reply(outcome)
    draft = draft | {"t0": deps.now.isoformat()}
    found = _refresh(deps, draft)
    if isinstance(found, Reply):
        return found
    fields = found.fields | {
        "t0": deps.now.isoformat(),
        "tasks": tasks_of(draft),
        "asked_at": draft["asked_at"],
    }
    outcome = _transact(deps, "show", plan_id=draft["plan_id"], shown=fields)
    return _plan_reply(draft, found) if outcome.outcome == "shown" else _busy_reply(outcome)


def _busy_reply(decision: plan.Decision) -> Reply:
    """Правку не застосовано: поки її розбирали, план почали записувати чи записали."""
    return Reply(ALREADY_WRITTEN if decision.outcome == plan.WRITTEN else WRITING_NOW)


def answer_priorities(
    session: Session,
    plan_id: str,
    text: str,
    *,
    ai: AI,
    calendar: GoogleWork,
    store: Store,
    now: datetime,
    config: Config,
) -> Reply:
    """Flow: та сама чернетка, що питає пріоритет → номери зі списку стають першими → `order` → далі; не
    розібрано — те саме питання."""
    found = try_answer_priorities(
        session, plan_id, text, ai=ai, calendar=calendar, store=store, now=now, config=config
    )
    return found if found is not None else _repeat(session, calendar, store, now, config)


def try_answer_priorities(
    session: Session,
    plan_id: str,
    text: str,
    *,
    ai: AI,
    calendar: GoogleWork,
    store: Store,
    now: datetime,
    config: Config,
) -> Reply | None:
    """Як `answer_priorities`, але нечинна відповідь — `None` (чернетка без змін; stuck-question)."""
    deps = Deps(calendar, store, now, config, session.account_id)
    draft = store.get(session.account_id, DRAFT_PATH)
    if draft is not None and _too_old_to_answer(draft, now):
        return None
    if draft is None or draft.get("plan_id") != plan_id:
        return Reply(NOT_ACTUAL)
    current = _asked(config, draft) if draft.get("state") == plan.ASKING else None
    if current is None or current.kind != "priorities":
        return _current_reply(deps, draft)
    answer = ai.generate_json("parse_priorities", _priorities_prompt(draft, text), PRIORITIES_SCHEMA)
    if answer.get("is_answer") is False:
        return None
    reordered = _reordered(draft, answer)
    if reordered is None:
        return None
    return _advance(deps, _with_tasks(draft, reordered) | {"priorities_answered": True})


def answer_limits(
    session: Session,
    plan_id: str,
    text: str,
    *,
    ai: AI,
    calendar: GoogleWork,
    store: Store,
    now: datetime,
    config: Config,
) -> Reply:
    """Flow: та сама чернетка, що питає межі → розбір (нові, «як минулого разу», частково) → далі;
    не розібрано — те саме питання."""
    found = try_answer_limits(
        session, plan_id, text, ai=ai, calendar=calendar, store=store, now=now, config=config
    )
    return found if found is not None else _repeat(session, calendar, store, now, config)


def try_answer_limits(
    session: Session,
    plan_id: str,
    text: str,
    *,
    ai: AI,
    calendar: GoogleWork,
    store: Store,
    now: datetime,
    config: Config,
) -> Reply | None:
    """Як `answer_limits`, але нічого не назване й не «так» — `None` (чернетка без змін; stuck-question)."""
    deps = Deps(calendar, store, now, config, session.account_id)
    draft = store.get(session.account_id, DRAFT_PATH)
    if draft is not None and _too_old_to_answer(draft, now):
        return None
    if draft is None or draft.get("plan_id") != plan_id:
        return Reply(NOT_ACTUAL)
    current = _asked(config, draft) if draft.get("state") == plan.ASKING else None
    if current is None or current.kind != "limits":
        return _current_reply(deps, draft)
    answer = ai.generate_json("parse_limits", _limits_prompt(text), LIMITS_SCHEMA)
    if answer.get("is_answer") is False:
        return None
    saved = _saved_limits(deps)
    chosen, changed = _limits_from(answer, saved)
    if chosen is None:
        return None
    if changed:
        store.set(session.account_id, LIMITS_PATH, _limits_doc(chosen))
    return _advance(deps, draft | {"limits_answered": True})


def _repeat(session: Session, calendar: GoogleWork, store: Store, now: datetime, config: Config) -> Reply:
    """Те саме питання ще раз — для `answer_*`, коли відповідь не розібрано (поведінка F2)."""
    deps = Deps(calendar, store, now, config, session.account_id)
    draft = store.get(session.account_id, DRAFT_PATH)
    return _question_reply(deps, draft) if draft is not None else Reply(NOT_ACTUAL)


def tasks_of(draft: dict[str, Any]) -> list[dict[str, Any]]:
    """Задачі чернетки; документ S3 з одним полем `task` — список з однієї задачі на час."""
    if "tasks" in draft:
        return [_normalized(t) for t in draft["tasks"]]
    return [_normalized(draft["task"])] if draft.get("task") else []


# ------------------------------------------------------------------ open question (S4)


@dataclass(frozen=True)
class OpenQuestion:
    reply: Reply
    login_needed: bool
    at: datetime | None = field(default=None, compare=False)
    """Час останньої зміни, яку спричинила мама (`asked_at`), — для вибору найновішого питання (F3 S3)."""


def dismiss_asking(session: Session, *, store: Store) -> None:
    """Видалити чернетку плану тижня в стані «питаю» (plans-not-questions); інша — без змін."""
    draft = store.get(session.account_id, DRAFT_PATH)
    if draft is not None and draft.get("state") == plan.ASKING and draft.get("mode") == "week":
        store.delete(session.account_id, DRAFT_PATH)


def open_question(
    session: Session,
    *,
    calendar: Callable[[], GoogleWork],
    store: Store,
    now: datetime,
    config: Config,
) -> OpenQuestion | None:
    """Незакрите питання чернетки на відкритті (S4); календар — ліниво. Нічого не пише в Calendar.

    Flow: стан без Google → `None` чи питання тривалості; інакше календар → кроки 0–1 S3 → показ."""
    draft = store.get(session.account_id, DRAFT_PATH)
    if draft is None or draft.get("state") == plan.WRITTEN:
        return None
    if draft.get("state") == plan.ASKING and _stale(draft, now):
        return None
    if draft.get("state") == plan.ASKING:
        deps = Deps(cast(GoogleWork, None), store, now, config, session.account_id)
        return OpenQuestion(_question_reply(deps, draft), False, _asked_at(draft))
    if plan.is_fresh_write(draft, now, config.request_timeout_s):
        return None
    if now >= datetime.fromisoformat(draft["horizon_end"]):
        return None
    try:
        work = calendar()
    except (LoginExpired, MissingScopes):
        return OpenQuestion(Reply(SIGN_IN_AGAIN), True, _asked_at(draft))
    return _reopen(Deps(work, store, now, config, session.account_id), draft)


def _reopen(deps: Deps, draft: dict[str, Any]) -> OpenQuestion | None:
    """Застарілий «записується» — назад у «показано»; свої події вже є — «записано»; інакше новий показ."""
    _transact(deps, "release_stale", plan_id=draft["plan_id"])
    draft = _found_own(deps, draft)
    if draft.get("state") == plan.WRITTEN:
        return None
    found = _refresh(deps, draft)
    if isinstance(found, Reply):
        return OpenQuestion(found, False, _asked_at(draft))
    return OpenQuestion(_store_shown(deps, draft, found, t0=deps.now), False, _asked_at(draft))


def _too_old_to_answer(draft: dict[str, Any], now: datetime) -> bool:
    """Відповідь на питання чернетки «питаю», старшої за добу, — не відповідь (повідомлення йде як нове).
    Чернетка без відомого віку (до F3 S3) тут не стара: явна відповідь на її питання лишається відповіддю."""
    at = _asked_at(draft)
    return draft.get("state") == plan.ASKING and at is not None and now - at > STALE_AFTER


def _stale(draft: dict[str, Any], now: datetime) -> bool:
    """Чернетка «питаю», старша за добу (stuck-question): без `asked_at` і `horizon_end` — з часів до F3 S3,
    стара."""
    at = _asked_at(draft)
    return at is None or now - at > STALE_AFTER


def _silent(draft: dict[str, Any], now: datetime) -> bool:
    at = _asked_at(draft)
    return at is None or now - at > _SILENT_FOR


_SILENT_FOR = timedelta(minutes=10)  # J-5 S3 / S5 «мовчить 10 хвилин → S1»


def _asked_at(draft: dict[str, Any]) -> datetime | None:
    """Час останньої зміни, яку спричинила мама; чернетка до F3 S3 — час першого показу
    (`horizon_end` − горизонт)."""
    if draft.get("asked_at"):
        return datetime.fromisoformat(draft["asked_at"])
    if draft.get("horizon_end"):
        return datetime.fromisoformat(draft["horizon_end"]) - HORIZON
    return None


# ------------------------------------------------------------------ questions and show


def _advance(deps: Deps, draft: dict[str, Any]) -> Reply:
    """Наступне коротке питання чи показ плану; горизонт — від першого показу, T0 — від «зараз»; `asked_at` —
    час цієї зміни, яку спричинила мама (порядок незакритих питань, F3 S3)."""
    draft = draft | {"asked_at": deps.now.isoformat()}
    past = _past_task(deps, draft) if draft.get("mode") == "add" else None
    if past is not None:
        return _past_reply(deps, draft, past)
    if _asked(deps.config, draft) is not None:
        deps.store.set(deps.account_id, DRAFT_PATH, _without_shown(draft) | {"state": plan.ASKING})
        return _question_reply(deps, draft)
    draft = draft | {"t0": deps.now.isoformat()}
    if "horizon_end" not in draft:
        draft = draft | {"horizon_end": (deps.now + HORIZON).isoformat()}
    found = _refresh(deps, draft)
    if isinstance(found, Reply):
        return found
    deps.store.set(deps.account_id, DRAFT_PATH, _without_shown(draft) | found.fields | {"state": plan.SHOWN})
    return _plan_reply(draft, found)


def _question_reply(deps: Deps, draft: dict[str, Any]) -> Reply:
    """Текст поточного питання за його видом: тривалість (одна задача — текст S3) чи межі."""
    question = _asked(deps.config, draft)
    if question is None:
        return _current_reply(deps, draft)
    if question.kind == "priorities":
        listed = "\n".join(f"{n}. {t['title']}" for n, t in enumerate(_listed(draft), start=1))
        timed_line = f"\n{CHOOSE_TIMED}" if any(t["source"] == "tasks" for t in _listed(draft)) else ""
        return Reply(f"{ASK_PRIORITIES}\n{listed}{timed_line}", question)
    if question.kind == "limits":
        saved = _saved_limits(deps)
        text = ASK_LIMITS_FIRST if saved is None else f"Як минулого разу — {_limits_text(saved)}?"
        return Reply(text, question)
    if question.kind == "when":
        task = _missing_when(draft)[0]
        day = task["constraints"].get("day")
        if task.get("untimed_offered"):
            offer = OFFER_DAY.format(_day_words(day)) if day else OFFER_UNTIMED
            return Reply(offer, question, choices=list(YES_NO_CHOICES))
        asked = f"О котрій годині «{task['title']}»?" if day else f"Коли «{task['title']}»?"
        tail = WHEN_EXAMPLE if task.get("when_misses") == 1 else ("" if day else "Скажіть день і годину.")
        return Reply(f"{asked} {tail}".strip(), question, choices=list(CANCEL_CHOICES))
    missing = _missing_duration(tasks_of(draft))
    text = f"Скільки часу займе «{missing[0]['title']}»?"
    return Reply(text, question)


def _current_reply(deps: Deps, draft: dict[str, Any]) -> Reply:
    """Відповідь на не поточне питання: поточне питання, чернетка без змін."""
    if draft.get("state") == plan.ASKING and _asked(deps.config, draft):
        return _question_reply(deps, draft)
    if draft.get("state") == plan.SHOWN and draft.get("fingerprint"):
        return Reply(PLAN_SHOWN, Question("plan", draft["plan_id"], draft["fingerprint"]))
    return Reply(NOT_ACTUAL)


def _missing_when(draft: dict[str, Any]) -> list[dict[str, Any]]:
    """Задачі «додай» на час без названого часу й без правки часу (add-simply) — у порядку `order`."""
    found = [
        t
        for t in _open_tasks(draft)
        if t["needs_time"] and not t.get("start_local") and not t.get("when_set") and not _in_tasks(t)
    ]
    return sorted(found, key=lambda t: not t.get("ask_first"))  # минулий час — першим (when-exits)


def _missing_duration(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Задачі на час без тривалості — у порядку `order` (після відповіді про пріоритет — у новому)."""
    missing = [
        t
        for t in tasks
        if t["needs_time"] and t["duration_min"] is None and not _written(t) and not _removed(t)
    ]
    return sorted(missing, key=lambda t: t["order"])


def _refresh(deps: Deps, draft: dict[str, Any]) -> Shown | Reply:
    """Крок (1): розстановка незаписаних задач на час за теперішнім календарем і відбиток."""
    tz = _zone(deps)
    horizon_end = datetime.fromisoformat(draft["horizon_end"])
    timed = [t for t in _open_tasks(draft) if t["needs_time"] and not _in_tasks(t)]
    events = _events_for(deps, horizon_end, timed, tz)
    t0 = datetime.fromisoformat(draft["t0"])
    bound = _ceil_step(max(t0, deps.now + timedelta(seconds=1)), deps.config.step_min)
    placement = place_many(
        [_task_spec(t, bound.astimezone(tz).replace(tzinfo=None)) for t in timed],
        [Interval(e.start, e.end) for e in events],
        now=deps.now,
        tz=tz,
        step_min=deps.config.step_min,
        horizon_end=horizon_end,
        t0=t0,
        limits=_saved_limits(deps) if deps.config.ask_limits else None,
        named_end=_window_end(draft, tz),
    )
    alone = len([t for t in tasks_of(draft) if not _removed(t)]) == 1 and len(timed) == 1
    if alone and placement.unplaced:
        return Reply(NAMED_OUTSIDE if timed[0].get("start_local") else NO_FREE_TIME)
    return Shown(placement, _shown_fields(draft, placement, tz), _clashes(draft, placement, events))


def _task_span(task: dict[str, Any], tz: ZoneInfo) -> tuple[datetime, datetime]:
    """Названий час задачі в UTC: початок і кінець (без тривалості — `ADD_DEFAULT_MIN`)."""
    start = datetime.fromisoformat(task["start_local"]).replace(tzinfo=tz, fold=0).astimezone(UTC)
    return start, start + timedelta(minutes=int(task.get("duration_min") or ADD_DEFAULT_MIN))


def _window_end(draft: dict[str, Any], tz: ZoneInfo) -> datetime:
    """Кінець вікна названої години (proposal-content): горизонт чернетки чи кінець найпізнішої задачі
    «додай»."""
    ends = [
        _task_span(t, tz)[1]
        for t in _open_tasks(draft)
        if t.get("start_local") and t.get("from_add") and t["needs_time"] and not _in_tasks(t)
    ]
    return max([datetime.fromisoformat(draft["horizon_end"]), *ends])


def _events_for(deps: Deps, horizon_end: datetime, timed: list[dict[str, Any]], tz: ZoneInfo) -> list[Event]:
    """Події до горизонту, як сьогодні, і по одному вузькому читанню над часом кожної задачі з названою
    годиною, що кінчається після горизонту; без повторів за `id`: спершу головне читання, далі вузькі."""
    events = list(deps.calendar.list_events(deps.now, horizon_end))
    seen = {e.id for e in events}
    for task in timed:
        if not task.get("start_local"):
            continue
        start, end = _task_span(task, tz)
        if end <= horizon_end:
            continue
        for event in deps.calendar.list_events(start, end):
            if event.id not in seen:
                seen.add(event.id)
                events.append(event)
    return events


def _clashes(draft: dict[str, Any], placement: Placement, events: list[Event]) -> dict[str, list[str]]:
    """Розставлена задача з названою годиною → назви чужих подій, що перетинають її час (межі — не
    перетин)."""
    own = {event_id(draft["plan_id"], t["task_id"]) for t in tasks_of(draft)}
    named = {t["task_id"] for t in tasks_of(draft) if t.get("start_local")}
    found: dict[str, list[str]] = {}
    for task_id, start, end in placement.placed:
        if task_id not in named:
            continue
        titles = [e.title for e in events if e.id not in own and e.start < end and start < e.end]
        if titles:
            found[task_id] = titles
    return found


def _found_own(deps: Deps, draft: dict[str, Any]) -> dict[str, Any]:
    """Крок (0): незаписана задача на час, чия подія вже є (за `event_id`), — записана; з Tasks — ще й закрита
    (друга половина вже підтвердженого запису); усе виконане — «записано»."""
    open_timed = [t for t in _open_tasks(draft) if t["needs_time"] and not _in_tasks(t)]
    found = {}
    if open_timed:
        horizon_end = datetime.fromisoformat(draft["horizon_end"])
        events = {e.id for e in deps.calendar.list_events(deps.now, horizon_end)}
        for task in open_timed:
            own = event_id(draft["plan_id"], task["task_id"])
            if own in events or deps.calendar.get_event(own) is not None:
                found[task["task_id"]] = own
    use_tasks = deps.config.use_tasks
    if found:
        decision = _transact(deps, "found", plan_id=draft["plan_id"], found=found, use_tasks=use_tasks)
        draft = decision.write if decision.write is not None else draft
    if use_tasks and draft.get("state") != plan.WRITTEN:
        for task in tasks_of(draft):
            if _written(task) and task["source"] == "tasks" and not task["written"]["closed"]:
                deps.calendar.complete_task(task["origin_tasks_id"], due=task.get("origin_due", ""))
                marked = _transact(
                    deps, "task_mark", plan_id=draft["plan_id"], task_id=task["task_id"],
                    fields={"closed": True},
                    use_tasks=True,
                )  # fmt: skip
                draft = marked.write if marked.write is not None else draft
    return draft


def _zone(deps: Deps) -> ZoneInfo:
    """Пояс календаря — одне читання на хід (перевірка минулого часу не додає виклику)."""
    if "zone" not in deps.zones:
        deps.zones["zone"] = ZoneInfo(deps.calendar.timezone())
    return deps.zones["zone"]


def _store_shown(deps: Deps, draft: dict[str, Any], shown: Shown, *, t0: datetime) -> Reply:
    fields = shown.fields | {"t0": t0.isoformat()}
    _transact(deps, "show", plan_id=draft["plan_id"], shown=fields | {"tasks": tasks_of(draft)})
    return _plan_reply(draft, shown)


def _shown_fields(draft: dict[str, Any], placement: Placement, tz: ZoneInfo) -> dict[str, Any]:
    first = placement.placed[0] if placement.placed else None
    return {
        "start": first[1].isoformat() if first else "",
        "end": first[2].isoformat() if first else "",
        "tz": tz.key,
        "fingerprint": _fingerprint(draft, placement),
    }


def _plan_reply(draft: dict[str, Any], shown: Shown) -> Reply:
    tz = ZoneInfo(shown.fields["tz"])
    by_id = {t["task_id"]: t for t in tasks_of(draft)}
    items = [
        {"task_id": task_id, "title": by_id[task_id]["title"], "start": s.astimezone(tz).isoformat(),
         "end": e.astimezone(tz).isoformat()}
        for task_id, s, e in shown.placement.placed
    ]  # fmt: skip
    untimed = [
        {"task_id": t["task_id"], "title": t["title"]} for t in _open_tasks(draft) if not t["needs_time"]
    ]
    unplaced = [{"task_id": i, "title": by_id[i]["title"]} for i in shown.placement.unplaced]
    first = items[0] if items else {"title": untimed[0]["title"] if untimed else "", "start": "", "end": ""}
    fingerprint = shown.fields["fingerprint"]
    view = PlanView(
        draft["plan_id"], first["title"], first["start"], first["end"], fingerprint, items, untimed, unplaced
    )
    text = _plan_text(draft, items, untimed, unplaced, shown.clashes)
    return Reply(text, Question("plan", view.plan_id, fingerprint), view)


def _plan_text(
    draft: dict[str, Any],
    items: list[dict[str, str]],
    untimed: list[dict[str, str]],
    unplaced: list[dict[str, str]],
    clashes: dict[str, list[str]] | None = None,
) -> str:
    busy = clashes or {}
    lines = [PARTLY_WRITTEN] if any(_written(t) for t in tasks_of(draft)) else []
    if len(items) == 1 and not untimed and not unplaced and not lines:
        if items[0]["task_id"] in busy:
            return f"Пропоную: {_when(items[0])}.\n{_busy_line(busy[items[0]['task_id']])}\nЗаписати?"
        return f"Пропоную: {_when(items[0])}. Записати?"
    lines.append("Пропоную:")
    for item in items:
        lines.append(_when(item))
        if item["task_id"] in busy:
            lines.append(_busy_line(busy[item["task_id"]]))
    if untimed:
        lines.append("Без часу: " + ", ".join(t["title"] for t in untimed))
    if unplaced:
        lines.append("Не вмістилось: " + ", ".join(t["title"] for t in unplaced))
    lines.append("Записати?")
    return "\n".join(lines)


def _busy_line(titles: list[str]) -> str:
    """«У цей час уже є «A», «B».» (J-5 S3, AC-28)."""
    return BUSY_AT.format(", ".join(f"«{title}»" for title in titles))


def _when(item: dict[str, str]) -> str:
    start, end = datetime.fromisoformat(item["start"]), datetime.fromisoformat(item["end"])
    return (
        f"{WEEKDAYS[start.weekday()]}, {start.day} {MONTHS[start.month - 1]}, "
        f"{start:%H:%M}–{end:%H:%M} — {item['title']}"
    )


def _fingerprint(draft: dict[str, Any], placement: Placement) -> str:
    """Хеш незаписаних задач (без `written`) і їхньої розстановки: часткове записування змінює відбиток."""
    tasks = [{k: v for k, v in t.items() if k != "written"} for t in _open_tasks(draft)]
    placed = [[i, s.isoformat(), e.isoformat()] for i, s, e in placement.placed]
    raw = json.dumps([draft["plan_id"], tasks, placed, placement.unplaced], sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


# ------------------------------------------------------------------ write


def _only_tasks_left(deps: Deps, draft: dict[str, Any]) -> bool:
    """Усі події показаного плану вже записані, лишились кроки Tasks: обрив на них не змінює відбитка."""
    if not deps.config.use_tasks or not any(_written(t) for t in tasks_of(draft)):
        return False
    return not [t for t in _open_tasks(draft) if t["needs_time"] and not _in_tasks(t)]


def _write(deps: Deps, draft: dict[str, Any], shown: Shown, *, events: bool = False) -> Reply:
    """Flow (2): «показано → записується» → по задачі: читання за id, створення, запис id → «записано»;
    помилка → «показано» (решту покаже наступне «так»)."""
    plan_id = draft["plan_id"]
    begun = _transact(deps, "begin_write", plan_id=plan_id, fingerprint=shown.fields["fingerprint"])
    if begun.outcome != "begin":
        if begun.outcome == plan.SHOWN:
            return _store_shown(deps, draft, shown, t0=deps.now)
        return Reply(WRITING_NOW if begun.outcome == plan.WRITING else ALREADY_WRITTEN)
    started = deps.now.isoformat()
    titles = {t["task_id"]: t["title"] for t in tasks_of(draft)}
    try:
        for task_id, start_at, end_at in shown.placement.placed:
            own = event_id(plan_id, task_id)
            if deps.calendar.get_event(own) is None:
                deps.calendar.insert_event(own, titles[task_id], start_at, end_at)
            _transact(deps, "task_written", plan_id=plan_id, started=started, task_id=task_id, event_id=own)
        if deps.config.use_tasks:
            _write_tasks(deps, draft, shown, started)
    except Exception:
        _transact(deps, "interrupted", plan_id=plan_id, started=started)
        raise
    names = (
        _in_tasks_names(deps.store.get(deps.account_id, DRAFT_PATH) or draft) if deps.config.use_tasks else []
    )
    _transact(deps, "written", plan_id=plan_id, started=started)
    written = _written_rows(shown, titles)
    if deps.config.use_tasks:
        return Reply(_tasks_text(events or bool(shown.placement.placed), names, written))
    return Reply(_written_text(draft, shown.placement.unplaced, written))


def _written_rows(shown: Shown, titles: dict[str, str]) -> str:
    """«Записала в календар: <рядок пропозиції>; …» записаних подій (AC-3); без подій — як було."""
    if not shown.placement.placed or "tz" not in shown.fields:
        return WRITTEN_TEXT
    tz = ZoneInfo(shown.fields["tz"])
    rows = [
        _when(
            {"title": titles[i], "start": s.astimezone(tz).isoformat(), "end": e.astimezone(tz).isoformat()}
        )
        for i, s, e in shown.placement.placed
    ]
    return f"{WRITTEN_TEXT[:-1]}: {'; '.join(rows)}."


def _write_tasks(deps: Deps, draft: dict[str, Any], shown: Shown, started: str) -> bool:
    """Після подій: закрити в Tasks поставлені задачі з Tasks, потім створити в Tasks мамині задачі без часу
    й ті, що не вмістились; кожен крок — запис у чернетку за того самого `writing_started`.
    Повертає, чи створено щось у Tasks."""
    by_id = {t["task_id"]: t for t in tasks_of(draft)}
    plan_id = draft["plan_id"]
    for task_id, _, _ in shown.placement.placed:
        task = by_id[task_id]
        if task["source"] == "tasks" and not task["written"]["closed"]:
            deps.calendar.complete_task(task["origin_tasks_id"], due=task.get("origin_due", ""))
            _transact(
                deps, "task_mark", plan_id=plan_id, task_id=task_id, fields={"closed": True}, started=started
            )
    to_tasks = [t for t in _open_tasks(draft) if not t["needs_time"]]
    to_tasks += [by_id[i] for i in shown.placement.unplaced]
    inserted = False
    for task in to_tasks:
        if task["source"] == "speech" and not task["written"]["tasks_id"]:
            due = task.get("due_day")
            new_id = (
                deps.calendar.insert_task(task["title"], due=date.fromisoformat(due))
                if due
                else deps.calendar.insert_task(task["title"])
            )
            _transact(
                deps, "task_mark", plan_id=plan_id, task_id=task["task_id"], fields={"tasks_id": new_id},
                started=started,
            )  # fmt: skip
            inserted = True
    return inserted


def _tasks_text(events: bool, names: list[str], written: str = WRITTEN_TEXT) -> str:
    """Звіт запису: «Записала в календар: …» і «Задачі без часу — у списку задач: <назви>.» (J-5 S4, AC-9)."""
    parts = ([written] if events else []) + ([TO_TASKS.format(", ".join(names))] if names else [])
    return " ".join(parts) if parts else PLAN_WRITTEN


def _in_tasks_names(draft: dict[str, Any]) -> list[str]:
    """Надиктовані задачі пропозиції, що запис поклав у Tasks (цим разом чи до обриву), не прибрані правкою —
    у порядку чернетки (proposal-content I3)."""
    return [
        t["title"]
        for t in tasks_of(draft)
        if t["source"] == "speech" and t["written"]["tasks_id"] and not _removed(t)
    ]


def _found_text(deps: Deps, draft: dict[str, Any]) -> str:
    """Відповідь, коли крок 0 довів запис до кінця."""
    if not deps.config.use_tasks:
        return _written_text(draft)
    return _tasks_text(any(_written(t) for t in tasks_of(draft)), _in_tasks_names(draft))


def _written_text(
    draft: dict[str, Any], unplaced: list[str] | None = None, written: str = WRITTEN_TEXT
) -> str:
    """«Записала» і рядок про Tasks, коли є задачі без часу чи «не вмістилось»; лише без часу — лише рядок."""
    tasks = [t for t in tasks_of(draft) if not _removed(t)]
    if not any(t["needs_time"] for t in tasks):
        return TASKS_LATER
    later = any(not t["needs_time"] for t in tasks) or bool(unplaced)
    return f"{written} {TASKS_LATER}" if later else written


TransactAction = plan.Action | Literal["found", "task_written", "task_mark", "edited", "mark"]


def _transact(deps: Deps, action: TransactAction, **details: Any) -> plan.Decision:
    """Один перехід у транзакції: `plan.decide`, `found` (крок 0) чи `task_written` (id однієї події)."""
    outcome: list[plan.Decision] = []

    def decide(snapshot: dict[str, Any] | None) -> dict[str, Any] | None:
        if action == "found":
            decision = _decide_found(snapshot, details)
        elif action == "task_written":
            decision = _decide_task_written(snapshot, details)
        elif action == "task_mark":
            decision = _decide_task_mark(snapshot, details)
        elif action == "edited":
            decision = _decide_edited(snapshot, details, deps)
        elif action == "mark":
            decision = _decide_mark(snapshot, details)
        else:
            timeout = deps.config.request_timeout_s
            decision = plan.decide(snapshot, action, now=deps.now, request_timeout_s=timeout, **details)
        outcome.append(decision)
        return decision.write

    deps.store.transact(deps.account_id, DRAFT_PATH, decide)
    return outcome[-1]


def _decide_found(snapshot: dict[str, Any] | None, details: dict[str, Any]) -> plan.Decision:
    """Знайдені події записуються в задачі; коли всі задачі на час записані — «записано»."""
    if (
        snapshot is None
        or snapshot.get("plan_id") != details["plan_id"]
        or snapshot.get("state") == plan.WRITTEN
    ):
        return plan.Decision(None, "unchanged")
    tasks = [_mark(t, details["found"].get(t["task_id"])) for t in tasks_of(snapshot)]
    return _maybe_written(_with_tasks(snapshot, tasks), bool(details.get("use_tasks")), "found")


def _decide_edited(snapshot: dict[str, Any] | None, details: dict[str, Any], deps: Deps) -> plan.Decision:
    """Чернетка після правки (питання чи «план порожній») — лише поверх «показано» того самого плану."""
    if (
        snapshot is None
        or snapshot.get("plan_id") != details["plan_id"]
        or snapshot.get("state") != plan.SHOWN
    ):
        return plan.Decision(None, str(snapshot.get("state")) if snapshot is not None else "lost")
    return plan.Decision(details["draft"], "edited")


def _decide_mark(snapshot: dict[str, Any] | None, details: dict[str, Any]) -> plan.Decision:
    """Поля відповіді на пропозицію — лише поверх «показано» того самого плану (натиск «так» під час фрази не
    повертає «записується» в «показано»)."""
    if (
        snapshot is None
        or snapshot.get("plan_id") != details["plan_id"]
        or snapshot.get("state") != plan.SHOWN
    ):
        return plan.Decision(None, str(snapshot.get("state")) if snapshot is not None else "lost")
    return plan.Decision(snapshot | details["fields"], "marked")


def _decide_task_mark(snapshot: dict[str, Any] | None, details: dict[str, Any]) -> plan.Decision:
    """Поля `written` однієї задачі (закрито в Tasks, id задачі Tasks): під час запису — лише за того самого
    `writing_started`; у кроці 0 — будь-коли до «записано»; там усе виконане — «записано»."""
    if (
        snapshot is None
        or snapshot.get("plan_id") != details["plan_id"]
        or snapshot.get("state") == plan.WRITTEN
    ):
        return plan.Decision(None, "lost")
    started = details.get("started")
    writing = snapshot.get("state") == plan.WRITING and snapshot.get("writing_started") == started
    if started is not None and not writing:
        return plan.Decision(None, "lost")
    tasks = [
        t | {"written": t["written"] | details["fields"]} if t["task_id"] == details["task_id"] else t
        for t in tasks_of(snapshot)
    ]
    updated = _with_tasks(snapshot, tasks)
    if started is not None:
        return plan.Decision(updated, "ok")
    return _maybe_written(updated, bool(details.get("use_tasks")), "ok")


def _maybe_written(draft: dict[str, Any], use_tasks: bool, outcome: str) -> plan.Decision:
    if all(_done(t, use_tasks) for t in tasks_of(draft)):
        kept = {k: v for k, v in draft.items() if k != "writing_started"}
        return plan.Decision(kept | {"state": plan.WRITTEN}, "written")
    return plan.Decision(draft, outcome)


def _done(task: dict[str, Any], use_tasks: bool) -> bool:
    """Задача виконана в плані: подія (задача з Tasks — ще й закрита); з Tasks без часу — завжди; мамина
    без часу чи «не вмістилось» — має задачу в Tasks (без `use_tasks` задача без часу виконана завжди)."""
    written = task["written"]
    if _removed(task):
        return True
    if task["needs_time"]:
        evented = bool(written["event_id"]) and (task["source"] != "tasks" or bool(written["closed"]))
        return evented or (use_tasks and task["source"] == "speech" and bool(written["tasks_id"]))
    return not use_tasks or task["source"] == "tasks" or bool(written["tasks_id"])


def _decide_task_written(snapshot: dict[str, Any] | None, details: dict[str, Any]) -> plan.Decision:
    """Id однієї події записується лише за того самого «записується» (`writing_started`)."""
    same = (
        snapshot is not None
        and snapshot.get("plan_id") == details["plan_id"]
        and snapshot.get("state") == plan.WRITING
        and snapshot.get("writing_started") == details["started"]
    )
    if not same or snapshot is None:
        return plan.Decision(None, "lost")
    marks = {details["task_id"]: details["event_id"]}
    return plan.Decision(
        _with_tasks(snapshot, [_mark(t, marks.get(t["task_id"])) for t in tasks_of(snapshot)]), "ok"
    )


# ------------------------------------------------------------------ tasks


WHEN_EXIT_FIELDS = ("when_misses", "untimed_offered", "ask_first", "due_day", "from_add")


def _normalized(task: dict[str, Any]) -> dict[str, Any]:
    """Задача у форматі F2; поля, яких немає в документі S3, — за замовчуванням (на час, без дня)."""
    return (
        {
            "task_id": task["task_id"],
            "title": task["title"],
            "needs_time": task.get("needs_time", True),
            "duration_min": task.get("duration_min"),
            "start_local": task.get("start_local"),
            "constraints": task.get("constraints") or {"day": None},
            "order": task.get("order", int(str(task["task_id"]).lstrip("t") or 1) - 1),
            "source": task.get("source", "speech"),
            "written": task.get("written") or {"event_id": None, "tasks_id": None, "closed": False},
        }
        | ({"origin_tasks_id": task["origin_tasks_id"]} if task.get("origin_tasks_id") else {})
        | ({"origin_due": task["origin_due"]} if task.get("origin_due") else {})
        | ({"when_set": True} if task.get("when_set") else {})
        | ({"from_now": True} if task.get("from_now") else {})
        | ({"end_local": task["end_local"]} if task.get("end_local") else {})
        | {key: task[key] for key in WHEN_EXIT_FIELDS if task.get(key)}
    )


def _with_tasks(draft: dict[str, Any], tasks: list[dict[str, Any]]) -> dict[str, Any]:
    return {k: v for k, v in draft.items() if k != "task"} | {"tasks": tasks}


def _without_shown(draft: dict[str, Any]) -> dict[str, Any]:
    """Без полів показу й без відмови (`plan.REFUSAL`): новий показ чи питання знімає «ні»."""
    gone = ("fingerprint", "start", "end", "writing_started", *plan.REFUSAL)
    return {k: v for k, v in draft.items() if k not in gone}


def _written(task: dict[str, Any]) -> bool:
    return bool(task["written"]["event_id"])


def _mark(task: dict[str, Any], own: str | None) -> dict[str, Any]:
    return task if own is None else task | {"written": task["written"] | {"event_id": own}}


def _in_tasks(task: dict[str, Any]) -> bool:
    """Мамина задача, яку цей план уже записав у Tasks: більше не розставляється."""
    return task["source"] == "speech" and bool(task["written"]["tasks_id"])


def _listed(draft: dict[str, Any]) -> list[dict[str, Any]]:
    """Задачі для питання «що важливіше?»: усі ще не записані (ні подією, ні в Tasks)."""
    return [t for t in _open_tasks(draft) if not _in_tasks(t)]


def _from_tasks(calendar: GoogleWork, already: int) -> list[dict[str, Any]]:
    """Відкриті задачі Google Tasks — кандидати без часу після надиктованих, без повторів за id."""
    seen: set[str] = set()
    found: list[dict[str, Any]] = []
    for item in calendar.list_open_tasks():
        if item.id in seen:
            continue
        seen.add(item.id)
        n = already + len(found)
        task = {
            "task_id": f"t{n + 1}",
            "title": item.title,
            "needs_time": False,
            "order": n,
            "source": "tasks",
        }
        origin_due = item.due.isoformat() if item.due else ""
        found.append(_normalized(task | {"origin_tasks_id": item.id, "origin_due": origin_due}))
    return found


def _open_tasks(draft: dict[str, Any]) -> list[dict[str, Any]]:
    """Незаписані задачі плану в порядку `order`; прибрані правкою — ніде."""
    tasks = (t for t in tasks_of(draft) if not _written(t) and not _removed(t))
    return sorted(tasks, key=lambda t: t["order"])


def _removed(task: dict[str, Any]) -> bool:
    return bool(task["constraints"].get("removed"))


def _new_tasks(drafts: list[dict[str, Any]], already: int, *, from_add: bool = False) -> list[dict[str, Any]]:
    """Нові задачі чернетки; задачі «додай» (`start(…, week=False)`) несуть `from_add` — їхня названа година
    може бути будь-коли (proposal-content)."""
    mark = {"from_add": True} if from_add else {}
    return [
        _normalized(d | {"task_id": f"t{already + n + 1}", "order": already + n} | mark)
        for n, d in enumerate(drafts)
    ]


def _task_spec(task: dict[str, Any], bound: datetime | None = None) -> TaskSpec:
    """Задача для розстановки; «від зараз» (`from_now`) починається не раніше `bound` (межа вільних задач,
    місцевий час) і кінчається, як названо, — кінець не пізніший за межу лишає назване (минуле) як є."""
    start_local = datetime.fromisoformat(task["start_local"]) if task.get("start_local") else None
    duration = int(task["duration_min"] or ADD_DEFAULT_MIN)
    if task.get("from_now") and start_local is not None and bound is not None and bound > start_local:
        end = (
            datetime.fromisoformat(task["end_local"])
            if task.get("end_local")
            else bound + timedelta(minutes=duration)
        )
        if end > bound:
            start_local, duration = bound, int((end - bound).total_seconds() // 60)
    day = task["constraints"].get("day")
    not_before = task["constraints"].get("not_before_local")
    return TaskSpec(
        task["task_id"],
        task["title"],
        duration,
        start_local,
        date.fromisoformat(day) if day else None,
        _hhmm(not_before) if not_before else None,
        far=bool(task.get("from_add")),
    )


# ------------------------------------------------------------------ parsing


def _parse_tasks(ai: AI, text: str, now: datetime, tz: ZoneInfo) -> list[dict[str, Any]]:
    """Задачі з мовлення; відповідь одним об'єктом (модель F1) — одна задача."""
    answer = ai.generate_json("parse_task", _task_prompt(text, now, tz), TASKS_SCHEMA)
    raw = answer.get("tasks")
    items = raw if isinstance(raw, list) else ([answer] if answer.get("title") else [])
    drafts = [d for d in (_task_draft(item, text) for item in items if isinstance(item, dict)) if d["title"]]
    return _one_per_start(drafts)


def _one_per_start(drafts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Справи з тим самим початком — одна подія з обома назвами (J-5 1c, 3e; відгук 006: зустріч і місце)."""
    merged: list[dict[str, Any]] = []
    by_start: dict[str, dict[str, Any]] = {}
    for draft in drafts:
        start = draft["start_local"]
        if start is None or start not in by_start:
            merged.append(draft)
            if start is not None:
                by_start[start] = draft
            continue
        first = by_start[start]
        first["title"] = f"{first['title']}, {draft['title']}"
        named = [m for m in (first["duration_min"], draft["duration_min"]) if m is not None]
        first["duration_min"] = max(named) if named else None
    return merged


def _task_draft(item: dict[str, Any], text: str) -> dict[str, Any]:
    duration = item.get("duration_min")
    needs_time = item.get("needs_time") is not False
    return {
        "title": str(item.get("title") or "").strip(),
        "needs_time": needs_time,
        "start_local": _start_local(item.get("start_local")) if needs_time else None,
        "constraints": {"day": _day(item.get("day")) if needs_time else None},
        "duration_min": duration if needs_time and isinstance(duration, int) and duration > 0 else None,
    }


def _start_local(value: Any) -> str | None:
    """Лише дата й час; дата без часу в полі часу — «час не названо» (як F1)."""
    if not isinstance(value, str) or "T" not in value:
        return None
    try:
        return datetime.fromisoformat(value).replace(tzinfo=None).isoformat()
    except ValueError:
        return None


def _day(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10]).isoformat()
    except ValueError:
        return None


def _task_prompt(
    text: str, now: datetime, tz: ZoneInfo
) -> (
    str
):  # зміна — спершу eval `parse_task` з фраз `poc/spike_proposal_content.py` (proposal-content, Deferred)
    """Підказка розбору: дні тижня в поясі календаря (модель погано їх рахує) і правила полів."""
    now = now.astimezone(tz)
    days = "; ".join(
        f"{WEEKDAYS[(now + timedelta(days=n)).weekday()]} — {(now + timedelta(days=n)).date().isoformat()}"
        for n in range(8)
    )
    return (
        "Мама надиктувала одну чи кілька задач. "
        'Кожна окрема дія — окрема задача ("купити ліки і хліб" — дві), '
        "але одна зустріч з людиною чи місцем — одна задача, місце в назві "
        '("об 11-й Ганна, ми їдемо у Фрайбург" — одна: "Зустріч з Ганною, Фрайбург"). '
        "Для кожної: title — коротка назва з великої літери; "
        "needs_time — true для дзвінків, візитів, зустрічей, роботи, будь-чого, що робиться в певний час; "
        "false лише для покупок і дрібних справ, які мама робить «колись»; "
        "start_local — дата й час (YYYY-MM-DDTHH:MM:SS) лише якщо мама назвала годину, "
        "інакше null — не вигадуй годину; "
        "day — дата (YYYY-MM-DD), якщо мама назвала день («завтра», «у четвер»), інакше null; "
        "duration_min — тривалість у хвилинах лише якщо мама її назвала, інакше null.\n"
        f"Зараз {now.isoformat()}. Дні: {days}. Назва дня тижня без «наступного» — найближчий такий день, "
        "сьогоднішній теж.\n"
        f"Задачі: {text}"
    )


def _duration_prompt(text: str) -> str:
    return (
        "Скільки хвилин триває задача за цією відповіддю? duration_min — ціле число або null.\n"
        f"Відповідь: {text}"
    )


# ------------------------------------------------------------------ limits (time-limits F2)


def _saved_limits(deps: Deps) -> Limits | None:
    doc = deps.store.get(deps.account_id, LIMITS_PATH)
    if doc is None:
        return None
    return Limits(frozenset(int(d) for d in doc["days"]), _hhmm(doc["start_local"]), _hhmm(doc["end_local"]))


def _limits_from(answer: dict[str, Any], saved: Limits | None) -> tuple[Limits | None, bool]:
    """(межі, чи записувати): «так» — збережені без запису; нічого не названо й не «так» — питання ще раз;
    названі поля замінюють свої поля збережених меж, неназвані — з них; без збережених — усе назвати."""
    named_days = [int(d) for d in answer.get("days") or [] if isinstance(d, int) and 0 <= d <= 6]
    start, end = _maybe_hhmm(answer.get("start_local")), _maybe_hhmm(answer.get("end_local"))
    if not named_days and start is None and end is None and not answer.get("same_as_last"):
        return None, False
    base = saved
    days = frozenset(named_days) if named_days else (base.days if base else frozenset())
    start = start or (base.start_local if base else None)
    end = end or (base.end_local if base else None)
    if not days or start is None or end is None or start >= end:
        return None, False
    chosen = Limits(days, start, end)
    return chosen, chosen != saved


def _limits_doc(limits: Limits) -> dict[str, Any]:
    return {
        "days": sorted(limits.days),
        "start_local": limits.start_local.strftime("%H:%M"),
        "end_local": limits.end_local.strftime("%H:%M"),
    }


def _limits_text(limits: Limits) -> str:
    days = sorted(limits.days)
    if days == list(range(7)):
        named = "щодня"
    elif days == list(range(5)):
        named = "будні"
    else:
        named = ", ".join(WEEKDAYS[d] for d in days)
    return f"{named}, {limits.start_local:%H:%M}–{limits.end_local:%H:%M}"


def _hhmm(value: str) -> time:
    return time.fromisoformat(value)


def _maybe_hhmm(value: Any) -> time | None:
    if not isinstance(value, str):
        return None
    try:
        return time.fromisoformat(value)
    except ValueError:
        return None


def _limits_prompt(text: str) -> str:
    return (
        "Мама каже, коли вона взагалі може робити задачі. "
        "same_as_last — true, якщо вона погоджується з минулими межами («так», «як минулого разу»); "
        "days — дні, які вона назвала (0 — понеділок … 6 — неділя; «будні» — 0–4; «щодня» — 0–6; "
        "«крім неділі» — без 6), інакше порожній список; "
        "start_local і end_local — години (HH:MM), якщо названо, інакше null. "
        f"is_answer — {IS_ANSWER_HINT}; {IS_ANSWER_TRUE}.\n"
        f"Відповідь: {text}"
    )


# ------------------------------------------------------------------ priorities (priorities F2)


def _reordered(draft: dict[str, Any], answer: dict[str, Any]) -> list[dict[str, Any]] | None:
    """Названі номери — першими в названому порядку, решта — після них; значення `order` незаписаних задач
    переставляються між собою, записані не змінюються; номери в `timed` ставлять задачі з Tasks на час
    (порядку не змінюють); ні `same`, ні чинного номера в `order` чи `timed` — `None`."""
    listed = _listed(draft)
    numbers = [n for n in answer.get("order") or [] if isinstance(n, int) and 1 <= n <= len(listed)]
    timed_ids = {
        listed[n - 1]["task_id"]
        for n in answer.get("timed") or []
        if isinstance(n, int) and 1 <= n <= len(listed) and listed[n - 1]["source"] == "tasks"
    }
    picked = [] if answer.get("same") else [listed[n - 1] for n in dict.fromkeys(numbers)]
    if not answer.get("same") and not picked and not timed_ids:
        return None
    ranked = picked + [t for t in listed if t not in picked]
    slots = sorted(t["order"] for t in listed)
    new_order = {t["task_id"]: slot for t, slot in zip(ranked, slots, strict=True)}
    tasks = []
    for t in tasks_of(draft):
        t = t | {"order": new_order.get(t["task_id"], t["order"])}
        tasks.append(t | {"needs_time": True} if t["task_id"] in timed_ids else t)
    return sorted(tasks, key=lambda t: t["order"])


def _next_order(draft: dict[str, Any]) -> int:
    return max((t["order"] for t in tasks_of(draft)), default=-1) + 1


def _priorities_prompt(draft: dict[str, Any], text: str) -> str:
    listed = "\n".join(f"{n}. {t['title']}" for n, t in enumerate(_listed(draft), start=1))
    return (
        "Асистент показав мамі список задач і спитав, що з цього найважливіше.\n"
        f"{listed}\n"
        "order — номери зі списку, які мама назвала, від найважливішого (назву задачі переклади в її номер); "
        "same — true, якщо мама каже «все однаково», «не важливо», «не знаю»; "
        "timed — номери задач, які мама просить поставити на час, інакше порожній список. "
        "Номер, названий лише «на час», не додавай в order — "
        "order тільки для того, що мама назвала важливішим (у «спершу X, а Y теж на час» Y — лише в timed). "
        f"is_answer — {IS_ANSWER_HINT}; {IS_ANSWER_TRUE}.\n"
        f"Відповідь: {text}"
    )


# ------------------------------------------------------------------ voice edits (voice-edits F2)


def _edited(draft: dict[str, Any], answer: dict[str, Any]) -> list[dict[str, Any]] | None:
    """Задачі чернетки з однією правкою задачі за номером у `_listed` (злиття — за `numbers`); нечитана правка
    — `None`."""
    listed = _listed(draft)
    number, kind = answer.get("number"), answer.get("op")
    if kind == "merge":
        return _merged(draft, listed, answer.get("numbers"))
    if kind not in EDIT_KINDS or not isinstance(number, int) or not 1 <= number <= len(listed):
        return None
    if kind == "split":
        return _split(draft, listed[number - 1], answer.get("titles"))
    changed = _edit_task(listed[number - 1], kind, answer)
    if changed is None:
        return None
    return [changed if t["task_id"] == changed["task_id"] else t for t in tasks_of(draft)]


def _edit_task(task: dict[str, Any], kind: str, answer: dict[str, Any]) -> dict[str, Any] | None:
    """Одна правка одної задачі (Seam voice-edits); бракує потрібного поля — `None`."""
    constraints = dict(task["constraints"])
    if kind == "remove":
        return task | {"constraints": constraints | {"removed": True}}
    if kind == "untimed":
        return task | {"needs_time": False}
    if kind in ("end", "duration"):
        return _resized(task, kind, answer)
    if kind == "rename":
        title = str(answer.get("title") or "").strip().strip("«»\"'").strip()
        return task | {"title": title} if title else None
    if kind == "not_before":
        not_before = _maybe_hhmm(answer.get("not_before_local"))
        if not_before is None:
            return None
        return _untied(task) | {
            "start_local": None,
            "when_set": True,
            "constraints": constraints | {"not_before_local": f"{not_before:%H:%M}"},
        }
    start_local, day = _start_local(answer.get("start_local")), _day(answer.get("day"))
    own_day = str(task.get("start_local") or "")[:10] or None
    if start_local is None and answer.get("end_local") and day in (None, own_day):
        return _resized(task, "end", answer)  # «з 11-ї до 14-ї» без повтореного початку — зміна кінця
    if start_local is None and answer.get("end_local"):
        return None  # новий день без години й кінець без початку — не одна правка
    if start_local is not None:
        constraints.pop("not_before_local", None)
        moved = _untied(task) | {
            "needs_time": True,
            "start_local": start_local,
            "constraints": constraints | {"day": start_local[:10]},
        }
        # Перенос з названим кінцем («з 11:00 до 14:00 … в неділю», траса 005) — і кінець.
        # Названий кінець, не пізніший за новий початок, — промах, не тиха стара тривалість.
        return _resized(moved, "end", answer) if answer.get("end_local") else moved
    if day is not None:
        return _untied(task) | {
            "needs_time": True,
            "start_local": None,
            "when_set": True,
            "constraints": constraints | {"day": day},
        }
    return None


def _merged(draft: dict[str, Any], listed: list[dict[str, Any]], numbers: Any) -> list[dict[str, Any]] | None:
    """«це одна зустріч»: рядки одного дня з годиною — одна подія від найранішого початку до найпізнішого
    кінця, назви за початком через «, »; решта злитих прибрані; менше двох, рядок без години чи різні дні —
    `None`."""
    if numbers is None:
        rows = [t for t in listed if t.get("start_local")]
    elif isinstance(numbers, list) and all(isinstance(n, int) and 1 <= n <= len(listed) for n in numbers):
        rows = [listed[n - 1] for n in dict.fromkeys(numbers)]
    else:
        return None
    if len(rows) < 2 or not all(t.get("start_local") for t in rows):
        return None
    if len({t["start_local"][:10] for t in rows}) != 1:
        return None
    rows = sorted(rows, key=lambda t: (t["start_local"], t["order"]))
    begin = datetime.fromisoformat(rows[0]["start_local"])
    end = max(_task_end(t) for t in rows)
    merged = _untied(rows[0]) | {
        "title": ", ".join(t["title"] for t in rows),
        "duration_min": int((end - begin).total_seconds() // 60),
    }
    gone = {t["task_id"] for t in rows[1:]}
    return [
        merged if t["task_id"] == merged["task_id"]
        else t | {"constraints": t["constraints"] | {"removed": True}} if t["task_id"] in gone
        else t
        for t in tasks_of(draft)
    ]  # fmt: skip


def _task_end(task: dict[str, Any]) -> datetime:
    start = datetime.fromisoformat(task["start_local"])
    return start + timedelta(minutes=int(task.get("duration_min") or ADD_DEFAULT_MIN))


def _split(draft: dict[str, Any], task: dict[str, Any], titles: Any) -> list[dict[str, Any]] | None:
    """«це дві окремі»: частини — назви моделі (≥ 2) чи назва рядка через «, »; підряд від початку рядка,
    кожна з його тривалістю; нові частини — нові задачі в кінці списку; менше двох частин — `None`."""
    given = [str(x).strip() for x in titles] if isinstance(titles, list) else []
    parts = [x for x in given if x]
    if len(parts) < 2:
        parts = [x.strip() for x in str(task["title"]).split(", ") if x.strip()]
    if len(parts) < 2:
        return None
    minutes = int(task.get("duration_min") or ADD_DEFAULT_MIN)
    first = _untied(task) | {"title": parts[0], "duration_min": minutes}
    start = task.get("start_local")
    already = _next_order(draft)
    added = []
    for n, title in enumerate(parts[1:]):
        begin = _plus(start, minutes * (n + 1)) if start else None
        constraints = {k: v for k, v in task["constraints"].items() if k != "removed"}
        if begin is not None:
            constraints = constraints | {"day": begin[:10]}
        part = {k: v for k, v in _untied(task).items() if k not in ("origin_tasks_id", "origin_due")} | {
            "task_id": f"t{already + n + 1}",
            "order": already + n,
            "title": title,
            "duration_min": minutes,
            "start_local": begin,
            "constraints": constraints,
            "written": {"event_id": None, "tasks_id": None, "closed": False},
        }
        added.append(part)
    return [first if t["task_id"] == task["task_id"] else t for t in tasks_of(draft)] + added


def _plus(start: str, minutes: int) -> str:
    return (datetime.fromisoformat(start) + timedelta(minutes=minutes)).isoformat(timespec="seconds")


def _resized(task: dict[str, Any], kind: str, answer: dict[str, Any]) -> dict[str, Any] | None:
    """Новий кінець того самого дня («до 14-ї») чи тривалість («на три години») від того самого початку;
    кінець не пізніше початку, тривалість не більше нуля чи задача без початку — `None` (промах)."""
    start = task.get("start_local")
    if not start:
        return None
    if kind == "duration":
        minutes = answer.get("duration_min")
        return task | {"duration_min": minutes} if isinstance(minutes, int) and minutes > 0 else None
    end = _maybe_hhmm(answer.get("end_local"))
    if end is None:
        return None
    minutes = _minutes_between(start, f"{start[:10]}T{end:%H:%M}:00")
    return (
        {k: v for k, v in task.items() if k != "end_local"} | {"duration_min": minutes} if minutes else None
    )


def _untied(task: dict[str, Any]) -> dict[str, Any]:
    """Задача без «від зараз» і названого кінця: правка часу голосом їх скасовує (when-answer-all)."""
    return {k: v for k, v in task.items() if k not in ("from_now", "end_local")}


def _listed_row(task: dict[str, Any]) -> str:
    """Рядок пропозиції для моделі: назва і, коли час названо, «<день> HH:MM–HH:MM» — щоб «викинь 12-ту
    годину» знайшла свій рядок (траса 005)."""
    start = task.get("start_local")
    if not start:
        return str(task["title"])
    begin = datetime.fromisoformat(start)
    end = begin + timedelta(minutes=int(task.get("duration_min") or ADD_DEFAULT_MIN))
    return f"{task['title']} — {begin.date().isoformat()} {begin:%H:%M}–{end:%H:%M}"


def _answer_prompt(draft: dict[str, Any], text: str, now: datetime, tz: ZoneInfo) -> str:
    """Підказка `parse_edit` з визначеннями видів, як у спайку (`poc/spike_answer_plan.py`, 51/51)."""
    listed = "\n".join(f"{n}. {_listed_row(t)}" for n, t in enumerate(_listed(draft), start=1))
    now = now.astimezone(tz)
    days = "; ".join(
        f"{WEEKDAYS[(now + timedelta(days=n)).weekday()]} — {(now + timedelta(days=n)).date().isoformat()}"
        for n in range(8)
    )
    return (
        "Асистент показав мамі пропозицію записати в календар і спитав «Записати?». "
        "Мама відповіла фразою нижче.\n"
        f"Пропозиція:\n{listed}\n"
        "kind — edit, якщо фраза міняє пропозицію (навіть коли починається з «ні» чи «так»); "
        "add — якщо фраза називає ще одну справу, яку записати (наприклад «додай задачу …», «і ще …», "
        "«купити хліб»); new_command — якщо це питання чи інше прохання, не про пропозицію і не нова справа "
        "(наприклад «що в мене завтра?», «які в мене задачі?»); unclear — інакше. "
        f"{PLAN_OPS}{DECLINED_RULE if draft.get('declined_at') else SAME_AGAIN}"
        "day — YYYY-MM-DD; start_local — YYYY-MM-DDTHH:MM:SS, лише "
        "якщо названо нову годину початку; end_local — HH:MM у 24-годинному часі, пізніше за початок "
        "(після початку 11:00 «до 2:00» — 14:00); "
        "для move з названим кінцем — і end_local; duration_min — хвилини; "
        "not_before_local — HH:MM. Неназване — null.\n"
        f"Зараз {now.isoformat()}. Дні: {days}. Назва дня тижня без «наступного» — найближчий такий день, "
        "сьогоднішній теж.\n"
        f"Мама: {text}"
    )


def _day_words(day: str) -> str:
    """«21 листопада» — день для «Записати в список задач до …»."""
    when = date.fromisoformat(day)
    return f"{when.day} {MONTHS[when.month - 1]}"
