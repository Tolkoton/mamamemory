"""Розмову веде модель (model-leads, задача 504): одна модель (`models["lead"]`) бачить усю розмову і сама
кличе інструменти; код виконує інструменти, тримає «так» людини перед кожним записом, зміною чи видаленням у
Google Calendar і Google Tasks і після запису каже, що справді записано, прочитавши це з Google.

Контракт — `.engine/slices/model-leads.md`.
Не робить: сторінки (поле, 🎤 ➤ ＋, картки — як були), старого шляху (він лишається за `Config.lead`), фото
й файлів (＋ — чинний `cases.add_file`).
"""

import dataclasses
import hashlib
import json
import time
import uuid
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from google.genai import errors, types

from mamamemory import cases, matching, planning, tools
from mamamemory.access import Session
from mamamemory.config import Config
from mamamemory.integrations.ai import AI, DeadlinePassed
from mamamemory.integrations.google_work import GoogleWork, TaskItem, event_id
from mamamemory.integrations.store import Store
from mamamemory.planning import schedule
from mamamemory.replies import (
    Card,
    CardItem,
    CardSection,
    Document,
    PlanView,
    Question,
    Reply,
    ReplyTo,
)

LEAD = "lead"
PLANS = "lead_plans"
PLAN_PREFIX = "lead-"
MAX_STEPS = 8
HISTORY_TURNS = 30
HISTORY_BYTES = 400_000
TOOL_RESULT_CHARS = 20_000
CUT_RESULT_CHARS = 2_000
PLAN_LIFE = timedelta(minutes=10)
"""J-5 S6, AC-12: «мовчить 10 хвилин → пропозиція сіріє»."""
CUT = "…обрізано"
FAILED_MARK = "(фраза не вдалася)"
NOT_VALID = "Цей план уже не діє."
LIVE = ("shown", "declined")
NOTE_NOT_YES = "Застосунок: на план «так» не сказано — нічого не записано; план більше не чекає."
NOTE_DECLINED = "Застосунок: план відхилено, нічого не записано; план більше не чекає."
NOTE_SAID_YES = "Застосунок: людина сказала «так» на план; виконано: {}"
NOTE_PRESSED = "Застосунок: людина натиснула «Так» під планом; виконано: {}"

SYSTEM = """Ти — «Мамина пам'ять»: голосовий помічник літньої жінки (і її сина). Відповідаєш українською,
коротко й просто. Текст людини — розпізнаний голос, у ньому бувають помилки й слова-паразити.

Що ти вмієш (інструменти):
- calendar_list — події Google Calendar за дні; tasks_list — задачі Google Tasks (з id). Це читання для тебе.
- show_tasks — показати людині список її задач карткою; show_schedule — показати карткою, що заплановано з дня
  from по день to. Коли людина питає, які в неї задачі чи що в неї заплановано, — покажи карткою,
  не переказуй.
- propose_changes — ЄДИНИЙ спосіб щось записати, змінити, позначити виконаним чи видалити в Calendar
  або Tasks.
  Він нічого не пише: застосунок покаже людині план з кнопкою «Так», і запише лише після її «так».
  Після propose_changes скажи одне коротке речення; рядки плану й питання «Записати?» застосунок додасть сам.
- case_list, case_create, case_note, case_read — справи (папки) з нотатками; пишуться одразу.
- help — що вміє застосунок; journal_working_on — записати, над чим людина зараз працює; journal_ask — що вона
  робила; document_find, documents_list, case_show_material — документи й файли справ; case_move — перекласти
  вже збережений матеріал в іншу справу.
- Фото й файлів у цій розмові немає: якщо людина про них говорить — чесно скажи, що фото не бачиш, і як
  його додати (кнопка ＋ внизу).

Правила:
- Спершу подивись (calendar_list / tasks_list), потім пропонуй: id для змін і видалень бери лише зі списку.
- Подія — коли є час; без часу — задача (з датою, якщо дата відома). Тривалість не названо — 1 година.
- Якщо людина виправляє попередній план — запропонуй виправлений план цілком (propose_changes ще раз).
- Перепитуй лише тоді, коли без цього справді не обійтись; одне коротке питання.
- Не вигадуй, що записано, якщо застосунок не повідомив «виконано». До «так» нічого не записано: після
  propose_changes не кажи «записала», «додала», «поставила» — кажи «пропоную».
- «Так» разом з уточненням чи зміною («так, з 11-ї до 14-ї») — це правка: запропонуй виправлений план цілком;
  не проси натиснути кнопку.
- Кілька покупок чи справ в одній фразі — окремі задачі, по одній на кожну.
"""

# ------------------------------------------------------------------ declarations


def _declare(name: str, description: str, properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {
        "name": name,
        "description": description,
        "parameters_json_schema": {"type": "object", "properties": properties, "required": required},
    }


OPS = (
    "calendar_add",
    "calendar_update",
    "calendar_delete",
    "task_add",
    "task_update",
    "task_complete",
    "task_delete",
)
CHANGE = {
    "type": "object",
    "properties": {
        "op": {"type": "string", "enum": list(OPS)},
        "id": {"type": "string", "description": "id події чи задачі зі списку (для update/complete/delete)"},
        "title": {"type": "string"},
        "start": {"type": "string", "description": "подія: локальний час YYYY-MM-DDTHH:MM"},
        "end": {"type": "string", "description": "подія: локальний час YYYY-MM-DDTHH:MM"},
        "due": {"type": "string", "description": "задача: дата YYYY-MM-DD"},
    },
    "required": ["op"],
}
DAYS = {
    "from": {"type": "string", "description": "YYYY-MM-DD"},
    "to": {"type": "string", "description": "YYYY-MM-DD"},
}
OWN = [
    _declare(
        "calendar_list", "Події календаря з дня from по день to включно (для тебе, не для показу).", DAYS,
        ["from", "to"],
    ),
    _declare("tasks_list", "Відкриті задачі Google Tasks (id, назва, дата) — для тебе, не показ.", {}, []),
    _declare("show_tasks", "Показати людині картку з усіма її відкритими задачами.", {}, []),
    _declare(
        "show_schedule", "Показати людині картку: що заплановано з дня from по день to включно.", DAYS,
        ["from", "to"],
    ),
    _declare(
        "propose_changes", "Запропонувати людині зміни в Calendar/Tasks; запишуться лише після її «так».",
        {"changes": {"type": "array", "items": CHANGE}}, ["changes"],
    ),
    _declare("case_list", "Усі справи (папки) і скільки в кожній нотаток і файлів.", {}, []),
    _declare("case_create", "Створити справу (папку).", {"name": {"type": "string"}}, ["name"]),
    _declare(
        "case_note", "Записати нотатку у справу (справу буде створено, якщо її немає).",
        {"case": {"type": "string"}, "text": {"type": "string"}}, ["case", "text"],
    ),
    _declare("case_read", "Нотатки й файли однієї справи.", {"case": {"type": "string"}}, ["case"]),
]  # fmt: skip
OLD = {
    tool.name: tool
    for tool in (
        tools.help,
        tools.document_find,
        tools.documents_list,
        tools.case_show_material,
        tools.journal_working_on,
        tools.journal_ask,
        tools.case_move,
    )
}
"""Готові інструменти старого набору, яких ескіз не мав (Q6): кожен дає `Reply`, і фраза закінчується ним."""


def declarations() -> list[types.FunctionDeclaration]:
    own = [types.FunctionDeclaration(**item) for item in OWN]
    old = [
        types.FunctionDeclaration(
            name=tool.name, description=tool.description, parameters_json_schema=tool.parameters_json_schema
        )
        for tool in OLD.values()
    ]
    return own + old


# ------------------------------------------------------------------ the phrase


@dataclasses.dataclass
class _Phrase:
    """Одна фраза людини: її вхід, історія розмови й те, що інструменти зробили за цю фразу."""

    session: Session
    text: str
    ai: AI
    calendar: GoogleWork
    store: Store
    config: Config
    now: datetime
    deadline: datetime
    conversation: str | None
    message_id: str
    clock: Callable[[], datetime]
    sleep: Callable[[float], None]
    history: list[dict[str, Any]]
    plan: str | None = None
    card: Reply | None = None
    malformed_retried: bool = False


def turn(
    session: Session,
    text: str,
    reply_to: ReplyTo | None,
    *,
    ai: AI,
    calendar: GoogleWork,
    store: Store,
    config: Config,
    now: datetime,
    deadline: datetime,
    conversation: str | None,
    message_id: str,
    clock: Callable[[], datetime],
    sleep: Callable[[float], None] = time.sleep,
) -> Reply:
    """Flow: повтор того самого `message_id` → збережена відповідь; продовження фрази, що впала; інакше крок
    «так» (Q3) → модель з інструментами → відповідь (план, картка, готова відповідь інструмента чи текст
    моделі)."""
    state = _load(session, store, conversation)
    last = json.loads(state["last"]) if state.get("last") else None
    if last is not None and last.get("message_id") == message_id:
        return reply_load(last["reply"])
    phrase = _Phrase(
        session, text, ai, calendar, store, config, now, deadline, conversation, message_id, clock, sleep,
        list(json.loads(state["history"])) if state.get("history") else [], plan=state.get("plan"),
    )  # fmt: skip
    if _continuing(phrase.history, message_id):
        phrase.history.pop()  # закривальний «(фраза не вдалася)» — цикл іде далі з цього місця
        proposed = _own_plan(phrase, state.get("plan"))
        phrase.plan = state.get("plan") if proposed else None
        return _run(phrase, state, proposed_before=proposed)
    note = state.get("note")
    answered = _on_plan(phrase, reply_to)
    if isinstance(answered, Reply):
        return answered
    notes = [n for n in (note, answered) if n]
    said = "".join(f"[{n}]\n" for n in notes) + text
    phrase.history.append(_entry(_user(said), message_id, human=True))
    state["note"] = None
    return _run(phrase, state, proposed_before=False)


def _run(phrase: _Phrase, state: dict[str, Any], *, proposed_before: bool) -> Reply:
    """Цикл моделі; збій — історія з усім завершеним до збою і «(фраза не вдалася)», виняток нагору."""
    try:
        reply, proposed = _loop(phrase)
    except Exception:
        phrase.history.append(_entry(_model(FAILED_MARK), None))
        _save(phrase, state | {"plan": phrase.plan}, last=None)
        raise
    if proposed or (proposed_before and phrase.plan is not None):
        reply = _plan_reply(phrase, reply)
    _save(
        phrase,
        state | {"plan": phrase.plan, "note": None},
        last={"message_id": phrase.message_id, "reply": reply_dump(reply)},
    )
    return reply


def _loop(phrase: _Phrase) -> tuple[Reply, bool]:
    """Кроки моделі до тексту без викликів (чи готової відповіді інструмента), не більше `MAX_STEPS`."""
    system = _system(phrase)
    decls = declarations()
    proposed = False
    for _ in range(MAX_STEPS):
        response = _step(phrase, system, decls)
        content = response.candidates[0].content if response.candidates else None
        parts = (content.parts or []) if content else []
        if not parts:
            raise EmptyAnswer("the model gave no answer")
        model_content = types.Content(role="model", parts=parts)
        found = [part.function_call for part in parts if part.function_call]
        if not found:
            phrase.history.append(_entry(model_content, None))
            text = "".join(p.text for p in parts if p.text and not p.thought).strip()
            if not text and phrase.card is None:
                raise EmptyAnswer("the model said nothing")
            return (phrase.card or Reply(text)), proposed
        answers: list[types.Part] = []
        ready: Reply | None = None
        for function_call in found:
            name = str(function_call.name or "")
            if ready is not None:
                answers.append(_response(function_call, {"not_run": True}))
                continue
            if name == "propose_changes":
                proposed = True
            result, ready = _call(phrase, name, dict(function_call.args or {}))
            answers.append(
                _response(function_call, result if ready is None else {"shown_to_user": ready.text})
            )
        phrase.history.append(_entry(model_content, None))
        phrase.history.append(_entry(types.Content(role="user", parts=answers), None))
        if ready is not None:
            phrase.history.append(_entry(_model(ready.text), None))
            return ready, False
    raise EmptyAnswer("MAX_STEPS without an answer")


class EmptyAnswer(Exception):
    """Модель не дала відповіді (порожньо чи вичерпано кроки) — HTTP-шар покаже «Не вдалося»."""


def _step(phrase: _Phrase, system: str, decls: list[types.FunctionDeclaration]) -> Any:
    """Один крок моделі з повторами: `ServerError` — до 3 спроб (2 с, 4 с), поки є час; зламаний крок — ще
    раз ті самі `contents`, один раз на фразу."""
    contents = [types.Content.model_validate(item["content"]) for item in phrase.history]
    attempt = 0
    while True:
        if phrase.clock() >= phrase.deadline:
            raise DeadlinePassed("no time left for the model step")
        attempt += 1
        try:
            response = phrase.ai.lead_step(contents, system, decls)
        except errors.ServerError:
            left = (phrase.deadline - phrase.clock()).total_seconds()
            if attempt >= 3 or left <= phrase.config.call_timeout_s:
                raise
            phrase.sleep(2.0 * attempt)
            continue
        if _malformed(response) and not phrase.malformed_retried:
            phrase.malformed_retried = True
            continue
        return response


def _malformed(response: Any) -> bool:
    finish = response.candidates[0].finish_reason if response.candidates else None
    return getattr(finish, "value", finish) in ("MALFORMED_FUNCTION_CALL", "MALFORMED_RESPONSE")


def _system(phrase: _Phrase) -> str:
    zone = phrase.calendar.timezone()
    local = phrase.now.astimezone(ZoneInfo(zone))
    day = schedule.WEEKDAYS[local.weekday()].lower()
    return f"{SYSTEM}\nЗараз: {day} {local:%Y-%m-%d %H:%M} ({zone})."


def _response(function_call: types.FunctionCall, result: dict[str, Any]) -> types.Part:
    return types.Part(
        function_response=types.FunctionResponse(
            id=function_call.id, name=function_call.name, response=_cut(result, TOOL_RESULT_CHARS)
        )
    )


def _cut(result: dict[str, Any], limit: int) -> dict[str, Any]:
    dumped = json.dumps(result, ensure_ascii=False)
    return result if len(dumped) <= limit else {"cut": dumped[:limit] + CUT}


# ------------------------------------------------------------------ «так» (Q3)


def _on_plan(phrase: _Phrase, reply_to: ReplyTo | None) -> Reply | str | None:
    """Живий план розмови: «так» під ним — запис і підсумок; «ні» — відмова J-5 S6; інша фраза — план знято
    (примітка для моделі). Немає плану — `None`."""
    plan_id = phrase.plan
    doc = _plan(phrase.session, phrase.store, plan_id) if plan_id else None
    if plan_id is None or doc is None:
        phrase.plan = None
        return None
    live = doc.get("state") in LIVE and _fresh(doc, phrase.clock())
    under = reply_to is not None and reply_to.kind == "plan" and reply_to.id == plan_id
    if live and under and planning.plan_yes(phrase.text):
        summary = _write(phrase.session, phrase.store, phrase.calendar, plan_id, doc)
        phrase.plan = None
        said = f"[{NOTE_SAID_YES.format(summary)}]\n{phrase.text}"
        phrase.history += [_entry(_user(said), phrase.message_id, human=True), _entry(_model(summary), None)]
        reply = Reply(summary)
        _save(
            phrase,
            {"plan": None, "note": None},
            last={"message_id": phrase.message_id, "reply": reply_dump(reply)},
        )
        return reply
    if live and under and matching.normal(phrase.text) in planning.WHEN_NO:
        _move(phrase.session, phrase.store, plan_id, ("shown",), "declined")
        reply = Reply(
            planning.DECLINED_TEXT, Question("plan", plan_id, str(doc["fingerprint"])), state="ideal"
        )
        phrase.history += [
            _entry(_user(phrase.text), phrase.message_id, human=True),
            _entry(_model(planning.DECLINED_TEXT), None),
        ]
        _save(
            phrase,
            {"plan": plan_id, "note": None},
            last={"message_id": phrase.message_id, "reply": reply_dump(reply)},
        )
        return reply
    was = doc.get("state")
    phrase.plan = None
    if was in LIVE and _move(phrase.session, phrase.store, plan_id, LIVE, "dropped"):
        return NOTE_DECLINED if was == "declined" else NOTE_NOT_YES
    return None


def _own_plan(phrase: _Phrase, plan_id: str | None) -> bool:
    """План, запропонований раніше в цій самій фразі (продовження після збою), досі живий."""
    doc = _plan(phrase.session, phrase.store, plan_id) if plan_id else None
    return doc is not None and doc.get("message_id") == phrase.message_id and doc.get("state") == "shown"


def _fresh(doc: dict[str, Any], moment: datetime) -> bool:
    return moment - datetime.fromisoformat(str(doc["shown_at"])) <= PLAN_LIFE


def confirm(
    session: Session, plan_id: str, fingerprint: str, *, calendar: GoogleWork, store: Store, now: datetime
) -> Reply:
    """Натиск «так» під планом моделі: живий план з тим самим відбитком, досі план своєї розмови — запис раз і
    підсумок з Google; записаний чи в записі — підсумок без запису; інакше — «Цей план уже не діє.»."""
    doc = _plan(session, store, plan_id)
    if doc is None or doc.get("fingerprint") != fingerprint:
        return Reply(NOT_VALID)
    if doc.get("state") in ("writing", "written"):
        return Reply(_summary(calendar, doc))
    if doc.get("state") not in LIVE or not _fresh(doc, now) or not _current(session, store, plan_id, doc):
        return Reply(NOT_VALID)
    summary = _write(session, store, calendar, plan_id, doc)
    conversation = doc.get("conversation")
    if conversation:
        _update(session, store, conversation, {"plan": None, "note": NOTE_PRESSED.format(summary)})
    return Reply(summary)


def _current(session: Session, store: Store, plan_id: str, doc: dict[str, Any]) -> bool:
    conversation = doc.get("conversation")
    if not conversation:
        return True
    state = store.get(session.account_id, f"{LEAD}/{conversation}") or {}
    return state.get("plan") == plan_id


def _write(session: Session, store: Store, calendar: GoogleWork, plan_id: str, doc: dict[str, Any]) -> str:
    """`shown | declined → writing` раз; зміни по одній (збій однієї не зупиняє решти) → `written`;
    підсумок."""
    if not _move(session, store, plan_id, LIVE, "writing"):
        fresh = _plan(session, store, plan_id) or doc
        return _summary(calendar, fresh)
    changes = json.loads(doc["changes"])
    ids: list[str | None] = []
    for index, change in enumerate(changes):
        try:
            ids.append(_apply(calendar, plan_id, index, change))
        except DeadlinePassed:
            ids.append(None)
        except Exception:
            ids.append(None)
    written = doc | {"state": "written", "ids": json.dumps(ids)}
    store.set(session.account_id, f"{PLANS}/{plan_id}", written)
    return _summary(calendar, written)


def _apply(calendar: GoogleWork, plan_id: str, index: int, change: dict[str, Any]) -> str | None:
    op, zone = change["op"], ZoneInfo(calendar.timezone())
    if op == "calendar_add":
        start = _local(change["start"], zone)
        end = _local(change["end"], zone) if change.get("end") else start + timedelta(hours=1)
        return calendar.insert_event(event_id(plan_id, str(index)), change["title"], start, end)
    if op == "calendar_update":
        if change.get("title"):
            calendar.patch_event(change["id"], change["title"])
        if change.get("start") or change.get("end"):
            current = calendar.get_event(change["id"])
            if current is not None:
                start = _local(change["start"], zone) if change.get("start") else current.start
                end = (
                    _local(change["end"], zone)
                    if change.get("end")
                    else start + (current.end - current.start)
                )
                calendar.move_event(change["id"], start, end)
        return str(change["id"])
    if op == "calendar_delete":
        calendar.delete_event(change["id"])
        return str(change["id"])
    if op == "task_add":
        due = date.fromisoformat(change["due"]) if change.get("due") else None
        return calendar.insert_task(change["title"], due)
    if op == "task_update":
        due = date.fromisoformat(change["due"]) if change.get("due") else None
        calendar.patch_task(change["id"], title=change.get("title") or None, due=due)
        return str(change["id"])
    if op == "task_complete":
        calendar.complete_task(change["id"])
        return str(change["id"])
    if op == "task_delete":
        calendar.delete_task(change["id"])
        return str(change["id"])
    return None


# ------------------------------------------------------------------ the summary (Q4): read from Google


def _summary(calendar: GoogleWork, doc: dict[str, Any]) -> str:
    changes = json.loads(doc["changes"])
    ids = (
        json.loads(doc["ids"])
        if doc.get("ids")
        else [_known_id(calendar, doc, i, c) for i, c in enumerate(changes)]
    )
    titles = json.loads(doc.get("titles") or "[]") or [""] * len(changes)
    zone = ZoneInfo(calendar.timezone())
    lines = [
        _said_done(calendar, zone, change, found, title)
        for change, found, title in zip(changes, ids, titles, strict=False)
    ]
    return "\n".join(["Ось що тепер у Google:", *lines])


def _known_id(calendar: GoogleWork, doc: dict[str, Any], index: int, change: dict[str, Any]) -> str | None:
    """Id зміни плану, що лишився в `writing` без `ids` (обрив посеред запису): подія — той самий `event_id`,
    що дає запис; задача — відкрита з тією самою назвою; зміна наявного — його id."""
    op = change["op"]
    if op == "calendar_add":
        return event_id(str(doc.get("plan_id") or ""), str(index)) if doc.get("plan_id") else None
    if op == "task_add":
        same = [
            t for t in calendar.list_open_tasks() if t.title.casefold() == str(change.get("title")).casefold()
        ]
        return same[-1].id if same else None
    return str(change.get("id") or "") or None


def _said_done(
    calendar: GoogleWork, zone: ZoneInfo, change: dict[str, Any], found: str | None, before: str
) -> str:
    op = change["op"]
    name = change.get("title") or before or "без назви"
    try:
        if op in ("calendar_add", "calendar_update"):
            event = calendar.get_event(found) if found else None
            if event is None or event.cancelled:
                return f"• Подію «{name}» не записано."
            return f"• Подія «{event.title}» — {_when(event.start, zone)}–{event.end.astimezone(zone):%H:%M}."
        if op == "calendar_delete":
            event = calendar.get_event(change["id"])
            return (
                f"• Подію «{before}» видалено."
                if event is None or event.cancelled
                else f"• Подія «{before}» лишилась."
            )
        if op in ("task_add", "task_update"):
            task = calendar.get_task(found) if found else "gone"
            if not isinstance(task, TaskItem):
                return f"• Задачу «{name}» не записано."
            return f"• Задача «{task.title}»{_due(task.due)}."
        task = calendar.get_task(change["id"])
        again = [t for t in calendar.list_open_tasks() if t.title.casefold() == before.casefold()]
        if isinstance(task, TaskItem):
            return f"• Задача «{before}» лишилась у списку."
        done = "видалено" if op == "task_delete" else "позначено виконаною"
        if again:
            return f"• Задачу «{before}» {done}, але «{before}» знову в списку{_due(again[0].due)}."
        return f"• Задачу «{before}» {done}."
    except Exception:
        return f"• Не вдалося перевірити «{name}» у Google."


def _when(moment: datetime, zone: ZoneInfo) -> str:
    local = moment.astimezone(zone)
    day = schedule.WEEKDAYS[local.weekday()].lower()
    return f"{day}, {local.day} {schedule.MONTHS[local.month - 1]}, {local:%H:%M}"


def _due(due: date | None) -> str:
    return f" (до {due.day} {schedule.MONTHS[due.month - 1]})" if due else ""


# ------------------------------------------------------------------ the plan shown


def _plan_reply(phrase: _Phrase, reply: Reply) -> Reply:
    """План чекає «так»: коротке слово моделі + рядки плану, складені кодом + «Записати?» / «Видалити?»."""
    assert phrase.plan is not None
    doc = _plan(phrase.session, phrase.store, phrase.plan)
    if doc is None:
        return reply
    changes = json.loads(doc["changes"])
    lines = json.loads(doc["lines"])
    deleting = all(c["op"] in ("calendar_delete", "task_delete") for c in changes)
    ask = "Видалити?" if deleting else "Записати?"
    said = reply.text.strip() if reply.card is None else ""
    for tail in ("Записати?", "Видалити?"):
        said = said.removesuffix(tail).strip()
    text = "\n".join(x for x in (said, *lines, ask) if x)
    fingerprint = str(doc["fingerprint"])
    items = [{"line": line.removeprefix("• ")} for line in lines]
    view = PlanView(plan_id=phrase.plan, title="", start="", end="", fingerprint=fingerprint, items=items)
    return Reply(text, Question("plan", phrase.plan, fingerprint), plan=view)


def _propose(phrase: _Phrase, args: dict[str, Any]) -> dict[str, Any]:
    changes = [dict(c) for c in (args.get("changes") or []) if isinstance(c, dict)]
    zone = ZoneInfo(phrase.calendar.timezone())
    problems = [p for p in (_check(phrase.calendar, zone, c) for c in changes) if p]
    if problems or not changes:
        return {"error": problems or ["порожній план"], "written": False}
    titles = [_title_now(phrase.calendar, c) for c in changes]
    lines = [_describe(zone, c, t) for c, t in zip(changes, titles, strict=True)]
    plan_id = f"{PLAN_PREFIX}{uuid.uuid4().hex}"
    dumped = json.dumps(changes, ensure_ascii=False, sort_keys=True)
    if phrase.plan is not None:
        _move(phrase.session, phrase.store, phrase.plan, LIVE, "dropped")
    phrase.store.set(phrase.session.account_id, f"{PLANS}/{plan_id}", {
        "plan_id": plan_id, "conversation": phrase.conversation, "message_id": phrase.message_id,
        "changes": dumped,
        "fingerprint": hashlib.sha256(dumped.encode()).hexdigest()[:16],
        "shown_at": phrase.clock().isoformat(), "state": "shown",
        "lines": json.dumps(lines, ensure_ascii=False), "titles": json.dumps(titles, ensure_ascii=False),
    })  # fmt: skip
    phrase.plan = plan_id
    return {
        "shown_to_user": lines,
        "written": False,
        "note": "Нічого не записано: застосунок чекає «так» людини.",
    }


def _check(calendar: GoogleWork, zone: ZoneInfo, change: dict[str, Any]) -> str | None:
    """Чому зміна неможлива (немає id, немає часу, невідома операція); `None` — можлива."""
    op = change.get("op", "")
    if op not in OPS:
        return f"невідома операція {op!r}"
    if op in ("calendar_update", "calendar_delete"):
        event = calendar.get_event(str(change.get("id") or "-"))
        if event is None or event.cancelled:
            return f"{op}: немає події з id {change.get('id')!r}"
    if op in ("task_update", "task_complete", "task_delete"):
        if not isinstance(calendar.get_task(str(change.get("id") or "-")), TaskItem):
            return f"{op}: немає відкритої задачі з id {change.get('id')!r}"
    if op == "calendar_add" and not (change.get("title") and change.get("start")):
        return "calendar_add: потрібні title і start"
    if op == "task_add" and not change.get("title"):
        return "task_add: потрібна title"
    try:
        for key in ("start", "end"):
            if change.get(key):
                _local(change[key], zone)
        if change.get("due"):
            date.fromisoformat(change["due"])
    except ValueError as exc:
        return f"{op}: {exc}"
    return None


def _title_now(calendar: GoogleWork, change: dict[str, Any]) -> str:
    """Назва того, що змінюється, до зміни (для рядка плану й підсумку)."""
    op = change["op"]
    if op.startswith("calendar_") and op != "calendar_add":
        event = calendar.get_event(change["id"])
        return event.title if event else ""
    if op.startswith("task_") and op != "task_add":
        task = calendar.get_task(change["id"])
        return task.title if isinstance(task, TaskItem) else ""
    return str(change.get("title") or "")


def _describe(zone: ZoneInfo, change: dict[str, Any], before: str) -> str:
    """Рядок плану, який бачить людина: складає код з полів зміни, не модель."""
    op, title = change["op"], change.get("title") or ""
    start = _local(change["start"], zone) if change.get("start") else None
    end = _local(change["end"], zone) if change.get("end") else None
    if op == "calendar_add" and start is not None and end is None:
        end = start + timedelta(hours=1)
    when = _when(start, zone) if start else ""
    if end is not None:
        when = f"{when}–{end.astimezone(zone):%H:%M}" if when else f"кінець о {end.astimezone(zone):%H:%M}"
    due = _due(date.fromisoformat(change["due"])) if change.get("due") else ""
    if op == "calendar_add":
        return f"• Подія «{title}» — {when}"
    if op == "calendar_update":
        changed = ", ".join(x for x in (f"назва «{title}»" if title else "", when) if x)
        return f"• Змінити подію «{before}»: {changed}"
    if op == "calendar_delete":
        return f"• Видалити подію «{before}»"
    if op == "task_add":
        return f"• Задача «{title}»{due}"
    if op == "task_update":
        changed = ", ".join(x for x in (f"назва «{title}»" if title else "", due.strip(" ()")) if x)
        return f"• Змінити задачу «{before}»: {changed}"
    if op == "task_complete":
        return f"• Позначити виконаною задачу «{before}»"
    return f"• Видалити задачу «{before}»"


def _local(value: str, zone: ZoneInfo) -> datetime:
    moment = datetime.fromisoformat(value)
    return moment if moment.tzinfo else moment.replace(tzinfo=zone)


# ------------------------------------------------------------------ tools


def _call(phrase: _Phrase, name: str, args: dict[str, Any]) -> tuple[dict[str, Any], Reply | None]:
    """Виконати інструмент: відповідь функції для моделі і, для старого інструмента, готова `Reply`."""
    try:
        if name in OLD:
            context = tools.ToolContext(
                phrase.session, phrase.text, phrase.now, phrase.deadline, phrase.store, phrase.calendar,
                phrase.ai, phrase.config, phrase.message_id, clock=phrase.clock,
            )  # fmt: skip
            result = OLD[name].run(context, args)
            if result.reply is not None:
                return {}, result.reply
            return {"result": result.summary}, None
        return _own(phrase, name, args), None
    except DeadlinePassed:
        raise
    except (KeyError, ValueError, TypeError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}, None


def _own(phrase: _Phrase, name: str, args: dict[str, Any]) -> dict[str, Any]:
    zone = ZoneInfo(phrase.calendar.timezone())
    if name == "calendar_list":
        low, high = date.fromisoformat(args["from"]), date.fromisoformat(args["to"])
        start = datetime.combine(low, datetime.min.time(), tzinfo=zone)
        end = datetime.combine(high + timedelta(days=1), datetime.min.time(), tzinfo=zone)
        return {"events": [_event_row(item, zone) for item in phrase.calendar.list_agenda(start, end)]}
    if name == "tasks_list":
        return {"tasks": [_task_row(task) for task in phrase.calendar.list_open_tasks()]}
    if name == "show_tasks":
        return _shown(phrase, schedule.tasks(calendar=phrase.calendar, config=phrase.config))
    if name == "show_schedule":
        kind = _period(
            phrase.now.astimezone(zone).date(),
            date.fromisoformat(args["from"]),
            date.fromisoformat(args["to"]),
        )
        if kind is None:
            return {"error": "картка — лише на сьогодні, завтра, цей чи наступний тиждень; скажи словами"}
        shown = schedule.show(
            phrase.session,
            tools.PERIOD_PHRASES[kind],
            calendar=phrase.calendar,
            now=phrase.now,
            config=phrase.config,
        )
        return _shown(phrase, shown)
    if name == "propose_changes":
        return _propose(phrase, args)
    if name == "case_list":
        materials = cases.materials_catalogue(phrase.session, phrase.store)
        return {
            "cases": [
                {
                    "name": case.name,
                    "notes": sum(1 for m in materials if m.case_id == case.case_id and m.kind == "note"),
                    "files": sum(1 for m in materials if m.case_id == case.case_id and m.kind != "note"),
                }
                for case in cases.catalogue(phrase.session, phrase.store)
            ]
        }
    if name == "case_create":
        case = cases.case_named(phrase.session, phrase.store, str(args["name"]), phrase.now)
        return {"created": case.name}
    if name == "case_note":
        case = cases.case_named(phrase.session, phrase.store, str(args["case"]), phrase.now)
        note = cases.Material(
            f"n-{uuid.uuid4().hex}",
            "note",
            str(args["text"]),
            "placed",
            case.case_id,
            None,
            None,
            None,
            phrase.now,
            False,
        )
        cases.save_material(phrase.session, phrase.store, note)
        return {"saved_in": case.name}
    if name == "case_read":
        found = [
            c
            for c in cases.catalogue(phrase.session, phrase.store)
            if c.name.casefold() == str(args["case"]).casefold()
        ]
        if not found:
            return {
                "error": "немає такої справи",
                "cases": [c.name for c in cases.catalogue(phrase.session, phrase.store)],
            }
        held = cases.texts(phrase.session, found[0].case_id, phrase.store)
        return {
            "notes": [m.text for m in held if m.kind == "note"],
            "files": [m.summary or cases.KINDS_UK.get(m.kind, m.kind) for m in held if m.kind != "note"],
        }
    return {"error": f"невідомий інструмент {name}"}


def _shown(phrase: _Phrase, reply: Reply) -> dict[str, Any]:
    if reply.card is not None:
        phrase.card = reply
    return {"shown_to_user": reply.text}


def _period(today: date, low: date, high: date) -> str | None:
    """Вікно картки з днів моделі: сьогодні, завтра, цей чи наступний тиждень; інше — `None`."""
    monday = today + timedelta(days=7 - today.weekday())
    if low == high == today:
        return "today"
    if low == high == today + timedelta(days=1):
        return "tomorrow"
    if today <= low <= high < monday:
        return "week"
    if monday <= low <= high < monday + timedelta(days=7):
        return "next_week"
    return None


def _event_row(item: Any, zone: ZoneInfo) -> dict[str, Any]:
    row: dict[str, Any] = {"id": item.id, "title": item.title}
    if item.all_day or item.start is None:
        return row | {"day": item.day.isoformat(), "all_day": True}
    row["start"] = f"{item.start.astimezone(zone):%Y-%m-%d %H:%M}"
    if item.end is not None:
        row["end"] = f"{item.end.astimezone(zone):%Y-%m-%d %H:%M}"
    return row


def _task_row(task: TaskItem) -> dict[str, Any]:
    return {"id": task.id, "title": task.title} | ({"due": task.due.isoformat()} if task.due else {})


# ------------------------------------------------------------------ the store: history, plan, last reply


def _load(session: Session, store: Store, conversation: str | None) -> dict[str, Any]:
    if conversation is None:
        return {}
    return store.get(session.account_id, f"{LEAD}/{conversation}") or {}


def _plan(session: Session, store: Store, plan_id: str | None) -> dict[str, Any] | None:
    if not plan_id or not plan_id.startswith(PLAN_PREFIX):
        return None
    return store.get(session.account_id, f"{PLANS}/{plan_id}")


def _move(session: Session, store: Store, plan_id: str, frm: tuple[str, ...], to: str) -> bool:
    """`transact` стану плану лише з `frm` у `to`; `True` — перевели."""

    def decide(current: dict[str, Any] | None) -> dict[str, Any] | None:
        if current is None or current.get("state") not in frm:
            return None
        return current | {"state": to}

    return store.transact(session.account_id, f"{PLANS}/{plan_id}", decide) is not None


def _update(session: Session, store: Store, conversation: str, fields: dict[str, Any]) -> None:
    def decide(current: dict[str, Any] | None) -> dict[str, Any] | None:
        return (current or {}) | fields

    store.transact(session.account_id, f"{LEAD}/{conversation}", decide)


def _save(phrase: _Phrase, state: dict[str, Any], *, last: dict[str, Any] | None) -> None:
    """Історія (обрізана), план, примітка й остання відповідь; збій запису `last` фрази не ламає."""
    if phrase.conversation is None:
        return
    history = trimmed(phrase.history)
    doc = {
        "history": json.dumps(history, ensure_ascii=False),
        "note": state.get("note"),
        "plan": state.get("plan"),
        "last": json.dumps(last, ensure_ascii=False) if last is not None else None,
    }
    try:
        phrase.store.set(phrase.session.account_id, f"{LEAD}/{phrase.conversation}", doc)
    except Exception:
        if last is None:
            raise
        phrase.store.set(phrase.session.account_id, f"{LEAD}/{phrase.conversation}", doc | {"last": None})


def _continuing(history: list[dict[str, Any]], message_id: str) -> bool:
    """Остання фраза — ця сама (`message_id` біля `Content` людини) і закінчилась «(фраза не вдалася)»."""
    if not history or _text_of(history[-1]) != FAILED_MARK:
        return False
    humans = [item for item in history if item.get("human")]
    return bool(humans) and humans[-1].get("message_id") == message_id


def _text_of(item: dict[str, Any]) -> str:
    parts = item["content"].get("parts") or []
    return "".join(str(p.get("text") or "") for p in parts)


def trimmed(history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Цілими фразами від найстаріших: не більше `HISTORY_TURNS` фраз і `HISTORY_BYTES` байт JSON; найновіша
    фраза, сама довша за межу, — відповіді інструментів до `CUT_RESULT_CHARS`, далі текст людини."""
    phrases = _phrases(history)[-HISTORY_TURNS:]
    while len(phrases) > 1 and _size([i for p in phrases for i in p]) > HISTORY_BYTES:
        phrases.pop(0)
    kept = [item for phrase in phrases for item in phrase]
    if _size(kept) <= HISTORY_BYTES:
        return kept
    kept = [_shorter_results(item) for item in kept]
    if _size(kept) <= HISTORY_BYTES:
        return kept
    return _shorter_human(kept)


def _phrases(history: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    phrases: list[list[dict[str, Any]]] = []
    for item in history:
        if item.get("human") or not phrases:
            phrases.append([])
        phrases[-1].append(item)
    return phrases


def _size(items: list[dict[str, Any]]) -> int:
    return len(json.dumps(items, ensure_ascii=False).encode())


def _shorter_results(item: dict[str, Any]) -> dict[str, Any]:
    parts = item["content"].get("parts") or []
    if not any(p.get("function_response") for p in parts):
        return item
    shorter = []
    for part in parts:
        answered = part.get("function_response")
        if answered:
            answered = answered | {"response": _cut(answered.get("response") or {}, CUT_RESULT_CHARS)}
            part = part | {"function_response": answered}
        shorter.append(part)
    return item | {"content": item["content"] | {"parts": shorter}}


def _shorter_human(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Текст людини (лише в збереженій історії) — до місця, що лишилось у межах `HISTORY_BYTES`."""
    index = next(i for i, item in enumerate(items) if item.get("human"))
    text = _text_of(items[index])
    rest = HISTORY_BYTES - _size(items) + len(text.encode()) - len(CUT.encode()) - 64
    cut = text.encode()[: max(rest, 0)].decode(errors="ignore") + CUT
    items = list(items)
    items[index] = _entry(_user(cut), items[index].get("message_id"), human=True)
    return items


def _entry(content: types.Content, message_id: str | None, *, human: bool = False) -> dict[str, Any]:
    item: dict[str, Any] = {"content": content.model_dump(mode="json", exclude_none=True)}
    if human:
        item |= {"human": True, "message_id": message_id}
    return item


def _user(text: str) -> types.Content:
    return types.Content(role="user", parts=[types.Part(text=text)])


def _model(text: str) -> types.Content:
    return types.Content(role="model", parts=[types.Part(text=text)])


# ------------------------------------------------------------------ the reply as JSON (`last`)


def reply_dump(reply: Reply) -> dict[str, Any]:
    return dataclasses.asdict(reply)


def reply_load(data: dict[str, Any]) -> Reply:
    card = data.get("card")
    return Reply(
        text=data["text"],
        question=Question(**data["question"]) if data.get("question") else None,
        plan=PlanView(**data["plan"]) if data.get("plan") else None,
        choices=data.get("choices"),
        card=(
            Card(
                card["title"],
                [CardSection(s["heading"], [CardItem(**i) for i in s["items"]]) for s in card["sections"]],
                card.get("source"),
            )
            if card
            else None
        ),
        documents=[Document(**d) for d in data["documents"]] if data.get("documents") else None,
        redraw=data.get("redraw"),
        stale_row=bool(data.get("stale_row")),
        state=data.get("state"),
    )
