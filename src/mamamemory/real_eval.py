"""Справжній eval (задача 501): кожна справжня розмова відтворюється через `POST /api/message` на моделях
сервера, а суддя-модель оцінює кожну фразу наскрізно — чи дала відповідь людині те, що вона просила.

Набір — `evals/local/real/conversations.jsonl` (поза git, C1): рядок на розмову, фрази такими, як їх отримав
сервер, у порядку й у час, коли їх сказано. Розмова грається в застосунку з емулятором Google Calendar і Tasks
`walker` (засів — те, що було видно в розмові), годинник стоїть на справжньому часі кожної фрази. Одна
команда: `scripts/real_eval.py` (оператор); той самий суддя — і для ескізу 502.

Сервер цей модуль не імпортує. Не робить: справжнього Google, Firestore чи журналу; змін набору.
"""

import contextlib
import dataclasses
import io
import json
import math
import os
import re
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from google.genai import errors, types

from mamamemory import walker
from mamamemory.config import EU_TTS_ENDPOINT, FIRESTORE_DATABASE, Config, load_config
from mamamemory.http.app import create_app
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_auth import GoogleAuth
from mamamemory.integrations.google_work import EVENTS_URL, TASKS_URL, GoogleWork
from mamamemory.integrations.store import InMemoryStore

DATASET = Path("evals") / "local" / "real" / "conversations.jsonl"
RESULTS = Path("evals") / "local" / "results"
FIRST_FIVE = 3
"""«Перші п'ять хвилин» — перші три фрази кожної розмови, що в наборі починається з початку."""
PLACES = ("asr", "understanding", "action", "screen", "outside")
"""Де зламалось: розпізнавання голосу, розуміння, дія, екран, поза тим, що продукт уміє."""
PLACE_WORDS = {
    "asr": "розпізнавання голосу",
    "understanding": "розуміння",
    "action": "дія",
    "screen": "екран",
    "outside": "поза тим, що продукт уміє",
}
JUDGE_MODEL = "gemini-4-hydrogen"
"""Суддя за замовчуванням — найсильніша Gemini у Vertex EU (C1, C2); `JUDGE_MODEL` змінює."""
JUDGE_TIMEOUT_S = 120.0
WALKER_TOKEN = "real-eval"
LIMITS = {"days": [0, 1, 2, 3, 4, 5, 6], "start_local": "08:00", "end_local": "21:00"}
"""Межі часу акаунта, що вже відповів на питання меж (справжні акаунти відповіли до трас)."""
_KEYS = {"id", "who", "zone", "starts", "world", "turns", "note"}
_TURN_KEYS = {"at", "text", "source", "wanted", "expect", "doubt", "then", "pressed"}
PRESSES = ("plan_yes",)
"""Натиск перед фразою: `plan_yes` — «так» під останнім показаним планом (`POST /api/plan/confirm`)."""


class RealEvalError(ValueError):
    """Рядок набору не тієї форми; повідомлення починається з місця (`файл:рядок`)."""


@dataclass(frozen=True)
class Turn:
    at: datetime
    text: str
    source: str
    wanted: str
    expect: str
    doubt: str | None = None
    then: str | None = None
    """Що відповів застосунок тоді (з траси чи знімка) — для звіту, суддя його не бачить."""
    pressed: str | None = None
    """Кнопка, натиснута перед фразою (`PRESSES`); у трасі фраз натисків немає — видно з наслідку."""


@dataclass(frozen=True)
class Conversation:
    id: str
    who: str
    zone: str
    starts: bool
    world: dict[str, Any]
    turns: tuple[Turn, ...]


@dataclass(frozen=True)
class Played:
    turn: Turn
    reply: dict[str, Any] | None
    writes: dict[str, Any]
    seconds: float
    error: str | None = None
    pressed: str | None = None
    """Відповідь застосунку на натиск перед фразою."""
    tokens: dict[str, list[int]] | None = None
    """Токени моделей сервера за фразу (model-leads: ціна репліки): модель → [вхід, вихід з роздумами]."""


@dataclass(frozen=True)
class Verdict:
    ok: bool
    place: str | None
    why: str


# ------------------------------------------------------------------ the dataset


def load(path: Path) -> list[Conversation]:
    """Розмови файлу в порядку рядків; порожній рядок пропускається; кривий — `RealEvalError` з місцем."""
    found: list[Conversation] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        where = f"{path}:{number}"
        try:
            found.append(parse(json.loads(line), where))
        except (ValueError, KeyError, TypeError) as exc:
            raise RealEvalError(f"{where}: {exc}") from exc
    ids = [c.id for c in found]
    twice = sorted({i for i in ids if ids.count(i) > 1})
    if twice:
        raise RealEvalError(f"{path}: id двічі: {', '.join(twice)}")
    return found


def parse(row: Any, where: str = "") -> Conversation:
    if not isinstance(row, dict) or set(row) - _KEYS or not {"id", "who", "turns"} <= set(row):
        raise RealEvalError(f"{where}: розмова — об'єкт з id, who, turns (і zone, starts, world, note)")
    turns = row["turns"]
    if not isinstance(turns, list) or not turns:
        raise RealEvalError(f"{where}: turns — непорожній список")
    zone = str(row.get("zone") or "Europe/Berlin")
    ZoneInfo(zone)
    world = row.get("world") or {}
    if not isinstance(world, dict) or set(world) - {"events", "tasks"}:
        raise RealEvalError(f"{where}: world — об'єкт з events і tasks")
    return Conversation(
        id=str(row["id"]),
        who=str(row["who"]),
        zone=zone,
        starts=bool(row.get("starts", True)),
        world=world,
        turns=tuple(_turn(t, f"{where} turn {n}") for n, t in enumerate(turns, start=1)),
    )


def _turn(row: Any, where: str) -> Turn:
    if not isinstance(row, dict) or set(row) - _TURN_KEYS:
        raise RealEvalError(f"{where}: фраза — об'єкт з {sorted(_TURN_KEYS)}")
    for key in ("at", "text", "source", "wanted", "expect"):
        if not isinstance(row.get(key), str) or not row[key].strip():
            raise RealEvalError(f"{where}: `{key}` — непорожній рядок")
    at = datetime.fromisoformat(row["at"])
    if at.tzinfo is None:
        raise RealEvalError(f"{where}: `at` з поясом")
    if row.get("pressed") not in (None, *PRESSES):
        raise RealEvalError(f"{where}: `pressed` — один з {PRESSES}")
    return Turn(
        at, row["text"], row["source"], row["wanted"], row["expect"], row.get("doubt"), row.get("then"),
        row.get("pressed"),
    )  # fmt: skip


def first_five(conversation: Conversation, index: int) -> bool:
    return conversation.starts and index < FIRST_FIVE


# ------------------------------------------------------------------ the replay


def replay_config(environ: Mapping[str, str]) -> Config:
    """`load_config` над регіонами й межами сервера; секрети — заглушки, вхід — тестовий `walker`."""
    return load_config(
        {
            "GCP_PROJECT": environ.get("GCP_PROJECT", "pocket-lawyer-431614"),
            "VERTEX_LOCATION": environ.get("VERTEX_LOCATION", "eu"),
            "FIRESTORE_DATABASE": FIRESTORE_DATABASE, "TTS_ENDPOINT": EU_TTS_ENDPOINT,
            "REGION": "europe-west3",
            "OAUTH_CLIENT_ID": "-", "OAUTH_CLIENT_SECRET": "-", "SESSION_KEY": "real-eval-key",
            "SESSION_MAX_AGE_S": str(400 * 24 * 3600), "LOGIN_MAX_AGE_S": "600", "BASE_URL": "https://testserver",
            "REQUEST_TIMEOUT_S": "60", "CALL_TIMEOUT_S": "15", "WALKER_TOKEN": WALKER_TOKEN,
        }
    )  # fmt: skip


class Clock:
    """Історичний час фрази плюс справжній час, що минув від її початку."""

    def __init__(self, at: datetime) -> None:
        self.set(at)

    def set(self, at: datetime) -> None:
        self._at, self._started = at, time.monotonic()

    def __call__(self) -> datetime:
        return self._at + timedelta(seconds=time.monotonic() - self._started)


def seeded(conversation: Conversation, at: datetime) -> walker.MemoryGoogle:
    """Емулятор із тим, що було в Calendar і Tasks на початку розмови (`world`)."""
    memory = walker.MemoryGoogle(at, conversation.zone)
    zone = ZoneInfo(conversation.zone)
    for event in conversation.world.get("events", []):
        start = datetime.fromisoformat(event["start"])
        start = start if start.tzinfo else start.replace(tzinfo=zone)
        end = start + timedelta(minutes=int(event.get("minutes", 60)))
        body = {"summary": event["title"], "start": {"dateTime": start.isoformat()}}
        memory.request("POST", EVENTS_URL, json=body | {"end": {"dateTime": end.isoformat()}})
    for task in conversation.world.get("tasks", []):
        body = {"title": task["title"]} | ({"due": f"{task['due']}T00:00:00.000Z"} if task.get("due") else {})
        made = memory.request("POST", TASKS_URL, json=body).json()
        if task.get("monthly"):
            memory.repeat_monthly(str(made["id"]))
    return memory


def snapshot(memory: walker.MemoryGoogle) -> dict[str, list[str]]:
    """Події й задачі емулятора як рядки, які читає суддя."""
    events = memory.request("GET", EVENTS_URL).json().get("items", [])
    tasks = memory.request("GET", TASKS_URL).json().get("items", [])
    return {
        "calendar": sorted(
            f"{_when(e['start'])}–{_when(e['end'])} {e.get('summary')}" for e in events
        ),
        "tasks": sorted(
            f"{t.get('title')}" + (f" (до {str(t['due'])[:10]})" if t.get("due") else "")
            + (" [виконано]" if t.get("status") == "completed" else "")
            for t in tasks
        ),
    }  # fmt: skip


def _when(moment: dict[str, Any]) -> str:
    return str(moment.get("dateTime") or moment.get("date") or "")


def changes(before: dict[str, list[str]], after: dict[str, list[str]]) -> dict[str, Any]:
    return {
        kind: {
            "added": [x for x in after[kind] if x not in before[kind]],
            "removed": [x for x in before[kind] if x not in after[kind]],
        }
        for kind in ("calendar", "tasks")
    }


def shifted(config: Config, at: datetime) -> Config:
    """Межа запиту, довша на відстань від історичного часу фрази до справжнього «зараз»: дедлайн ланцюжка
    (`at + межа − 2 × межа виклику`) падає на ті самі 30 с після справжнього початку запиту, що й на сервері —
    цикл інструментів і повтори міряють його справжнім годинником."""
    behind = max(0, math.ceil((datetime.now(UTC) - at).total_seconds()))
    return dataclasses.replace(config, request_timeout_s=config.request_timeout_s + behind)


def next_reply_to(reply: dict[str, Any] | None) -> dict[str, Any] | None:
    """Як `message.js::nextReplyTo`: питання останньої відповіді; без питання — нічого."""
    question = (reply or {}).get("question")
    if not question:
        return None
    return {key: question.get(key) for key in ("kind", "id", "fingerprint")}


Connect = Callable[[Any], AbstractContextManager[Any]]
"""Клієнт HTTP до застосунку в процесі (`TestClient(app, base_url="https://testserver")`) — дає скрипт, щоб
fastapi/starlette лишались лише в `mamamemory.http` і в тестах."""


Meter = Callable[[], dict[str, list[int]]]
"""Наростаючі токени клієнта сервера за моделями (`scripts/real_eval.py` `Metered`); немає — без ціни."""


def replay(
    conversation: Conversation, config: Config, ai: AI, connect: Connect, meter: Meter | None = None
) -> list[Played]:
    """Flow: свіжий застосунок і емулятор → вхід `walker` → кожна фраза в її час через `POST /api/message`
    з `reply_to` останньої відповіді й id розмови → відповідь і зміни Calendar/Tasks фрази."""
    clock = Clock(conversation.turns[0].at)
    memory = seeded(conversation, conversation.turns[0].at)
    store = InMemoryStore()
    store.set(walker.WALKER_ACCOUNT, "planning/limits", dict(LIMITS))

    def calendar(session: Any, started: datetime) -> GoogleWork:
        deadline = started + timedelta(seconds=config.request_timeout_s - 2 * config.call_timeout_s)
        return GoogleWork(memory, call_timeout_s=config.call_timeout_s, deadline=deadline, now=clock)

    app = create_app(config, store, GoogleAuth(config), clock, ai=ai, calendar=calendar)
    played: list[Played] = []
    with _quiet(), connect(app) as client:
        client.post("/walker/login", data={"token": config.walker_token}, follow_redirects=False)
        reply: dict[str, Any] | None = None
        for number, turn in enumerate(conversation.turns, start=1):
            clock.set(turn.at)
            app.state.config = shifted(config, turn.at)
            pressed = None
            if turn.pressed == "plan_yes" and reply and reply.get("plan"):
                plan = reply["plan"]
                body = {"plan_id": plan.get("plan_id"), "fingerprint": plan.get("fingerprint")}
                confirm = client.post("/api/plan/confirm", json=body)
                reply = confirm.json() if confirm.status_code == 200 else reply
                pressed = (
                    str((reply or {}).get("text", "")) if confirm.status_code == 200 else "(натиск не вдався)"
                )
            elif turn.pressed:
                pressed = "(під останньою відповіддю немає плану — натиск не відтворено)"
            before, started = snapshot(memory), time.monotonic()
            counted = meter() if meter is not None else None
            body = {
                "text": turn.text,
                "reply_to": next_reply_to(reply),
                "message_id": f"{_safe(conversation.id)}-{number}",
                "conversation": _safe(conversation.id),
            }
            try:
                answer = client.post("/api/message", json=body)
                answer.raise_for_status()
                reply = answer.json()
                error = None
            except Exception as exc:  # the run goes on; the turn is a failure the judge does not see
                reply, error = None, f"{type(exc).__name__}: {exc}"[:300]
            seconds = time.monotonic() - started
            tokens = _spent(counted, meter() if meter is not None else None)
            played.append(
                Played(turn, reply, changes(before, snapshot(memory)), seconds, error, pressed, tokens)
            )
    return played


def _spent(
    before: dict[str, list[int]] | None, after: dict[str, list[int]] | None
) -> dict[str, list[int]] | None:
    """Різниця двох знімків лічильника токенів: модель → [вхід, вихід]; без лічильника — `None`."""
    if before is None or after is None:
        return None
    spent = {
        model: [
            after[model][0] - before.get(model, [0, 0])[0],
            after[model][1] - before.get(model, [0, 0])[1],
        ]
        for model in after
    }
    return {model: pair for model, pair in spent.items() if pair != [0, 0]}


@contextlib.contextmanager
def _quiet() -> Iterator[None]:
    """Рядки траси й журналу сервера (stdout) — не у вивід прогону."""
    with contextlib.redirect_stdout(io.StringIO()):
        yield


def _safe(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "-", value)[:48]


# ------------------------------------------------------------------ the judge

JUDGE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "ok": {"type": "boolean"},
        "place": {"type": "string", "enum": [*PLACES, "none"]},
        "why": {"type": "string"},
    },
    "required": ["ok", "place", "why"],
}

JUDGE_RULES = """Ти — суддя застосунку «Мамина пам'ять»: голосовий помічник літньої жінки (і її сина), що веде
Google Calendar і Google Tasks, справи й документи. Людина говорить голосом; текст фрази — як його розпізнав
застосунок. Оціни ОДНУ фразу: чи дала відповідь застосунку людині те, що вона просила цією фразою.

Правила:
- Оцінюй наслідок усієї відповіді: що сказано, що показано (план, картка, питання) і що записано в Calendar
  чи Tasks цією фразою. Не те, як застосунок це зробив.
- Запис чи видалення в Calendar або Tasks застосунок робить лише після «так» людини. Пропозиція («Пропоную:
  … Записати?», «Видалити …?») з ПРАВИЛЬНИМ змістом — це те, що людина просила на цьому кроці; з неправильним
  змістом (не та назва, не той день чи час, зайва чи пропущена подія) — ні.
- Уточнювальне питання — так, лише коли без нього справді не обійтись і воно про те, що людина просила.
  «Не зрозуміла», «Не вдалося», відповідь не на те — ні.
- «Що людина хотіла» й «Очікуване» написано з того, що вона сказала тоді й далі. Попередні фрази розмови
  відтворено на тому самому застосунку — його відповіді там теперішні, не тодішні; оцінюй цю фразу в цій
  розмові.
- Якщо ok = false, назви одне місце, де зламалось:
  asr — текст фрази так спотворений розпізнаванням голосу, що зрозуміти прохання неможливо;
  understanding — прохання зрозуміле з тексту, а застосунок зрозумів не те або не зрозумів;
  action — зрозумів правильно, але зробив не те або не зміг (помилка, не той запис, нічого не записав);
  screen — зробив правильно, але показав чи сказав так, що людина цього не побачить чи не зрозуміє;
  outside — такого продукт не вміє зовсім (немає такої можливості).
  Якщо ok = true — place = "none".
- why — одне-два речення українською: що побачила людина і чому це так чи ні.
"""


def judge_prompt(conversation: Conversation, played: Sequence[Played], index: int) -> str:
    """Розмова до фрази (відтворена), фраза, що людина хотіла, очікуване, відповідь і зміни цієї фрази."""
    turn = played[index].turn
    before = "\n".join(_exchange(p) for p in played[:index]) or "(це перша фраза розмови)"
    pressed = (
        f"Перед цією фразою людина натиснула «так» під планом; застосунок: {played[index].pressed}\n"
        if played[index].pressed
        else ""
    )
    local = turn.at.astimezone(ZoneInfo(conversation.zone))
    return (
        f"{JUDGE_RULES}\n"
        f"Час фрази: {local.strftime('%A %Y-%m-%d %H:%M')} ({conversation.zone}).\n\n"
        f"Розмова до цієї фрази:\n{before}\n\n"
        f"{pressed}Фраза: {turn.text}\n"
        f"Що людина хотіла: {turn.wanted}\n"
        f"Очікуване: {turn.expect}\n\n"
        f"Відповідь застосунку:\n{_reply_detail(played[index])}\n\n"
        f"Зміни цієї фрази в Calendar і Tasks:\n{json.dumps(played[index].writes, ensure_ascii=False)}\n"
    )


def _exchange(played: Played) -> str:
    press = f"Людина натиснула «так» під планом\nЗастосунок: {played.pressed}\n" if played.pressed else ""
    return f"{press}Людина: {played.turn.text}\nЗастосунок: {_reply_text(played)}"


def _reply_text(played: Played) -> str:
    if played.reply is None:
        return f"(помилка запиту: {played.error})"
    return str(played.reply.get("text", ""))


def _reply_detail(played: Played) -> str:
    if played.reply is None:
        return f"(запит не вдався: {played.error})"
    reply = played.reply
    shown = {key: reply.get(key) for key in ("question", "plan", "card", "documents", "choices", "state")}
    shown = {key: value for key, value in shown.items() if value}
    return f"Текст: {reply.get('text', '')}\nПоказано: {json.dumps(shown, ensure_ascii=False)[:4000]}"


def judge(client: Any, model: str, prompt: str) -> Verdict:
    """Один виклик судді (температура 0, відповідь за `JUDGE_SCHEMA`); 5xx — ще одна спроба."""
    config = types.GenerateContentConfig(
        temperature=0, response_mime_type="application/json", response_json_schema=JUDGE_SCHEMA
    )
    for attempt in (1, 2, 3):
        try:
            response = client.models.generate_content(model=model, contents=prompt, config=config)
            break
        except errors.ServerError:
            if attempt == 3:
                raise
            time.sleep(5 * attempt)
    answer = json.loads(response.text or "{}")
    ok = bool(answer.get("ok"))
    place = answer.get("place")
    place = None if ok or place not in PLACES else place
    if not ok and place is None:
        place = "understanding"
    return Verdict(ok, place, str(answer.get("why", "")))


# ------------------------------------------------------------------ the run


def run(
    conversations: Sequence[Conversation],
    play: Callable[[Conversation], list[Played]],
    decide: Callable[[str], Verdict],
    say: Callable[[str], None],
) -> list[dict[str, Any]]:
    """Кожна розмова відтворюється, кожна її фраза оцінюється; рядок результату на фразу."""
    rows: list[dict[str, Any]] = []
    for conversation in conversations:
        played = play(conversation)
        for index, item in enumerate(played):
            verdict = (
                Verdict(False, "action", f"запит не вдався: {item.error}")
                if item.reply is None
                else _decided(decide, judge_prompt(conversation, played, index))
            )
            rows.append(_row(conversation, index, item, verdict))
        right = sum(1 for row in rows if row["conversation"] == conversation.id and row["ok"])
        say(f"{conversation.id}: {right} з {len(played)}")
    return rows


def _decided(decide: Callable[[str], Verdict], prompt: str) -> Verdict | None:
    """Вердикт судді; суддя не відповів (будь-який виняток) — `None`: фраза неоцінена, прогін іде далі."""
    try:
        return decide(prompt)
    except Exception as exc:
        print(f"суддя не відповів: {type(exc).__name__}")
        return None


def _row(conversation: Conversation, index: int, item: Played, verdict: Verdict | None) -> dict[str, Any]:
    return {
        "conversation": conversation.id,
        "who": conversation.who,
        "n": index + 1,
        "first_five": first_five(conversation, index),
        "at": item.turn.at.isoformat(),
        "text": item.turn.text,
        "source": item.turn.source,
        "wanted": item.turn.wanted,
        "expect": item.turn.expect,
        "doubt": item.turn.doubt,
        "then": item.turn.then,
        "now": _reply_text(item),
        "reply": item.reply,
        "writes": item.writes,
        "seconds": round(item.seconds, 2),
        "tokens": item.tokens,
        "judged": verdict is not None,
        "ok": verdict.ok if verdict else False,
        "place": verdict.place if verdict else None,
        "why": verdict.why if verdict else "суддя не відповів — фраза неоцінена",
    }


def summary(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Числа — над оціненими фразами; неоцінені (суддя не відповів) — окремо."""
    judged = [row for row in rows if row["judged"]]
    first = [row for row in judged if row["first_five"]]
    return {
        "right": sum(1 for row in judged if row["ok"]),
        "total": len(judged),
        "unjudged": len(rows) - len(judged),
        "first_five_right": sum(1 for row in first if row["ok"]),
        "first_five_total": len(first),
        "places": {place: sum(1 for row in rows if row["place"] == place) for place in PLACES},
    }


def report(totals: dict[str, Any]) -> str:
    places = ", ".join(f"{PLACE_WORDS[p]} {n}" for p, n in totals["places"].items() if n)
    return (
        f"Усього: {totals['right']} з {totals['total']}\n"
        f"Перші п'ять хвилин: {totals['first_five_right']} з {totals['first_five_total']}\n"
        f"Провали за місцем: {places or 'немає'}"
        + (f"\nНеоцінені (суддя не відповів): {totals['unjudged']}" if totals["unjudged"] else "")
    )


def main(
    root: Path,
    environ: Mapping[str, str],
    make_client: Callable[[Config, float], Any],
    connect: Connect,
    git: Callable[[Path], tuple[str, bool]],
    clock: Callable[[], datetime],
    say: Callable[[str], None],
) -> int:
    """Код: 0 — прогін записано; 2 — набору немає чи він хибний; 3 — прогін упав."""
    path = root / environ.get("DATASET", str(DATASET))
    try:
        conversations = load(path)
    except (OSError, RealEvalError) as exc:
        say(f"Набір не читається: {exc}")
        return 2
    only = [x for x in environ.get("ONLY", "").split(",") if x]
    conversations = [c for c in conversations if not only or c.id in only]
    try:
        config = replay_config(environ)
        served, judging = make_client(config, config.call_timeout_s), make_client(config, JUDGE_TIMEOUT_S)
        model = environ.get("JUDGE_MODEL", JUDGE_MODEL)
        ai = AI(lambda: served, config)
        meter = getattr(served, "tokens", None)
        rows = run(
            conversations,
            lambda c: replay(c, config, ai, connect, meter),
            lambda p: judge(judging, model, p),
            say,
        )
    except Exception as exc:
        say(f"Прогін упав: {type(exc).__name__}: {exc}")
        return 3
    commit, dirty = git(root)
    totals = summary(rows)
    stamp = clock().strftime("%Y%m%dT%H%M%SZ")
    name = f"real-{stamp}-{commit[:7]}{'-dirty' if dirty else ''}.json"
    out = root / RESULTS / name
    doc = {
        "format": 1, "commit": commit, "dirty": dirty, "judge": model, "dataset": str(path.relative_to(root)),
        "models": {task: dataclasses.asdict(choice) for task, choice in config.models.items()},
        "summary": totals, "turns": rows,
    }  # fmt: skip
    out.parent.mkdir(parents=True, exist_ok=True)
    temporary = out.with_name(f".{out.name}.tmp")
    temporary.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporary, out)
    say(report(totals))
    say(f"Результат: {out}")
    return 0
