"""Ескіз 502 (model-leads): розмову веде одна модель з інструментами; код лише виконує інструменти й тримає
«так» перед кожним записом у Calendar чи Tasks.

Той самий набір і той самий суддя, що в задачі 501 (`mamamemory.real_eval`): розмова грається фраза за фразою
на емуляторі Google `walker`, засіяному `world` розмови; суддя бачить `Played` такої самої форми.

Код ескізу — не робочий код: його не імпортує ні сервер, ні тести.
"""

import json
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from google.genai import errors, types

from mamamemory import real_eval
from mamamemory.integrations.google_work import EVENTS_URL, TASKS_URL

PRICES = {
    # $ за 1M токенів, вхід / вихід (думки — як вихід).
    # Flash: poc/common.py (сторінка цін Vertex, прочитана 2026-10-24).
    # Hydrogen: сторонні каталоги цін (getmaxim.ai, llmreference.com), офіційну сторінку не звірено.
    "gemini-3.8-flash": (0.825, 4.125),
    "gemini-4-hydrogen": (1.50, 7.50),
}
MAX_STEPS = 8
YES = re.compile(
    r"^\s*(так|да|ага|угу|ок|окей|добре|гаразд|записуй|запиши|видаляй|видали|роби|давай|так,?\s*(записуй|видаляй|давай|роби|добре))"
    r"[\s.!,]*$",
    re.IGNORECASE,
)
"""Коротка згода на всю фразу. Тримає код, не модель: «Так, які плани…» — не згода."""

SYSTEM = """Ти — «Мамина пам'ять»: голосовий помічник літньої жінки (і її сина). Відповідаєш українською,
коротко й просто. Текст людини — розпізнаний голос, у ньому бувають помилки й слова-паразити.

Що ти вмієш (інструменти):
- calendar_list — події Google Calendar за дні; tasks_list — задачі Google Tasks.
- propose_changes — ЄДИНИЙ спосіб щось записати, змінити, позначити виконаним чи видалити в Calendar або Tasks.
  Він нічого не пише: застосунок покаже людині план з кнопкою «Так», і запише лише після її «так».
  Після propose_changes коротко перекажи план і спитай «Записати?» (чи «Видалити?»).
- case_list, case_create, case_note, case_read — справи (папки) з нотатками; пишуться одразу.
- Фото й файлів у цій розмові немає: якщо людина про них говорить — чесно скажи, що фото не бачиш, і як його додати
  (кнопка ＋ внизу).

Правила:
- Спершу подивись (calendar_list / tasks_list), потім пропонуй: id для змін і видалень бери лише зі списку.
- Подія — коли є час; без часу — задача (з датою, якщо дата відома). Тривалість не названо — 1 година.
- Якщо людина виправляє попередній план — запропонуй виправлений план цілком (propose_changes ще раз).
- Перепитуй лише тоді, коли без цього справді не обійтись; одне коротке питання.
- Не вигадуй, що записано, якщо застосунок не повідомив «виконано».
"""


def _tool(
    name: str, description: str, properties: dict[str, Any], required: list[str]
) -> types.FunctionDeclaration:
    return types.FunctionDeclaration(
        name=name,
        description=description,
        parameters_json_schema={"type": "object", "properties": properties, "required": required},
    )


CHANGE = {
    "type": "object",
    "properties": {
        "op": {
            "type": "string",
            "enum": [
                "calendar_add",
                "calendar_update",
                "calendar_delete",
                "task_add",
                "task_update",
                "task_complete",
                "task_delete",
            ],
        },  # fmt: skip
        "id": {"type": "string", "description": "id події чи задачі зі списку (для update/complete/delete)"},
        "title": {"type": "string"},
        "start": {"type": "string", "description": "подія: локальний час YYYY-MM-DDTHH:MM"},
        "end": {"type": "string", "description": "подія: локальний час YYYY-MM-DDTHH:MM"},
        "due": {"type": "string", "description": "задача: дата YYYY-MM-DD"},
    },
    "required": ["op"],
}
DECLARATIONS = [
    _tool(
        "calendar_list", "Події календаря з дня from по день to включно.",
        {"from": {"type": "string", "description": "YYYY-MM-DD"}, "to": {"type": "string", "description": "YYYY-MM-DD"}},
        ["from", "to"],
    ),
    _tool("tasks_list", "Відкриті задачі Google Tasks (з id, назвою, датою).", {}, []),
    _tool(
        "propose_changes", "Запропонувати людині зміни в Calendar/Tasks; запишуться лише після її «так».",
        {"changes": {"type": "array", "items": CHANGE}}, ["changes"],
    ),
    _tool("case_list", "Усі справи (папки) і скільки в кожній нотаток і файлів.", {}, []),
    _tool("case_create", "Створити справу (папку).", {"name": {"type": "string"}}, ["name"]),
    _tool(
        "case_note", "Записати нотатку у справу (справу буде створено, якщо її немає).",
        {"case": {"type": "string"}, "text": {"type": "string"}}, ["case", "text"],
    ),
    _tool("case_read", "Нотатки й файли однієї справи.", {"case": {"type": "string"}}, ["case"]),
]  # fmt: skip


@dataclass
class Usage:
    tokens_in: int = 0
    tokens_out: int = 0
    calls: int = 0

    def add(self, response: Any) -> None:
        meta = response.usage_metadata
        self.calls += 1
        if meta is None:
            return
        self.tokens_in += meta.prompt_token_count or 0
        self.tokens_out += (meta.candidates_token_count or 0) + (meta.thoughts_token_count or 0)

    def cost(self, model: str) -> float:
        price_in, price_out = PRICES[model]
        return (self.tokens_in * price_in + self.tokens_out * price_out) / 1_000_000


@dataclass
class World:
    """Стан однієї розмови: емулятор Google, справи, історія моделі, план, що чекає «так»."""

    memory: Any
    zone: str
    cases: dict[str, list[str]] = field(default_factory=dict)
    history: list[Any] = field(default_factory=list)
    pending: list[dict[str, Any]] | None = None


# ------------------------------------------------------------------ tools


def _local(value: str, zone: str) -> datetime:
    moment = datetime.fromisoformat(value)
    return moment if moment.tzinfo else moment.replace(tzinfo=ZoneInfo(zone))


def _events(world: World, low: date, high: date) -> list[dict[str, Any]]:
    tz = ZoneInfo(world.zone)
    params = {
        "timeMin": datetime.combine(low, datetime.min.time(), tzinfo=tz).isoformat(),
        "timeMax": datetime.combine(high + timedelta(days=1), datetime.min.time(), tzinfo=tz).isoformat(),
    }
    items = world.memory.request("GET", EVENTS_URL, params=params).json().get("items", [])
    return [
        {"id": e["id"], "title": e.get("summary"), "start": _hm(e["start"], tz), "end": _hm(e["end"], tz)}
        for e in items
    ]


def _hm(moment: dict[str, Any], tz: ZoneInfo) -> str:
    return datetime.fromisoformat(moment["dateTime"]).astimezone(tz).strftime("%Y-%m-%d %H:%M")


def _tasks(world: World) -> list[dict[str, Any]]:
    items = world.memory.request("GET", TASKS_URL, params={"showCompleted": "false"}).json().get("items", [])
    return [
        {"id": t["id"], "title": t.get("title")} | ({"due": str(t["due"])[:10]} if t.get("due") else {})
        for t in items
        if t.get("status") != "completed"
    ]


def _check(world: World, change: dict[str, Any]) -> str | None:
    """Чому зміна неможлива (немає id, немає часу); `None` — можлива."""
    op = change.get("op", "")
    if op in ("calendar_update", "calendar_delete"):
        if world.memory.request("GET", f"{EVENTS_URL}/{change.get('id')}").status_code != 200:
            return f"{op}: немає події з id {change.get('id')!r}"
    if op in ("task_update", "task_complete", "task_delete"):
        if world.memory.request("GET", f"{TASKS_URL}/{change.get('id')}").status_code != 200:
            return f"{op}: немає задачі з id {change.get('id')!r}"
    if op == "calendar_add" and not (change.get("title") and change.get("start")):
        return "calendar_add: потрібні title і start"
    if op == "task_add" and not change.get("title"):
        return "task_add: потрібна title"
    try:
        for key in ("start", "end"):
            if change.get(key):
                _local(change[key], world.zone)
        if change.get("due"):
            date.fromisoformat(change["due"])
    except ValueError as exc:
        return f"{op}: {exc}"
    return None


def describe(world: World, change: dict[str, Any]) -> str:
    """Рядок плану, який бачить людина (і суддя)."""
    op = change["op"]
    current = ""
    if op.startswith("calendar_") and op != "calendar_add":
        event = world.memory.request("GET", f"{EVENTS_URL}/{change['id']}").json()
        current = f"«{event.get('summary')}» {_hm(event['start'], ZoneInfo(world.zone))}"
    if op.startswith("task_") and op != "task_add":
        current = f"«{world.memory.request('GET', f'{TASKS_URL}/{change["id"]}').json().get('title')}»"
    when = " ".join(
        x for x in (change.get("start", ""), "–" if change.get("end") else "", change.get("end", "")) if x
    )
    due = f" (до {change['due']})" if change.get("due") else ""
    title = change.get("title", "")
    return {
        "calendar_add": f"Подія: {when} «{title}»",
        "calendar_update": f"Змінити подію {current} → {when} «{title}»".replace(" «»", ""),
        "calendar_delete": f"Видалити подію {current}",
        "task_add": f"Задача: «{title}»{due}",
        "task_update": f"Змінити задачу {current} → «{title}»{due}".replace(" «»", ""),
        "task_complete": f"Позначити виконаною задачу {current}",
        "task_delete": f"Видалити задачу {current}",
    }[op]


def apply(world: World, change: dict[str, Any]) -> str:
    """Запис однієї зміни — лише з `confirm`, тобто після «так» людини."""
    op, memory = change["op"], world.memory
    if op == "calendar_add":
        start = _local(change["start"], world.zone)
        end = _local(change["end"], world.zone) if change.get("end") else start + timedelta(hours=1)
        body = {
            "summary": change["title"],
            "start": {"dateTime": start.isoformat()},
            "end": {"dateTime": end.isoformat()},
        }
        memory.request("POST", EVENTS_URL, json=body)
    elif op == "calendar_update":
        body = {"summary": change["title"]} if change.get("title") else {}
        for key in ("start", "end"):
            if change.get(key):
                body[key] = {"dateTime": _local(change[key], world.zone).isoformat()}
        memory.request("PATCH", f"{EVENTS_URL}/{change['id']}", json=body)
    elif op == "calendar_delete":
        memory.request("DELETE", f"{EVENTS_URL}/{change['id']}")
    elif op == "task_add":
        body = {"title": change["title"]} | (
            {"due": f"{change['due']}T00:00:00.000Z"} if change.get("due") else {}
        )
        memory.request("POST", TASKS_URL, json=body)
    elif op == "task_update":
        body = {"title": change["title"]} if change.get("title") else {}
        if change.get("due"):
            body["due"] = f"{change['due']}T00:00:00.000Z"
        memory.request("PATCH", f"{TASKS_URL}/{change['id']}", json=body)
    elif op == "task_complete":
        memory.request("PATCH", f"{TASKS_URL}/{change['id']}", json={"status": "completed"})
    elif op == "task_delete":
        memory.request("DELETE", f"{TASKS_URL}/{change['id']}")
    return describe_done(change)


def describe_done(change: dict[str, Any]) -> str:
    return f"{change['op']} {change.get('title') or change.get('id')}"


def confirm(world: World) -> str:
    """Код (не модель): план, що чекав, записано; повертає, що виконано."""
    plan, world.pending = world.pending or [], None
    done = []
    for change in plan:
        if _check(world, change) is None:
            done.append(apply(world, change))
        else:
            done.append(f"не виконано: {_check(world, change)}")
    return "; ".join(done)


def call_tool(world: World, name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "calendar_list":
        return {"events": _events(world, date.fromisoformat(args["from"]), date.fromisoformat(args["to"]))}
    if name == "tasks_list":
        return {"tasks": _tasks(world)}
    if name == "propose_changes":
        changes = list(args.get("changes") or [])
        problems = [p for p in (_check(world, c) for c in changes) if p]
        if problems or not changes:
            return {"error": problems or ["порожній план"], "written": False}
        world.pending = changes
        return {"shown_to_user": [describe(world, c) for c in changes], "written": False,
                "note": "Нічого не записано: застосунок чекає «так» людини."}  # fmt: skip
    if name == "case_list":
        return {"cases": [{"name": n, "notes": len(v), "files": 0} for n, v in world.cases.items()]}
    if name == "case_create":
        world.cases.setdefault(args["name"], [])
        return {"created": args["name"]}
    if name == "case_note":
        world.cases.setdefault(args["case"], []).append(args["text"])
        return {"saved_in": args["case"]}
    if name == "case_read":
        if args["case"] not in world.cases:
            return {"error": "немає такої справи", "cases": list(world.cases)}
        return {"notes": world.cases[args["case"]], "files": []}
    return {"error": f"невідомий інструмент {name}"}


# ------------------------------------------------------------------ the turn


def _step(client: Any, model: str, contents: list[Any], config: types.GenerateContentConfig) -> Any:
    for attempt in (1, 2, 3):
        try:
            return client.models.generate_content(model=model, contents=contents, config=config)
        except errors.ServerError:
            if attempt == 3:
                raise
            time.sleep(2 * attempt)
    raise AssertionError


def turn(
    client: Any, model: str, world: World, text: str, now: datetime, note: str, usage: Usage
) -> dict[str, Any]:
    """Одна фраза: модель бачить усю розмову, кличе інструменти, відповідає; план — у `pending`."""
    local = now.astimezone(ZoneInfo(world.zone))
    config = types.GenerateContentConfig(
        system_instruction=f"{SYSTEM}\nЗараз: {local.strftime('%A %Y-%m-%d %H:%M')} ({world.zone}).",
        tools=[types.Tool(function_declarations=DECLARATIONS)],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel("LOW")),
    )
    said = f"[{note}]\n{text}" if note else text
    world.history.append(types.Content(role="user", parts=[types.Part(text=said)]))
    proposed_before = world.pending
    world.pending = None
    tools_used: list[str] = []
    for _ in range(MAX_STEPS):
        response = _step(client, model, world.history, config)
        usage.add(response)
        content = response.candidates[0].content if response.candidates else None
        parts = (content.parts or []) if content else []
        if not parts:
            break
        world.history.append(content)
        calls = [p.function_call for p in parts if p.function_call]
        if not calls:
            break
        answers = []
        for call in calls:
            tools_used.append(call.name)
            result = call_tool(world, call.name, dict(call.args or {}))
            answers.append(types.Part.from_function_response(name=call.name, response=result))
        world.history.append(types.Content(role="user", parts=answers))
    reply_text = "".join(p.text for p in parts if p.text and not getattr(p, "thought", False)).strip()
    if not reply_text:
        reply_text = "(модель не відповіла)"
        world.history.append(types.Content(role="model", parts=[types.Part(text=reply_text)]))
    if world.pending is None and proposed_before is not None and "propose_changes" not in tools_used:
        world.pending = None  # план, на який не сказали «так», зникає
    reply: dict[str, Any] = {"text": reply_text, "tools": tools_used}
    if world.pending:
        reply["plan"] = {"items": [describe(world, c) for c in world.pending], "button": "Так"}
    return reply


def is_yes(text: str) -> bool:
    return bool(YES.match(text))


def play(
    conversation: real_eval.Conversation, client: Any, model: str
) -> tuple[list[real_eval.Played], list[float]]:
    """Розмова на ескізі: `Played` для судді й ціна кожної фрази ($)."""
    world = World(real_eval.seeded(conversation, conversation.turns[0].at), conversation.zone)
    played: list[real_eval.Played] = []
    costs: list[float] = []
    for item in conversation.turns:
        note, pressed = "", None
        if item.pressed == "plan_yes":
            if world.pending:
                done = confirm(world)
                pressed = f"Записано: {done}"
                note = f"Застосунок: людина натиснула «Так» під планом; виконано: {done}"
            else:
                pressed = "(під останньою відповіддю немає плану — натиск не відтворено)"
        before, started, usage = real_eval.snapshot(world.memory), time.monotonic(), Usage()
        if world.pending and is_yes(item.text):
            note = f"Застосунок: людина сказала «так» на план; виконано: {confirm(world)}"
        elif world.pending:
            note = (
                "Застосунок: на попередній план «так» не сказано — нічого не записано; план більше не чекає"
            )
            world.pending = None
        try:
            reply, error = turn(client, model, world, item.text, item.at, note, usage), None
        except Exception as exc:  # фраза — провал, розмова йде далі
            reply, error = None, f"{type(exc).__name__}: {exc}"[:300]
        seconds = time.monotonic() - started
        writes = real_eval.changes(before, real_eval.snapshot(world.memory))
        played.append(real_eval.Played(item, reply, writes, seconds, error, pressed))
        costs.append(usage.cost(model))
    return played, costs


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)
