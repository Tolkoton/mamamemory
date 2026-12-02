"""Пропозиції змін і видалень (F6 S3a confirm-core): модель лише пропонує, сервер виконує на «так» мами —
по одній.

Пропозиція під акаунтом `actions/current`; питання — `Question("action", "<id>:<index>")`, кнопки «так» «ні».
Перенос — `propose_edit` (F6 S4 confirm-edit). Не робить: сірих кнопок (S5).
"""

import json
import re
import time
import uuid
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo

from mamamemory import matching, planning
from mamamemory.access import Session
from mamamemory.errors import LoginExpired, MissingScopes
from mamamemory.integrations.google_work import UNTITLED, GoogleWork, TaskItem
from mamamemory.integrations.store import Store
from mamamemory.replies import Question, Reply

ACTION_PATH = "actions/current"
NOT_ACTUAL = "Питання вже не діє."
FAILED = "Не вдалося змінити, спробуйте ще раз."
NOTHING_CHANGED = "Добре, нічого не змінюю."
YES_NO = ["так", "ні"]
YES = frozenset({"так", "да", "так видали", "видаляй"})
NO = frozenset({"ні", "не треба", "не", "стоп", "ні не треба"})
REPEAT = frozenset({"повтори", "що", "яку саме", "зачекай"})
WEEKDAYS = ("понеділок", "вівторок", "середа", "четвер", "пʼятниця", "субота", "неділя")
DONE = {
    "delete_task": "Видалила «{}».",
    "complete_task": "Позначила «{}» виконаною.",
    "delete_event": "Видалила «{}».",
}
LEFT = "Добре, «{}» лишаю."
HINT = "Скажіть назву інакше чи спитайте «які в мене задачі?», щоб побачити список."
NEXT_AFTER_DELETE = (
    " Це повторювана задача: Google поставив наступну — до {}. Щоб прибрати зовсім, попросіть допомогти "
    "вимкнути повтор у Google Tasks."
)
NEXT_AFTER_COMPLETE = " Наступна — до {}."


PRESS_KINDS = {"delete": "delete_task", "complete": "complete_task"}
PLACES = ("перша", "друга", "третя")


@dataclass(frozen=True)
class _PressContext:
    """Те, що `propose` читає з контексту інструментів, — для натиску рядка (row-press)."""

    session: Session
    store: Store
    now: datetime


def press(
    session: Session,
    task_id: str,
    title: str,
    kind: str,
    *,
    store: Store,
    calendar: GoogleWork,
    now: datetime,
) -> Reply:
    """Flow натиску рядка картки (row-press), без моделі й без запису: задача серед відкритих — питання
    «так» / «ні» про неї (назва — з Google); виконана деінде чи зникла — сказати це й перемалювати картку."""
    found, open_tasks = _pressed_task(calendar, task_id)
    if isinstance(found, TaskItem):
        item = _press_item(found, open_tasks)
        return propose(_PressContext(session, store, now), PRESS_KINDS[kind], [item])
    store.delete(session.account_id, ACTION_PATH)
    said = f"Вже виконано «{title}»." if found == "completed" else f"Вже немає «{title}»."
    return Reply(said, stale_row=True)


def _pressed_task(calendar: GoogleWork, task_id: str) -> tuple[TaskItem | str, list[TaskItem]]:
    """Задача рядка і відкриті задачі: спершу серед відкритих (без `id` в URL), не знайдена — `get_task`."""
    open_tasks = calendar.list_open_tasks()
    for task in open_tasks:
        if task.id == task_id:
            return task, open_tasks
    return calendar.get_task(task_id), open_tasks


def _press_item(task: TaskItem, open_tasks: list[TaskItem]) -> dict[str, Any]:
    """Елемент пропозиції, як `tools._task_item`, з `when`, що відрізняє її від інших з тією самою назвою."""
    return {
        "id": task.id,
        "title": task.title,
        "when": _which_of_same(task, open_tasks),
        "due": task.due.isoformat() if task.due else "",
        "guess_for": None,
    }


def _which_of_same(task: TaskItem, open_tasks: list[TaskItem]) -> str:
    """Одна така назва — `""`; термін, якого більше ні в кого, — «до …» / «без терміну»; спільний — місце."""
    same = [t for t in open_tasks if matching.same_letters(task.title, t.title)]
    if len(same) < 2:
        return ""
    if sum(1 for t in same if t.due == task.due) == 1:
        return f"до {task.due.day} {MONTHS[task.due.month - 1]}" if task.due else "без терміну"
    place = next((n for n, t in enumerate(same) if t.id == task.id), 0)
    return f"{PLACES[place]} в списку" if place < len(PLACES) else f"{place + 1}-а в списку"


def propose(context: Any, kind: str, items: list[dict[str, Any]], missing: list[str] | None = None) -> Reply:
    """Записати пропозицію (одна чинна — нова замінює стару) і спитати про перший елемент; `missing` — названі
    назви, яких не знайдено (task-names)."""
    proposal = {
        "id": uuid.uuid4().hex,
        "kind": kind,
        "items": items,
        "index": 0,
        "created": context.now.isoformat(),
        "missing": missing or [],
    }
    context.store.set(context.session.account_id, ACTION_PATH, proposal)
    print(json.dumps({"event": "action", "kind": kind, "count": len(items)}))
    return _question(proposal)


def answer(
    session: Session,
    action_id: str,
    said: str,
    *,
    store: Store,
    calendar: GoogleWork,
    now: datetime,
    ai: Any = None,
) -> Reply | None:
    """Відповідь мами на питання про поточний елемент: «так» — виконати, «ні» — пропустити, «повтори» — те
    саме питання; інша фраза — `None` (пропозиція знімається). Не поточний елемент — «Питання вже не діє.»."""
    proposal = store.get(session.account_id, ACTION_PATH)
    if proposal is None or action_id != _element_id(proposal):
        return Reply(NOT_ACTUAL)
    me = uuid.uuid4().hex
    claimed = store.transact(
        session.account_id, ACTION_PATH, lambda current: _claim(current, action_id, me, now)
    )
    if claimed is None:
        return Reply(NOT_ACTUAL)
    guarded = _Guarded(store, claimed["id"], me)
    try:
        return _answer_claimed(session, claimed, said, store=guarded, calendar=calendar, now=now, ai=ai)
    finally:
        guarded.release(session.account_id)


def _answer_claimed(
    session: Session,
    proposal: dict[str, Any],
    said: str,
    *,
    store: Any,
    calendar: GoogleWork,
    now: datetime,
    ai: Any,
) -> Reply | None:
    """Відповідь на захоплену пропозицію (action-ui): усі записи — через `_Guarded`."""
    if proposal["kind"] == RENAME:
        return _answer_rename(session, proposal, said, store=store, calendar=calendar, now=now, ai=ai)
    if proposal["kind"] in EDIT_KINDS:
        return _answer_edit(session, proposal, said, store=store, calendar=calendar, now=now, ai=ai)
    words = matching.normal(said)
    if words in REPEAT:
        return _question(proposal)
    if words not in YES and words not in NO:
        store.delete(session.account_id, ACTION_PATH)
        return None
    item = proposal["items"][proposal["index"]]
    report, gone = "", False
    if words in YES:
        try:
            done = _run(calendar, proposal["kind"], item)
        except (LoginExpired, MissingScopes):
            raise
        except Exception as exc:
            error = type(exc).__name__
            failed = {"event": "error", "kind": "ActionFailed", "action": proposal["kind"], "error": error}
            print(json.dumps(failed))
            return replace(_question(proposal, prefix=FAILED), state="error")
        if done:
            report = DONE[proposal["kind"]].format(item["title"]) + _next_one(calendar, proposal, item)
            proposal = proposal | {"changed": proposal.get("changed", 0) + 1}
        else:
            report, gone = f"Вже немає «{item['title']}».", proposal["kind"] in PRESS_KINDS.values()
    elif words == "ні":
        proposal = proposal | {"refused": [*proposal.get("refused", []), proposal["index"]]}
    answered = _advance(session, store, proposal, report)
    return replace(answered, stale_row=True) if gone else answered


def _advance(session: Session, store: Store, proposal: dict[str, Any], report: str) -> Reply:
    """Наступний елемент — звіт і питання однією відповіддю; останній — звіт, пропозиція знімається."""
    following = proposal | {"index": proposal["index"] + 1}
    if following["index"] < len(proposal["items"]):
        store.set(session.account_id, ACTION_PATH, following)
        return _question(following, prefix=report)
    store.delete(session.account_id, ACTION_PATH)
    return Reply(_last(proposal, report))


def _last(proposal: dict[str, Any], report: str) -> str:
    """Остання відповідь: звіт (без нього — «лишаю», коли щось уже змінено, чи «нічого не змінюю»), далі «Не
    знайшла …», наприкінці підказка, коли всі здогадки однієї з назв відкинуто (J-2 S4, S8)."""
    title = proposal["items"][proposal["index"]]["title"]
    text = report or (LEFT.format(title) if proposal.get("changed", 0) else NOTHING_CHANGED)
    if proposal.get("missing"):
        text = f"{text} {_not_found(proposal['missing'])}"
    return f"{text} {HINT}" if _all_guesses_refused(proposal) else text


def _all_guesses_refused(proposal: dict[str, Any]) -> bool:
    """Є названа назва з хоч однією здогадкою, і на кожну її здогадку сказано «ні»."""
    refused = set(proposal.get("refused", []))
    guessed: dict[str, set[int]] = {}
    for number, item in enumerate(proposal["items"]):
        for name in item.get("guess_for") or []:
            guessed.setdefault(name, set()).add(number)
    return any(numbers <= refused for numbers in guessed.values())


def _not_found(missing: list[str]) -> str:
    return "Не знайшла " + ", ".join(f"«{name}»" for name in missing) + "."


def _next_one(calendar: GoogleWork, proposal: dict[str, Any], item: dict[str, Any]) -> str:
    """Після видалення чи позначення задачі з датою: наступна відкрита з тією ж назвою й пізнішою датою, не з
    інших елементів пропозиції, — додаток про повтор; рядок журналу без назв (task-names, J-2 3b)."""
    kind = proposal["kind"]
    if kind not in ("delete_task", "complete_task") or not item.get("due"):
        return ""
    started = time.monotonic()
    try:
        open_tasks = calendar.list_open_tasks()
    except Exception as exc:
        print(json.dumps({"event": "error", "kind": "RepeatCheckFailed", "error": type(exc).__name__}))
        return ""
    others = {other["id"] for other in proposal["items"]} - {item["id"]}
    title, due = item["title"].casefold().strip(), date.fromisoformat(item["due"])
    later = sorted(
        t.due
        for t in open_tasks
        if t.title.casefold().strip() == title and t.id not in others and t.due and t.due > due
    )
    checked = {
        "event": "repeat_check",
        "kind": kind,
        "later_same_title": len(later),
        "own_id_open": any(t.id == item["id"] for t in open_tasks),
        "ms": round((time.monotonic() - started) * 1000),
    }
    print(json.dumps(checked))
    if not later:
        return ""
    when = f"{later[0].day} {MONTHS[later[0].month - 1]}"
    return (NEXT_AFTER_DELETE if kind == "delete_task" else NEXT_AFTER_COMPLETE).format(when)


def _run(calendar: GoogleWork, kind: str, item: dict[str, Any]) -> bool:
    """Виконати один елемент; `False` — його вже немає. Задачі — з терміном входження (row-press)."""
    if kind == "delete_task":
        return calendar.delete_task(item["id"], due=item.get("due") or "")
    if kind == "delete_event":
        return calendar.delete_event(item["id"])
    return calendar.complete_task(item["id"], due=item.get("due") or "")


def _question(proposal: dict[str, Any], *, prefix: str = "") -> Reply:
    """Питання про поточний елемент; перше (не після збою) — з «Не знайшла …»: перед питанням, а після
    здогадки — за ним (J-2 S3)."""
    items, index = proposal["items"], proposal["index"]
    item = items[index]
    counted = f" ({index + 1} з {len(items)})" if len(items) > 1 else ""
    when = f" ({item['when']})" if item.get("when") else ""
    guess = bool(item.get("guess_for"))
    if guess:
        verb = (
            f"Позначити її виконаною{counted}?"
            if proposal["kind"] == "complete_task"
            else f"Видалити її{counted}?"
        )
        asked = f"Може, «{item['title']}»? {verb}"
    elif proposal["kind"] == "complete_task":
        asked = f"Позначити «{item['title']}»{when} виконаною{counted}?"
    elif proposal["kind"] == "delete_event":
        asked = f"Видалити подію «{item['title']}»{when}{counted}?"
    else:
        title = item["title"]
        asked = f"Видалити «{title}»{when}{counted}?" if counted else f"Видалити задачу «{title}»{when}?"
    text = f"{prefix} {asked}" if prefix else asked
    if index == 0 and proposal.get("missing") and prefix != FAILED:
        note = _not_found(proposal["missing"])
        text = f"{text} {note}" if guess else f"{note} {text}"
    return Reply(text, Question("action", _element_id(proposal), None), choices=list(YES_NO))


def _element_id(proposal: dict[str, Any]) -> str:
    if proposal["kind"] in EDIT_KINDS or proposal["kind"] == RENAME:
        return f"{proposal['id']}:{proposal['step']}"
    return f"{proposal['id']}:{proposal['index']}"


def event_when(start: datetime | None, zone: str) -> str:
    """«вівторок, 14:00» у зоні календаря; подія на весь день — лише день тижня."""
    if start is None:
        return ""
    local = (start if start.tzinfo else start.replace(tzinfo=UTC)).astimezone(ZoneInfo(zone))
    return f"{WEEKDAYS[local.weekday()]}, {local:%H:%M}"


# ------------------------------------------------------------------ перенос (F6 S4 confirm-edit)

EDIT_KINDS = ("edit_event", "edit_task")
MONTHS = planning.schedule.MONTHS
GENITIVE = ("понеділка", "вівторка", "середи", "четверга", "пʼятниці", "суботи", "неділі")
ACCUSATIVE = ("понеділок", "вівторок", "середу", "четвер", "пʼятницю", "суботу", "неділю")
ORDINALS = (
    "перший",
    "другий",
    "третій",
    "четвертий",
    "пʼятий",
    "шостий",
    "сьомий",
    "восьмий",
    "девʼятий",
    "десятий",
)
MAX_REPEATS = 2
PAST = "Цей час уже минув."


def propose_edit(
    context: Any, kind: str, items: list[dict[str, Any]], new_start: str | None, new_day: str | None
) -> Reply:
    """Пропозиція переносу: кілька — «котрий?»; одна — «на коли?» чи питання переносу (виконає `answer`)."""
    proposal = {
        "id": uuid.uuid4().hex,
        "kind": kind,
        "items": items,
        "chosen": None,
        "new_start": new_start,
        "new_day": new_day or (new_start[:10] if new_start else None),
        "step": 0,
        "repeats": 0,
        "stage": "choose",
        "created": context.now.isoformat(),
    }
    print(json.dumps({"event": "action", "kind": kind, "count": len(items)}))
    zone = context.calendar.timezone()
    if len(items) > 1:
        return _save_edit(context.session, context.store, proposal, zone)
    return _after_choice(context.session, context.store, proposal | {"chosen": 0}, zone, context.now)


def labels(session: Session, store: Store) -> list[str]:
    """Мітки кнопок поточного кроку «котрий?» (для `POST /api/action/answer`)."""
    proposal = store.get(session.account_id, ACTION_PATH)
    if proposal is not None and proposal.get("kind") == RENAME and proposal.get("stage") in NARROW:
        return [CANCEL]
    if (
        proposal is None
        or proposal.get("kind") not in (*EDIT_KINDS, RENAME)
        or proposal.get("stage") != "choose"
    ):
        return []
    return _labels(proposal, ZoneInfo(proposal.get("zone") or "UTC"))


def _answer_edit(
    session: Session,
    proposal: dict[str, Any],
    said: str,
    *,
    store: Store,
    calendar: GoogleWork,
    now: datetime,
    ai: Any,
) -> Reply | None:
    zone = calendar.timezone()
    words = matching.normal(said)
    if words in NO:
        return _end(session, store)
    if words in REPEAT:
        return _repeat(session, store, proposal, zone)
    stage = proposal["stage"]
    if stage == "choose":
        return _answer_choose(session, store, proposal, said, words, zone, now)
    if stage == "when":
        found = _parse(ai, said, proposal, zone, now)
        # Відомий день без години («не знаю» під «О котрій годині …?») — не відповідь (bug 001).
        if found is None or (found["start"] is None and found["day"] == proposal.get("new_day")):
            store.delete(session.account_id, ACTION_PATH)
            return None
        return _with_when(session, store, proposal, found, zone, now)
    if words in YES:
        return _execute(session, store, proposal, calendar, zone)
    if words.startswith("ні ") or words.startswith("не "):
        found = _parse(ai, said, proposal, zone, now)
        if found is None:
            return _end(session, store)
        return _with_when(session, store, proposal, found, zone, now)
    store.delete(session.account_id, ACTION_PATH)
    return None


def _answer_choose(
    session: Session, store: Store, proposal: dict[str, Any], said: str, words: str, zone: str, now: datetime
) -> Reply | None:
    names = _labels(proposal, ZoneInfo(zone))
    if said in names:
        return _after_choice(session, store, proposal | {"chosen": names.index(said)}, zone, now)
    picked = _picked(proposal, said, words, zone)
    if picked is None:
        store.delete(session.account_id, ACTION_PATH)
        return None
    if len(picked) != 1:
        return _repeat(session, store, proposal, zone)
    return _after_choice(session, store, proposal | {"chosen": picked[0]}, zone, now)


def _picked(proposal: dict[str, Any], said: str, words: str, zone: str) -> list[int] | None:
    """Номери, на які вказує відповідь («другий», день тижня, «14:00»); `None` — це не вибір."""
    items = proposal["items"]
    plain = words.replace("'", "ʼ").replace("’", "ʼ")
    for number, ordinal in enumerate(ORDINALS):
        if plain == ordinal and number < len(items):
            return [number]
    if proposal.get("choice") == "rows" and plain in FEMININE[: len(items)]:
        return [FEMININE.index(plain)]
    if proposal["kind"] == "edit_event" or (proposal["kind"] == RENAME and items[0].get("type") == "event"):
        starts = [datetime.fromisoformat(i["start"]).astimezone(ZoneInfo(zone)) for i in items]
        for day, names in enumerate(zip(WEEKDAYS, GENITIVE, ACCUSATIVE, strict=True)):
            if any(name in plain.split() for name in names):
                return [n for n, start in enumerate(starts) if start.weekday() == day]
        times = re.findall(r"\b(\d{1,2})[:.](\d{2})\b", said)
        if times:
            hour, minute = int(times[0][0]), int(times[0][1])
            return [n for n, start in enumerate(starts) if (start.hour, start.minute) == (hour, minute)]
    return None


def _after_choice(
    session: Session, store: Store, proposal: dict[str, Any], zone: str, now: datetime
) -> Reply:
    """Вибрано елемент: є все — питання переносу; бракує — «на коли?»."""
    if proposal["kind"] == "edit_event" and proposal["new_start"]:
        return _to_move(session, store, proposal, zone, now)
    if proposal["kind"] == "edit_task" and proposal["new_day"]:
        return _to_move(session, store, proposal, zone, now)
    return _save_edit(session, store, proposal | {"stage": "when", "repeats": 0}, zone)


def _to_move(session: Session, store: Store, proposal: dict[str, Any], zone: str, now: datetime) -> Reply:
    if _is_past(proposal, zone, now):
        moved = proposal | {"stage": "when", "new_start": None, "new_day": None, "repeats": 0}
        return _save_edit(session, store, moved, zone, prefix=PAST)
    return _save_edit(session, store, proposal | {"stage": "move", "repeats": 0}, zone)


def _with_when(
    session: Session,
    store: Store,
    proposal: dict[str, Any],
    found: dict[str, str | None],
    zone: str,
    now: datetime,
) -> Reply:
    """Нове значення з `parse_when`: час — питання переносу; лише день для події — «о котрій?»."""
    start, day = found["start"], found["day"]
    if proposal["kind"] == "edit_event":
        if start:
            return _to_move(session, store, proposal | {"new_start": start, "new_day": start[:10]}, zone, now)
        return _save_edit(
            session,
            store,
            proposal | {"stage": "when", "new_start": None, "new_day": day, "repeats": 0},
            zone,
        )
    return _to_move(session, store, proposal | {"new_day": day or (start[:10] if start else None)}, zone, now)


def _parse(
    ai: Any, said: str, proposal: dict[str, Any], zone: str, now: datetime
) -> dict[str, str | None] | None:
    """`parse_when` для задачі чи події (та сама схема й підказка, назва — елемента); не відповідь —
    `None`."""
    item = proposal["items"][proposal["chosen"]]
    subject = {"title": item["title"], "constraints": {"day": proposal.get("new_day")}}
    prompt = planning._when_prompt(said, subject, now, ZoneInfo(zone))
    answer = ai.generate_json("parse_when", prompt, planning.WHEN_SCHEMA)
    if answer.get("is_answer") is not True:
        return None
    start, day = planning._start_local(answer.get("start_local")), planning._day(answer.get("day"))
    if start is None and day is None:
        return None
    return {"start": start[:16] if start else None, "day": day or (start[:10] if start else None)}


def _is_past(proposal: dict[str, Any], zone: str, now: datetime) -> bool:
    local_now = now.astimezone(ZoneInfo(zone))
    if proposal["kind"] == "edit_event":
        return _local(proposal["new_start"], zone) < now
    return datetime.fromisoformat(proposal["new_day"]).date() < local_now.date()


def _execute(
    session: Session, store: Store, proposal: dict[str, Any], calendar: GoogleWork, zone: str
) -> Reply:
    item = proposal["items"][proposal["chosen"]]
    try:
        if proposal["kind"] == "edit_event":
            old_start, old_end = datetime.fromisoformat(item["start"]), datetime.fromisoformat(item["end"])
            start = _local(proposal["new_start"], zone)
            done = calendar.move_event(item["id"], start, start + (old_end - old_start))
            target = _when_text(start, zone, ACCUSATIVE)
        else:
            day = datetime.fromisoformat(proposal["new_day"]).date()
            done = calendar.patch_task(item["id"], due=day)
            target = _day_text(day, ACCUSATIVE)
    except (LoginExpired, MissingScopes):
        raise
    except Exception as exc:
        failed = {
            "event": "error",
            "kind": "ActionFailed",
            "action": proposal["kind"],
            "error": type(exc).__name__,
        }
        print(json.dumps(failed))
        return replace(_edit_question(proposal, zone, prefix=FAILED), state="error")
    store.delete(session.account_id, ACTION_PATH)
    return Reply(f"Перенесла «{item['title']}» на {target}." if done else f"Вже немає «{item['title']}».")


def _end(session: Session, store: Store) -> Reply:
    store.delete(session.account_id, ACTION_PATH)
    return Reply(NOTHING_CHANGED)


def _repeat(session: Session, store: Store, proposal: dict[str, Any], zone: str) -> Reply:
    """Те саме питання ще раз; третє поспіль — «Добре, нічого не змінюю.»."""
    if proposal["stage"] == "move":
        return _edit_question(proposal, zone)
    if proposal["repeats"] >= MAX_REPEATS:
        return _end(session, store)
    return _save_edit(session, store, proposal | {"repeats": proposal["repeats"] + 1}, zone, same=True)


def _save_edit(
    session: Session,
    store: Store,
    proposal: dict[str, Any],
    zone: str,
    *,
    prefix: str = "",
    same: bool = False,
) -> Reply:
    """Записати крок і поставити його питання; новий крок — новий id питання (старі кнопки — «не діє»)."""
    grow = 1 if proposal.get("asked") and not same else 0
    saved = proposal | {"step": proposal["step"] + grow, "asked": True, "zone": zone}
    store.set(session.account_id, ACTION_PATH, saved)
    return _edit_question(saved, zone, prefix=prefix)


def _edit_question(proposal: dict[str, Any], zone: str, *, prefix: str = "") -> Reply:
    stage, items = proposal["stage"], proposal["items"]
    question = Question("action", _element_id(proposal), None)
    if proposal["kind"] == RENAME and stage == "confirm":
        item = items[proposal["chosen"]]
        new = _renamed(proposal, item)
        if item.get("day_label"):
            form = ONCE_DAY if item.get("recurring") else ASK_RENAME_DAY
            asked = form.format(item["day_label"], item["title"], new)
        else:
            asked = (ONCE if item.get("recurring") else ASK_RENAME).format(item["title"], new)
        return Reply(_join(prefix, asked), question, choices=list(YES_NO))
    if stage == "choose" and proposal.get("choice"):
        return Reply(_join(prefix, _which(proposal)), question, choices=_labels(proposal, ZoneInfo(zone)))
    if stage == "choose":
        event = proposal["kind"] == "edit_event" or (
            proposal["kind"] == RENAME and items[0].get("type") == "event"
        )
        asked = f"Котрий «{items[0]['title']}»?" if event else f"Котра задача «{items[0]['title']}»?"
        return Reply(_join(prefix, asked), question, choices=_labels(proposal, ZoneInfo(zone)))
    item = items[proposal["chosen"]]
    if stage == "when":
        if prefix == PAST:
            return Reply(f"{PAST} На коли перенести «{item['title']}»?", question)
        if proposal["kind"] == "edit_task":
            asked = f"На який день перенести задачу «{item['title']}»?"
        elif proposal.get("new_day"):
            asked = f"О котрій годині перенести «{item['title']}»?"
        else:
            asked = f"На коли перенести «{item['title']}»? Скажіть день і годину."
        return Reply(_join(prefix, asked), question)
    if proposal["kind"] == "edit_event":
        old = _when_text(datetime.fromisoformat(item["start"]), zone, GENITIVE)
        new = _when_text(_local(proposal["new_start"], zone), zone, ACCUSATIVE)
        asked = f"Перенести «{item['title']}» з {old} на {new}?"
    else:
        new_day = datetime.fromisoformat(proposal["new_day"]).date()
        asked = f"Перенести задачу «{item['title']}» на {_day_text(new_day, ACCUSATIVE)}?"
    return Reply(_join(prefix, asked), question, choices=list(YES_NO))


def _labels(proposal: dict[str, Any], zone: ZoneInfo) -> list[str]:
    """Мітки кнопок «котрий?»: подія — «вівторок 10 листопада, 14:00»; задача — «X — до 10 листопада»
    чи «X — без дати»; однакові — « (1)», « (2)» за порядком."""
    if proposal.get("choice"):
        return _choice_labels(proposal)
    raw: list[str] = []
    for item in proposal["items"]:
        if proposal["kind"] == RENAME and item.get("type") == "event":
            when = _when_text(datetime.fromisoformat(item["start"]), zone.key, WEEKDAYS)
            raw.append(f"{item['title']} — {when}")
        elif proposal["kind"] == "edit_event":
            raw.append(_when_text(datetime.fromisoformat(item["start"]), zone.key, WEEKDAYS))
        elif item.get("due"):
            due = datetime.fromisoformat(item["due"]).date()
            raw.append(f"{item['title']} — до {due.day} {MONTHS[due.month - 1]}")
        else:
            raw.append(f"{item['title']} — без дати")
    seen: dict[str, int] = {}
    named: list[str] = []
    for label in raw:
        if raw.count(label) > 1:
            seen[label] = seen.get(label, 0) + 1
            named.append(f"{label} ({seen[label]})")
        else:
            named.append(label)
    return named


def _choice_labels(proposal: dict[str, Any]) -> list[str]:
    """Мітки вибору за часом (name-by-time): `days` — «<назва>, <день>»; `rows` — «<назва>», однакові —
    «першу», «другу»."""
    items = proposal["items"]
    if proposal["choice"] == "days":
        return [f"{i['title']}, {_day_of(i)}" for i in items]
    titles = [str(i["title"]) for i in items]
    return list(FEMININE[: len(items)]) if len(set(titles)) < len(titles) else titles


def _which(proposal: dict[str, Any]) -> str:
    """«Котру: «A», понеділок, чи «B», середа?» / «Котру: «A» чи «B»?» / «Котру: першу чи другу?»."""
    items = proposal["items"]
    if proposal["choice"] == "days":
        first, second = (f"«{i['title']}», {_day_of(i)}" for i in items[:2])
        return f"Котру: {first}, чи {second}?"
    labels = _choice_labels(proposal)
    if labels[0] in FEMININE:
        return "Котру: першу чи другу?"
    return f"Котру: «{labels[0]}» чи «{labels[1]}»?"


def _day_of(item: dict[str, Any]) -> str:
    """День з `day_label` («середа, 16:00» → «середа»)."""
    return str(item.get("day_label") or "").split(",")[0]


def _when_text(moment: datetime, zone: str, forms: tuple[str, ...]) -> str:
    local = moment.astimezone(ZoneInfo(zone))
    return f"{_day_text(local.date(), forms)}, {local:%H:%M}"


def _day_text(day: Any, forms: tuple[str, ...]) -> str:
    return f"{forms[day.weekday()]} {day.day} {MONTHS[day.month - 1]}"


def _local(value: str, zone: str) -> datetime:
    return datetime.fromisoformat(value).replace(tzinfo=ZoneInfo(zone))


def _join(prefix: str, asked: str) -> str:
    return f"{prefix} {asked}" if prefix else asked


# ------------------------------------------------------------------ захоплення (F6 S5 action-ui)

BUSY_STALE_S = 120  # [тех] довше за таймаут запиту Cloud Run: обірваний запит не блокує назавжди


def _claim(current: dict[str, Any] | None, action_id: str, me: str, now: datetime) -> dict[str, Any] | None:
    """Захопити поточне питання: та сама пропозиція, той самий крок, `busy` немає чи він старший за 120 с."""
    if current is None or _element_id(current) != action_id:
        return None
    busy = current.get("busy")
    if busy and (now - datetime.fromisoformat(busy["at"])).total_seconds() <= BUSY_STALE_S:
        return None
    return current | {"busy": {"by": me, "at": now.isoformat()}}


class _Guarded:
    """`Store` для однієї захопленої відповіді: пише й видаляє `actions/current`, лише поки пропозиція та
    сама й `busy` — свій; інакше нічого не змінює (нова пропозиція чи інша відповідь не затираються)."""

    def __init__(self, store: Store, proposal_id: str, me: str) -> None:
        self._store, self._proposal_id, self._me = store, proposal_id, me

    def get(self, account_id: str, path: str) -> dict[str, Any] | None:
        return self._store.get(account_id, path)

    def _mine(self, current: dict[str, Any] | None) -> bool:
        busy = (current or {}).get("busy") or {}
        return current is not None and current.get("id") == self._proposal_id and busy.get("by") == self._me

    def set(self, account_id: str, path: str, document: dict[str, Any]) -> None:
        fresh = {k: v for k, v in document.items() if k != "busy"}
        self._store.transact(account_id, path, lambda current: fresh if self._mine(current) else None)

    def delete(self, account_id: str, path: str) -> None:
        owned: list[bool] = []

        def check(current: dict[str, Any] | None) -> None:
            owned.append(self._mine(current))

        self._store.transact(account_id, path, check)
        if owned and owned[-1]:
            self._store.delete(account_id, path)

    def release(self, account_id: str) -> None:
        """Зняти свій `busy`, якщо пропозиція лишилась (повтор, збій Google)."""

        def drop(current: dict[str, Any] | None) -> dict[str, Any] | None:
            if not self._mine(current) or current is None:
                return None
            return {k: v for k, v in current.items() if k != "busy"}

        self._store.transact(account_id, ACTION_PATH, drop)


# ------------------------------------------------------------------ зміна назви (f11 rename-core)

RENAME = "rename"
ASK_RENAME = "Змінити назву «{}» на «{}»?"
ONCE = "Змінити назву лише цього разу: «{}» на «{}»?"
RENAMED = "Змінила назву: «{}»."
RENAMED_ONCE = "Змінила назву (лише цього разу): «{}»."
ASK_RENAME_DAY = "Змінити назву ({}): «{}» на «{}»?"
ONCE_DAY = "Змінити назву лише цього разу ({}): «{}» на «{}»?"
RENAMED_DAY = "Змінила назву ({}): «{}»."
RENAMED_ONCE_DAY = "Змінила назву ({}, лише цього разу): «{}»."
FEMININE = ("першу", "другу")
RENAMED_PRESS = "Перейменувала «{}» на «{}»."
ALREADY_DONE = "Вже виконано «{}»."
NO_APPEND = re.compile(r"^\s*(?:ні|не)\W+(?:допиши|дописати|додай до назви)\s+(.*\S)\s*$", re.IGNORECASE)
NO_RENAME = re.compile(r"^\s*(?:ні|не)\W+(?:перейменуй на|зміни назву на)\s+(.*\S)\s*$", re.IGNORECASE)


def propose_rename(
    context: Any,
    items: list[dict[str, Any]],
    new_title: str | None,
    append: str | None,
    via: Literal["voice", "press"],
    *,
    choice: Literal["days", "rows"] | None = None,
    missed: str = "",
    ask: Literal["append", "new_title"] | None = None,
) -> Reply:
    """Пропозиція зміни назви (J-2 1l): кілька — «Котрий …?»; одна — «Змінити назву «…» на «…»?» з назвою з
    Google на момент питання (виконає `answer`); без тексту з `ask` — вужче питання (rename-narrow-name)."""
    proposal = {
        "id": uuid.uuid4().hex,
        "kind": RENAME,
        "items": items,
        "chosen": None,
        "new_title": new_title,
        "append": append,
        "via": via,
        "stage": "choose",
        "step": 0,
        "repeats": 0,
        "created": context.now.isoformat(),
        "choice": choice,
        "ask": ask,
    }
    print(json.dumps({"event": "action", "kind": RENAME, "count": len(items)}))
    zone = context.calendar.timezone()
    prefix = missed.strip()  # name-by-time Q7: лише перед першим показом питання
    if len(items) > 1:
        return _save_edit(context.session, context.store, proposal, zone, prefix=prefix)
    return _rename_confirm(
        context.session, context.store, context.calendar, proposal | {"chosen": 0}, zone, prefix=prefix,
        now=context.now,
    )  # fmt: skip


def renamed_title(old: str, append: str | None, new_title: str | None) -> str:
    """«<стара>, X» (X як сказано; порожня назва чи `UNTITLED` — сам X) чи Y з великою першою літерою (J-2
    1l)."""
    if append:
        return append if not old or old == UNTITLED else f"{old}, {append}"
    text = new_title or ""
    for n, char in enumerate(text):
        if char.isalpha():
            return text[:n] + char.upper() + text[n + 1 :]
    return text


def _renamed(proposal: dict[str, Any], item: dict[str, Any]) -> str:
    return renamed_title(item["title"], proposal.get("append"), proposal.get("new_title"))


def _current(calendar: GoogleWork, item: dict[str, Any]) -> tuple[str, bool] | str:
    """Назва предмета в Google зараз і чи це входження повторюваної; `"gone"` чи `"completed"`."""
    if item["type"] == "event":
        event = calendar.get_event(item["id"])
        return "gone" if event is None or event.cancelled else (event.title, event.recurring)
    task = calendar.get_task(item["id"])
    return task if isinstance(task, str) else (task.title, False)


def _rename_confirm(
    session: Session,
    store: Store,
    calendar: GoogleWork,
    proposal: dict[str, Any],
    zone: str,
    *,
    prefix: str = "",
    now: datetime | None = None,
) -> Reply:
    """Питання «Змінити назву …?» з назвою з Google зараз (`items[chosen].title` — вона ж); без тексту — вужче
    питання (rename-narrow-name); предмета немає — «Вже немає …» / «Вже виконано …», пропозиції немає."""
    chosen = proposal["chosen"]
    item = proposal["items"][chosen]
    current = _current(calendar, item)
    if isinstance(current, str):
        store.delete(session.account_id, ACTION_PATH)
        return Reply((ALREADY_DONE if current == "completed" else "Вже немає «{}».").format(item["title"]))
    title, recurring = current
    items = [*proposal["items"]]
    items[chosen] = item | {"title": title, "recurring": recurring}
    no_text = not proposal.get("append") and not proposal.get("new_title")
    if no_text and proposal.get("ask") and now is not None:
        return _ask_narrow(session, store, proposal | {"items": items}, zone, now, prefix=prefix)
    confirm = proposal | {"items": items, "stage": "confirm", "repeats": 0}
    return _save_edit(session, store, confirm, zone, prefix=prefix)


def _answer_rename(
    session: Session,
    proposal: dict[str, Any],
    said: str,
    *,
    store: Store,
    calendar: GoogleWork,
    now: datetime,
    ai: Any = None,
) -> Reply | None:
    """Відповідь на питання зміни назви: «так» — перечитати й записати (Q5); «ні, допиши Z» / «ні, перейменуй
    на Y» — нове питання про той самий предмет (Q3); NO — «Добре, нічого не змінюю.»; перепитує — те саме;
    інше — пропозиція знята, `None`."""
    zone = proposal.get("zone") or calendar.timezone()
    if proposal["stage"] in NARROW:
        return _answer_narrow(session, store, calendar, proposal, said, zone, now, ai)
    words = matching.normal(said)
    if words in NO:
        return _end(session, store)
    if words in REPEAT:
        return _repeat(session, store, proposal, zone)
    if proposal["stage"] == "choose":
        names = _labels(proposal, ZoneInfo(zone))
        picked = [names.index(said)] if said in names else _picked(proposal, said, words, zone)
        if picked is None:
            store.delete(session.account_id, ACTION_PATH)
            return None
        if len(picked) != 1:
            return _repeat(session, store, proposal, zone)
        return _rename_confirm(session, store, calendar, proposal | {"chosen": picked[0]}, zone, now=now)
    if words in YES:
        return _execute_rename(session, store, proposal, calendar, zone)
    appended, renamed = NO_APPEND.match(said), NO_RENAME.match(said)
    if appended or renamed:
        changed = (
            {"append": appended.group(1), "new_title": None}
            if appended
            else {"append": None, "new_title": renamed.group(1) if renamed else None}
        )
        return _rename_confirm(session, store, calendar, proposal | changed, zone)
    store.delete(session.account_id, ACTION_PATH)
    return None


def _execute_rename(
    session: Session, store: Store, proposal: dict[str, Any], calendar: GoogleWork, zone: str
) -> Reply:
    """«так»: назва в Google інша, ніж у питанні, — питання ще раз (Q5); та сама — запис і звіт за `via`."""
    item = proposal["items"][proposal["chosen"]]
    current = _current(calendar, item)
    if isinstance(current, str) or current[0] != item["title"]:
        return _rename_confirm(session, store, calendar, proposal, zone)
    new = _renamed(proposal, item)
    try:
        if item["type"] == "event":
            done = calendar.patch_event(item["id"], new)
        else:
            done = calendar.patch_task(item["id"], title=new)
    except (LoginExpired, MissingScopes):
        raise
    except Exception as exc:
        print(
            json.dumps(
                {"event": "error", "kind": "ActionFailed", "action": RENAME, "error": type(exc).__name__}
            )
        )
        return replace(_edit_question(proposal, zone, prefix=FAILED), state="error")
    store.delete(session.account_id, ACTION_PATH)
    if not done:
        return Reply(f"Вже немає «{item['title']}».")
    if proposal.get("via") == "press":
        return Reply(RENAMED_PRESS.format(item["title"], new))
    if item.get("day_label"):
        return Reply((RENAMED_ONCE_DAY if item.get("recurring") else RENAMED_DAY).format(_day_of(item), new))
    return Reply((RENAMED_ONCE if item.get("recurring") else RENAMED).format(new))


# ------------------------------------------------------------------ вужче питання (f11 rename-narrow-name)

NARROW = ("rename_text", "rename_name")
ASK_APPEND = "Що дописати до «{}»?"
ASK_NEW_NAME = "Скажіть нову назву для «{}»."
EXAMPLE_APPEND = " Наприклад: «розказати Сему»."
EXAMPLE_NAME = " Наприклад: «Купити картоплю»."
LIVE_S = 600  # J-2 S18: 10 хвилин від останнього показу (власник 2026-11-23)
CANCEL = "Скасувати"


def _ask_narrow(
    session: Session,
    store: Store,
    proposal: dict[str, Any],
    zone: str,
    now: datetime,
    *,
    prefix: str = "",
    again: bool = False,
) -> Reply:
    """Записати вужче питання (`rename_text` / `rename_name`) з `shown_at` цього показу й поставити його;
    перепитане — той самий id, з прикладом."""
    stage = "rename_text" if proposal["ask"] == "append" else "rename_name"
    grow = 1 if proposal.get("asked") and not again else 0
    saved = proposal | {
        "stage": stage,
        "step": proposal["step"] + grow,
        "asked": True,
        "zone": zone,
        "shown_at": now.isoformat(),
    }
    store.set(session.account_id, ACTION_PATH, saved)
    return _narrow_question(saved, prefix=prefix, again=again)


def _narrow_question(proposal: dict[str, Any], *, prefix: str = "", again: bool = False) -> Reply:
    title = proposal["items"][proposal["chosen"]]["title"]
    if proposal["stage"] == "rename_text":
        asked = ASK_APPEND.format(title) + (EXAMPLE_APPEND if again else "")
    else:
        asked = ASK_NEW_NAME.format(title) + (EXAMPLE_NAME if again else "")
    question = Question("action", _element_id(proposal), None, expires_in_s=LIVE_S)
    return Reply(_join(prefix, asked), question, choices=[CANCEL])


STOP = NO | {"нічого", "скасуй", "відміни", "скасувати"}
AGAIN = REPEAT | {"так", "да", "добре", "повторіть", "ще раз", "не почула", "що ви сказали"}
PARSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"kind": {"type": "string", "enum": ["text", "other"]}},
    "required": ["kind"],
}


def parse_answer(stage: str, text: str, item: dict[str, Any], now: datetime, *, ai: Any) -> dict[str, Any]:
    """Відповідь під вужчим питанням (контракт f9 `(stage, text, item, now) → {kind…}`): стоп- і
    перепитувальні слова — кодом; решта — один вузький виклик: текст для назви чи нове (`other`)."""
    words = matching.normal(text)
    if words in STOP:
        return {"kind": "stop"}
    if words in AGAIN:
        return {"kind": "repeat"}
    kind = _classify(stage, text, item, ai)
    return {"kind": "other"} if kind == "other" else _as_text(text)


def _as_text(text: str) -> dict[str, Any]:
    """Відповідь як текст назви без вставних звуків; нічого не лишилось — перепитати."""
    clean = _without_fillers(text)
    return {"kind": "text", "text": clean} if clean else {"kind": "repeat"}


FILLERS = frozenset({"е", "е-е", "ее", "еее", "ем", "м-м", "мм", "ну"})
MARKS = ",.…?!"


def _without_fillers(text: str) -> str:
    """Вставні звуки (J-2 1l) з початку й кінця фрази разом з розділовими знаками біля них, на сирому тексті
    (регістр і знаки всередині — як сказано); одна кінцева крапка речення — геть."""
    words = text.split()
    while words and _is_filler(words[0]):
        words.pop(0)
        while words and not words[0].strip(MARKS):  # окремі «…», «...», «,» після звуку йдуть з ним
            words.pop(0)
    while words and _is_filler(words[-1]):
        words.pop()
        while words and not words[-1].strip(MARKS):
            words.pop()
        if words:
            words[-1] = words[-1].rstrip(MARKS)
    found = " ".join(words)
    return found[:-1] if found.endswith(".") and not found.endswith("..") else found


def _is_filler(word: str) -> bool:
    return word.strip(MARKS).casefold() in FILLERS


def _classify(stage: str, text: str, item: dict[str, Any], ai: Any) -> str:
    """`text` чи `other`; збій виклику — `text` (без «так» нічого не записано, Q3), у журнал лише тип (C1)."""
    try:
        found = ai.generate_json("parse_rename", _parse_prompt(stage, item["title"], text), PARSE_SCHEMA)
    except Exception as exc:
        return _parse_failed(type(exc).__name__)
    kind = found.get("kind")
    return kind if kind in ("text", "other") else _parse_failed("BadAnswer")


def _parse_failed(error: str) -> str:
    print(json.dumps({"event": "error", "kind": "ParseRenameFailed", "error": error}))
    return "text"


def _parse_prompt(stage: str, title: str, text: str) -> str:
    """Підказка спайку P-RENAME-CLASSIFY дослівно (`poc/spike_rename_classify.py`)."""
    asked = (ASK_APPEND if stage == "rename_text" else ASK_NEW_NAME).format(title)
    what = "текст, який допишуть у кінець назви" if stage == "rename_text" else "нова назва"
    return (
        f"Застосунок спитав людину: «{asked}». Вона відповіла: «{text}».\n"
        f"text — відповідь і є {what}: будь-які слова, зокрема дія про людину («розказати Сему», «подзвонити "
        "Вользі»), предмет чи нотатка — без дня й без часу.\n"
        "other — це не відповідь, а нове: питання («які в мене задачі?», «що в мене сьогодні?»), команда "
        "застосунку («видали …», «перенеси …», «познач …», «зміни …», «додай задачу …», «запиши …») чи фраза "
        "з днем або часом («Подзвонити Вольфу завтра», «о 15:00 зустріч з Феліксом»).\n"
        "Поверни лише kind."
    )


def _answer_narrow(
    session: Session,
    store: Store,
    calendar: GoogleWork,
    proposal: dict[str, Any],
    said: str,
    zone: str,
    now: datetime,
    ai: Any,
) -> Reply | None:
    """Відповідь під вужчим питанням (J-2 S18): стоп — «Добре, нічого не змінюю.»; текст — питання S1
    «Змінити назву …?»; 10 хвилин від останнього показу минули — питання вже не діє, фраза нова (`None`)."""
    if _expired(proposal, now):
        store.delete(session.account_id, ACTION_PATH)
        return None
    item = proposal["items"][proposal["chosen"]]
    found = parse_answer(proposal["stage"], said, item, now, ai=ai)
    if found["kind"] == "stop":
        return _end(session, store)
    if found["kind"] == "repeat":
        return _ask_narrow(session, store, proposal, zone, now, again=True)
    if found["kind"] == "other":
        store.delete(session.account_id, ACTION_PATH)
        return None
    field = "append" if proposal["stage"] == "rename_text" else "new_title"
    with_text = proposal | {field: found.get("text"), "ask": None}
    return _rename_confirm(session, store, calendar, with_text, zone, now=now)


def _expired(proposal: dict[str, Any], now: datetime) -> bool:
    return (now - datetime.fromisoformat(proposal["shown_at"])).total_seconds() >= LIVE_S


def touch(session: Session, store: Store, question_id: str, now: datetime) -> None:
    """🔊 під вужчим питанням — новий показ (`shown_at = now`), лише коли це поточне питання й воно ще живе;
    інакше нічого (rename-narrow-name Seam 4)."""

    def moved(found: dict[str, Any] | None) -> dict[str, Any] | None:
        if (
            found is None
            or found.get("kind") != RENAME
            or found.get("stage") not in NARROW
            or _element_id(found) != question_id
            or _expired(found, now)
        ):
            return None
        return found | {"shown_at": now.isoformat()}

    store.transact(session.account_id, ACTION_PATH, moved)
