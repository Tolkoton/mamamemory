"""Проби справжніх сервісів: `mm store probe` питає dev-базу Firestore, а з `--file` — dev-бакет, і друкує
їхні відповіді (П2); `mm model ask` і `mm model read` питають Gemini у Vertex AI `eu` (П1, П3).

Джерело: docs/architecture.md — 2.2 «Сховище» і 2.4 «Моделі» («Справжній запуск»), 2.13 «Пульт», «Вивід `mm`»,
6.2, 9.2 П1, П2 і П3, розділ 8 рядки 02, 04 і 12; docs/essence.md E-60. `mm plans probe` (П6, П7, П8, картка 24) —
унизу файла, зі своїм джерелом.
Пише лише під `accounts/probe-МІТКА/` і об'єктами `probe-МІТКА/…`; змісту людей не читає й не друкує, змісту
файла не друкує (лише довжина, sha256, тип). Видалення — лише тут, клієнтом зі `store`: у продукті видалення немає.
"""

import contextlib
import hashlib
import logging
import mimetypes
import re
import secrets
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from mamamemory.base import clock, config, errors
from mamamemory.models import gemini
from mamamemory.plans import read as plans_read
from mamamemory.plans import write
from mamamemory.signin import oauth
from mamamemory.store import files
from mamamemory.store.account import ROOT, Account, account_ids, firestore_client

PROBE_PREFIX = "probe-"
PROBE_PATH = "probe/check"


def store_probe() -> int:
    """Запис, читання, зміна транзакцією, видалення й читання після видалення під `accounts/probe-МІТКА/`."""
    settings = config.load()
    client = firestore_client(settings.gcp_project, settings.firestore_database)
    label = secrets.token_hex(4)
    account = Account(PROBE_PREFIX + label)
    print(f"база: {settings.firestore_database}")
    print(f"мітка: {label}")
    print(f"шлях: {account.path(PROBE_PATH)}")

    data: dict[str, Any] = {"label": label, "n": 1, "at": datetime.now(UTC).isoformat()}
    written_at = account.set(PROBE_PATH, data)
    print(f"set: записано, час запису Firestore {written_at.isoformat()}")

    read = account.get(PROBE_PATH)
    print(f"get: {read}")
    ok = read == data

    def bump(current: dict[str, Any] | None) -> dict[str, Any] | None:
        if current is None:
            return None
        return {**current, "n": current["n"] + 1}

    changed = account.change(PROBE_PATH, bump)
    print(f"change (транзакція): записано {changed}")
    after_change = account.get(PROBE_PATH)
    print(f"get після change: {after_change}")
    ok = ok and changed is not None and changed["n"] == 2 and after_change == changed

    deleted = client.document(account.path(PROBE_PATH)).delete()
    print(f"delete: час видалення Firestore {deleted}")

    after_delete = account.get(PROBE_PATH)
    print(f"get після delete: {after_delete}")
    ok = ok and after_delete is None

    print("проба: усе відповіло як очікувано" if ok else "проба: відповідь не та, що очікувано")
    return 0 if ok else 1


def _refusal(sub: str, material_id: str) -> str | None:
    """Текст відмови `open_own`; None — файл відкрився (а мав не відкритися)."""
    try:
        files.open_own(sub, material_id)
    except FileNotFoundError as error:
        return f"{type(error).__name__}: {error}"
    return None


def file_probe(path: Path, keep: bool) -> int:
    """`put` справжнього файла під `probe-МІТКА/`, `open_own` зі звіркою байтів і типу, дві відмови
    (той самий id під чужим акаунтом і неіснуючий id під своїм), прибирання (без `--keep`)."""
    settings = config.load()
    data = path.read_bytes()
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    label = secrets.token_hex(4)
    sub = PROBE_PREFIX + label
    material_id = "m-" + secrets.token_hex(8)
    print(f"бакет: {settings.files_bucket}")
    print(f"мітка: {label}")
    print(f"файл: {path.name}, байтів {len(data)}, sha256 {hashlib.sha256(data).hexdigest()}, тип {mime}")

    gs_uri = files.put(sub, material_id, data, mime)
    print(f"put: {gs_uri}")
    blob = files.storage_client().bucket(settings.files_bucket).get_blob(files.object_name(sub, material_id))
    print(
        f"Cloud Storage: об'єкт є — {blob is not None}, size {blob.size if blob else None}, "
        f"contentType {blob.content_type if blob else None}, generation {blob.generation if blob else None}"
    )

    read, read_type = files.open_own(sub, material_id)
    same = read == data and read_type == mime
    print(f"open_own: байтів {len(read)}, sha256 {hashlib.sha256(read).hexdigest()}, тип {read_type}")
    print(f"open_own: байти й тип збігаються — {'так' if same else 'ні'}")

    foreign = _refusal(sub + "-x", material_id)
    missing = _refusal(sub, "m-" + secrets.token_hex(8))
    print(f"open_own той самий id під {sub}-x: {foreign or 'ВІДКРИВСЯ'}")
    print(f"open_own неіснуючий id під {sub}: {missing or 'ВІДКРИВСЯ'}")
    refusals_same = foreign is not None and foreign == missing
    print(f"відмови однакові: {'так' if refusals_same else 'ні'}")

    if keep:
        print(f"лишено: id {material_id}, gs_uri {gs_uri}")
        removed = True
    else:
        bucket = files.storage_client().bucket(settings.files_bucket)
        bucket.blob(files.object_name(sub, material_id)).delete(timeout=settings.call_timeout_s)
        removed = bucket.get_blob(files.object_name(sub, material_id)) is None
        print(f"delete: об'єкт прибрано — {'так' if removed else 'ні'}")

    ok = blob is not None and same and refusals_same and removed
    print("проба: усе відповіло як очікувано" if ok else "проба: відповідь не та, що очікувано")
    return 0 if ok else 1


FICTIONAL = Path(__file__).resolve().parent.parent / "poc" / "out"
"""Файли з вигаданими даними: лише для них `mm model read` друкує прочитаний текст і опис («Вивід `mm`»)."""
SHOWN_CHARS = 300


def _deadline() -> datetime:
    return datetime.now(UTC) + timedelta(seconds=config.load().request_timeout_s)


def model_ask(phrase: str) -> int:
    """Один крок моделі розмови з однією фразою, без інструкції й без інструментів (П1)."""
    contents: list[Any] = [{"role": "user", "parts": [{"text": phrase}]}]
    started = time.monotonic()
    response = gemini.step(contents, None, [], _deadline())
    seconds = time.monotonic() - started
    usage = response.usage_metadata
    content = response.candidates[0].content if response.candidates else None
    text = "".join(part.text or "" for part in (content.parts or []) if not part.thought) if content else ""
    print(f"модель: {config.load().model_talk} (location {config.load().vertex_location})")
    print(f"секунд: {seconds:.1f}")
    print(
        f"токени: вхід {usage.prompt_token_count if usage else None}, вихід "
        f"{usage.candidates_token_count if usage else None}, роздуми {usage.thoughts_token_count if usage else None}"
    )
    print(f"відповідь: {text}")
    return 0 if text.strip() else 1


def model_read(path: Path) -> int:
    """Файл у dev-бакет під `probe-МІТКА/`, `read_file`, тоді `summarize`, прибирання (П3). Текст і опис друкує
    лише для файлів з `poc/out/`; з інших — лише тип, секунди, довжини, так/ні."""
    settings = config.load()
    data = path.read_bytes()
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    kind = "фото" if mime.startswith("image/") else "файл"
    shown = path.resolve().is_relative_to(FICTIONAL)
    label = secrets.token_hex(4)
    sub = PROBE_PREFIX + label
    material_id = "m-" + secrets.token_hex(8)
    print(f"мітка: {label}")
    print(f"файл: {path.name}, байтів {len(data)}, тип {mime}, вид {kind}")
    deadline = _deadline()
    bucket = files.storage_client().bucket(settings.files_bucket)
    gs_uri = files.put(sub, material_id, data, mime)
    try:
        print(f"put: {gs_uri}")
        started = time.monotonic()
        text = gemini.read_file(gs_uri, mime, deadline)
        read_seconds = time.monotonic() - started
        print(f"read_file ({settings.model_read}): секунд {read_seconds:.1f}, знаків прочитано {len(text)}")
        started = time.monotonic()
        summary = gemini.summarize(text, kind, mime, deadline)
        summary_seconds = time.monotonic() - started
        print(
            f"summarize ({settings.model_read}): секунд {summary_seconds:.1f}, довжина опису {len(summary)}, "
            f"опис є — {'так' if summary else 'ні'}"
        )
        if shown:
            print(f"текст (перші {SHOWN_CHARS} знаків, вигадані дані): {text[:SHOWN_CHARS]}")
            print(f"опис (вигадані дані): {summary}")
    finally:
        bucket.blob(files.object_name(sub, material_id)).delete(timeout=settings.call_timeout_s)
        removed = bucket.get_blob(files.object_name(sub, material_id)) is None
        print(f"delete: об'єкт прибрано — {'так' if removed else 'ні'}")
    return 0 if text and summary and removed else 1


def store_probe_clean() -> int:
    """Видаляє все під `accounts/probe-*` у dev-базі й усі об'єкти `probe-*/` у dev-бакеті (картка 20: лишені
    `--keep`) і друкує, скільки; назви об'єктів, що лишились, — лише числом."""
    settings = config.load()
    client = firestore_client(settings.gcp_project, settings.firestore_database)
    probes = [sub for sub in account_ids(client) if sub.startswith(PROBE_PREFIX)]
    documents = sum(client.recursive_delete(client.collection(ROOT).document(sub)) for sub in probes)
    print(f"база: {settings.firestore_database}")
    print(f"прибрано: акаунтів-проб {len(probes)}, документів {documents}")
    bucket = files.storage_client().bucket(settings.files_bucket)
    found = list(bucket.list_blobs(prefix=PROBE_PREFIX, timeout=settings.call_timeout_s))
    for blob in found:
        blob.delete(timeout=settings.call_timeout_s)
    left = list(bucket.list_blobs(prefix=PROBE_PREFIX, timeout=settings.call_timeout_s))
    print(f"бакет: {settings.files_bucket}; прибрано об'єктів probe-*/: {len(found) - len(left)}, лишилось {len(left)}")
    return 0 if not left else 1


# --- Календар і задачі власника: `mm plans probe` (картка 24) -------------------------------------------------
#
# Джерело: docs/architecture.md — 2.5 «Справжній запуск», 2.13 «Запобіжник міток», «Спільні домовленості» («Межа
# запуску», «Запис у Google», «Вивід `mm`»), 9.2 П6, П7, П8; docs/essence.md §4.8, уроки 20 і 22, E-44.
# Пише лише записи з міткою запуску на початку назви, лише функціями `plans/write.py` і `plans/read.py` (серія —
# ще одним `POST` з `recurrence`); запис без мітки свого запуску не міняє й не видаляє — відмова. Назви друкує
# лише записів з міткою; код відповіді бере з журналу `urllib3` (лише код, без адрес).

PLAN_LABEL = re.compile(r"mm[0-9a-f]{6}", re.IGNORECASE)
"""Мітка запуску — `mm` і 6 знаків hex (2.13 «Запобіжник міток»)."""
SERIES_RULE = "RRULE:FREQ=DAILY;COUNT=3"
VISIBLE_WAIT_S = 30
READ_DEADLINE_S = 30


class NotMine(Exception):
    """Запис без мітки свого запуску: `ops` його не міняє й не видаляє (2.13 «Запобіжник міток»)."""


class _LastStatus(logging.Handler):
    """Код останньої відповіді Calendar чи Tasks з рядка журналу `urllib3.connectionpool`."""

    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.status: int | None = None

    def emit(self, record: logging.LogRecord) -> None:
        args = record.args if isinstance(record.args, tuple) else ()
        host = str(args[1]) if len(args) >= 7 else ""
        if host.endswith("googleapis.com") and not host.startswith("oauth2"):
            with contextlib.suppress(TypeError, ValueError):
                self.status = int(str(args[-2]))

    def take(self) -> str:
        status, self.status = self.status, None
        return f"HTTP {status}" if status is not None else "HTTP ?"


_STATUS = _LastStatus()


def _listen() -> None:
    connection_log = logging.getLogger("urllib3.connectionpool")
    if _STATUS not in connection_log.handlers:
        connection_log.addHandler(_STATUS)
    connection_log.setLevel(logging.DEBUG)
    connection_log.propagate = False


def new_mark() -> str:
    return "mm" + secrets.token_hex(3)


def is_mark(value: str) -> bool:
    return PLAN_LABEL.fullmatch(value) is not None


def _mine(title: object, mark: str) -> None:
    if not str(title or "").lower().startswith(mark.lower()):
        raise NotMine("запис без мітки свого запуску — не міняю й не видаляю")


def _deadline_s() -> float:
    return time.monotonic() + READ_DEADLINE_S


def _answer(answer: write.Answer, *fields: str) -> str:
    """Код і названі поля відповіді Google; `GONE` — «вже немає»."""
    code = _STATUS.take()
    if isinstance(answer, write.Gone):
        return f"{code} → GONE (вже немає)"
    shown = "; ".join(f"{name} {answer.get(name)!r}" for name in fields if name in answer)
    return code + (f"; {shown}" if shown else ("; тіла немає" if not answer else ""))


def _failed(call: Callable[[], write.Answer], *fields: str) -> str:
    """Відповідь на запис, що може не вдатися: відмову Google друкує кодом, а не падає."""
    try:
        return _answer(call(), *fields)
    except errors.GoogleFailed as failed:
        _STATUS.take()
        return f"GoogleFailed: {failed}"


def _read(answer: dict[str, Any] | None, *fields: str) -> str:
    code = _STATUS.take()
    if answer is None:
        return f"{code} → None (вже немає)"
    return f"{code}; " + "; ".join(f"{name} {answer.get(name)!r}" for name in fields if name in answer)


def _title(answer: write.Answer) -> object:
    return None if isinstance(answer, write.Gone) else answer.get("summary") or answer.get("title")


def _day(zone: str, days: int) -> datetime:
    """Північ дня «сьогодні + days» у поясі календаря."""
    day = clock.now(zone).date() + timedelta(days=days)
    return datetime(day.year, day.month, day.day, tzinfo=ZoneInfo(zone))


def _at(day: datetime, hour: int, minute: int = 0) -> datetime:
    return day.replace(hour=hour, minute=minute)


def _seen_after(started: float, seen: Callable[[], bool]) -> str:
    """Щосекунди, до 30 с: через скільки секунд читання бачить щойно записане (П8)."""
    while True:
        if seen():
            return f"{time.monotonic() - started:.1f} с"
        if time.monotonic() - started >= VISIBLE_WAIT_S:
            return f"не видно й через {VISIBLE_WAIT_S} с"
        time.sleep(1)


def _create_series(account: Account, series_id: str, title: str, start: datetime, end: datetime, zone: str) -> None:
    """Серія — одним `POST` з `recurrence` (щодня три дні), `sendUpdates=none`, без `reminders`."""
    body: dict[str, Any] = {
        "id": series_id,
        "summary": title,
        "start": {"dateTime": start.isoformat(), "timeZone": zone},
        "end": {"dateTime": end.isoformat(), "timeZone": zone},
        "recurrence": [SERIES_RULE],
    }
    response = oauth.google_session(account).post(
        plans_read.EVENTS, params=write.NO_UPDATES, json=body, timeout=config.load().call_timeout_s
    )
    _STATUS.take()
    if response.status_code != 200:
        raise errors.GoogleFailed(f"серія: HTTP {response.status_code}")
    answer = response.json()
    print(
        f"  POST серії: HTTP {response.status_code}; id {answer.get('id')!r}; recurrence {answer.get('recurrence')!r}; "
        f"reminders {answer.get('reminders')!r}"
    )


def _instances(account: Account, series_id: str, zone: str) -> list[plans_read.Event]:
    events = plans_read.read_events(account, _day(zone, 1), _day(zone, 5), _deadline_s())
    _STATUS.take()
    return [event for event in events if event.id.startswith(series_id + "_")]


def _when(event: plans_read.Event, zone: str) -> str:
    tz = ZoneInfo(zone)
    return f"{event.start.astimezone(tz):%Y-%m-%d %H:%M}–{event.end.astimezone(tz):%H:%M}"


def plans_probe(account: Account, mark: str, keep: bool) -> int:
    """Проби П6, П7, П8, П19, П20 у календарі й задачах власника записами з міткою `mark`; без `keep` прибирає все
    своє тією самою командою, і після збою теж; з `keep` лише створює подію, задачу й серію і друкує їхні id і час."""
    _listen()
    print(f"мітка: {mark}")
    zone = plans_read.read_zone(account, _deadline_s())
    _STATUS.take()
    tomorrow = _day(zone, 1)
    print(f"пояс календаря: {zone}; завтра — {tomorrow:%Y-%m-%d}")
    eid, sid = write.event_id(f"{mark} подія"), write.event_id(f"{mark} серія")
    made: dict[str, str] = {}
    try:
        if keep:
            # свіжий id на кожен `--keep`: друга пара з тією самою міткою (картка 26а — дві однакові події) не
            # впирається в 409 першої; прибирає `--clean МІТКА` за міткою в назві, не за id
            fresh = secrets.token_hex(4)
            eid, sid = write.event_id(f"{mark} подія {fresh}"), write.event_id(f"{mark} серія {fresh}")
            return _keep(account, mark, zone, eid, sid)
        _event_probe(account, mark, zone, eid, made)
        _series_probe(account, mark, zone, sid, made)
        _task_probe(account, mark, tomorrow, made)
        _list_probe(account, mark, made)
        _move_probe(account, mark, made)
        return 0
    except NotMine as refused:
        print(f"відмова: {refused}")
        return 1
    finally:
        if not keep:
            _clean_made(account, mark, made)


def _keep(account: Account, mark: str, zone: str, eid: str, sid: str) -> int:
    """Лишає подію, задачу й серію з міткою і друкує їхні id і час; прибирає `--clean МІТКА`."""
    tomorrow = _day(zone, 1)
    title = f"{mark} проба"
    event = write.create_event(account, eid, title, _at(tomorrow, 10), _at(tomorrow, 11), zone)
    print(f"create_event: {_answer(event, 'status')}")
    task = write.create_task(account, title, tomorrow.date())
    task_id = None if isinstance(task, write.Gone) else task.get("id")
    print(f"create_task: {_answer(task, 'status')}")
    _create_series(account, sid, f"{mark} серія", _at(tomorrow, 8), _at(tomorrow, 8, 30), zone)
    task_list = write.create_list(account, title)
    list_id = None if isinstance(task_list, write.Gone) else str(task_list.get("id") or "") or None
    print(f"create_list: {_answer(task_list)}")
    refs: list[str] = []
    for n in (1, 2):
        if list_id is None:
            break
        inside = write.create_task(account, f"{mark} проба {n}", None, list_id)
        print(f"create_task у списку: {_answer(inside, 'status')}")
        if not isinstance(inside, write.Gone) and inside.get("id"):
            refs.append(plans_read.ref(list_id, str(inside["id"])))
    print("лишено:")
    print(f"  подія {eid} «{title}»: {_at(tomorrow, 10):%Y-%m-%d %H:%M}–11:00 ({zone})")
    print(f"  задача {task_id} «{title}»: термін {tomorrow:%Y-%m-%d}")
    for instance in _instances(account, sid, zone):
        print(f"  серія {sid}, входження {instance.id} «{instance.title}»: {_when(instance, zone)}")
    if list_id is not None:
        print(f"  список {list_id} «{title}»: задач {len(refs)}")
        for n, one in enumerate(refs, 1):
            print(f"    задача {one} «{mark} проба {n}»")
    print(f"прибрати: uv run mm plans probe --clean {mark}")
    return 0


def _event_probe(account: Account, mark: str, zone: str, eid: str, made: dict[str, str]) -> None:
    print("П6 подія:")
    title = f"{mark} проба"
    tomorrow = _day(zone, 1)
    start, end = _at(tomorrow, 10), _at(tomorrow, 11)
    created = write.create_event(account, eid, title, start, end, zone)
    made["event"] = eid
    print(f"  create_event: {_answer(created, 'id', 'status', 'start', 'end')}")
    reminders = None if isinstance(created, write.Gone) else created.get("reminders")
    print(f"  reminders створеної події (поля не надсилали): {reminders!r}")
    print("П8 подія:")
    day_end = _day(zone, 2)
    seen = _seen_after(
        time.monotonic(),
        lambda: any(e.id == eid for e in plans_read.read_events(account, tomorrow, day_end, _deadline_s())),
    )
    _STATUS.take()
    print(f"  read_events бачить щойно записану подію через {seen}")
    print("П6 подія (далі):")
    again = _failed(lambda: write.create_event(account, eid, title, start, end, zone), "id", "status")
    print(f"  create_event з тим самим id удруге: {again}")
    _mine(_title(created), mark)
    renamed = write.update_event(account, eid, title=f"{mark} проба змінена")
    print(f"  update_event (PATCH назви): {_answer(renamed, 'id', 'summary', 'reminders')}")
    _mine(_title(renamed), mark)
    print(f"  delete_event: {_answer(write.delete_event(account, eid))}")
    print(f"  read_event видаленої: {_read(plans_read.read_event(account, eid, _deadline_s()), 'id', 'status')}")
    print(f"  delete_event удруге: {_failed(lambda: write.delete_event(account, eid))}")
    made.pop("event", None)


def _series_probe(account: Account, mark: str, zone: str, sid: str, made: dict[str, str]) -> None:
    print("П6 серія:")
    tomorrow = _day(zone, 1)
    _create_series(account, sid, f"{mark} серія", _at(tomorrow, 8), _at(tomorrow, 8, 30), zone)
    made["series"] = sid
    instances = _instances(account, sid, zone)
    print(f"  входжень видно: {len(instances)}")
    for instance in instances:
        print(f"    {instance.id} «{instance.title}»: {_when(instance, zone)}")
    if len(instances) < 2:
        print("  входжень менше двох — далі серію не питаю")
        return
    first, second = instances[0], instances[1]
    _mine(first.title, mark)
    renamed = write.update_event(account, first.id, title=f"{mark} серія одна")
    fields = ("id", "recurringEventId", "summary", "originalStartTime")
    print(f"  update_event (PATCH назви) першого входження: {_answer(renamed, *fields)}")
    _mine(second.title, mark)
    print(f"  delete_event другого входження: {_answer(write.delete_event(account, second.id))}")
    gone = plans_read.read_event(account, second.id, _deadline_s())
    print(f"  read_event видаленого входження: {_read(gone, 'id', 'status', 'recurringEventId')}")
    after = _instances(account, sid, zone)
    print(f"  після цього входжень видно: {len(after)}")
    for instance in after:
        print(f"    {instance.id} «{instance.title}»: {_when(instance, zone)}; скасоване {instance.cancelled}")
    master = plans_read.read_event(account, sid, _deadline_s())
    print(f"  read_event самої серії: {_read(master, 'id', 'status', 'summary', 'recurrence')}")


def _task_probe(account: Account, mark: str, tomorrow: datetime, made: dict[str, str]) -> None:
    print("П7 задача:")
    title = f"{mark} проба"
    created = write.create_task(account, title, tomorrow.date())
    task_id = "" if isinstance(created, write.Gone) else str(created.get("id") or "")
    if task_id:
        made["task"] = task_id
    print(f"  create_task: {_answer(created, 'id', 'status', 'due')}")
    if not task_id:
        return
    print("П8 задача:")
    seen = _seen_after(
        time.monotonic(), lambda: any(t.id == task_id for t in plans_read.read_tasks(account, _deadline_s()))
    )
    _STATUS.take()
    print(f"  read_tasks бачить щойно записану задачу через {seen}")
    print("П7 задача (далі):")
    _mine(_title(created), mark)
    updated = write.update_task(account, task_id, title=f"{mark} проба змінена")
    same = not isinstance(updated, write.Gone) and updated.get("id") == task_id
    print(f"  update_task (PATCH назви): {_answer(updated, 'title', 'status')}; id той самий — {same}")
    _mine(_title(updated), mark)
    completed = write.complete_task(account, task_id)
    same = not isinstance(completed, write.Gone) and completed.get("id") == task_id
    print(f"  complete_task: {_answer(completed, 'status', 'completed', 'hidden')}; id той самий — {same}")
    done = plans_read.read_task(account, task_id, _deadline_s())
    print(f"  read_task виконаної: {_read(done, 'id', 'status', 'completed', 'hidden', 'deleted')}")
    print(f"  delete_task: {_answer(write.delete_task(account, task_id))}")
    gone = plans_read.read_task(account, task_id, _deadline_s())
    print(f"  read_task видаленої: {_read(gone, 'id', 'status', 'deleted', 'hidden')}")
    made.pop("task", None)


# П19 (картка 36а): docs/architecture.md — 2.5 («Списки задач за назвою», «Справжній запуск»), 3.2 (посилання
# `<id списку>.<id задачі>`), 9.2 П19, 2.13 («Запобіжник міток»: список з міткою на початку назви). Друкує лише
# коди, довжини, так/ні й числа: ні id, ні назв списків.
GOOGLE_ID = re.compile(r"[A-Za-z0-9_-]+")


def _id_shape(value: str) -> str:
    """Довжина id і чи він лише зі знаків `[A-Za-z0-9_-]` (П19); сам id не друкується."""
    return f"довжина {len(value)}, лише [A-Za-z0-9_-] — {GOOGLE_ID.fullmatch(value) is not None}"


def _code(answer: dict[str, Any] | None) -> str:
    code = _STATUS.take()
    return f"{code} → None (вже немає)" if answer is None else code


def _has_list(account: Account, list_id: str) -> bool:
    found = any(one.id == list_id for one in plans_read.read_lists(account, _deadline_s()))
    _STATUS.take()
    return found


def _list_probe(account: Account, mark: str, made: dict[str, str]) -> None:
    print("П19 списки задач:")
    lists = plans_read.read_lists(account, _deadline_s())
    _STATUS.take()
    default = next((one for one in lists if one.default), None)
    print(
        f"  read_lists: списків {len(lists)}; id з @default серед них — {default is not None}; "
        f"він перший — {bool(lists) and lists[0].default}"
    )
    if default is not None:
        print(f"  id списку задач (@default): {_id_shape(default.id)}")
    title = f"{mark} проба список"
    created = write.create_list(account, title)
    list_id = "" if isinstance(created, write.Gone) else str(created.get("id") or "")
    if list_id:
        made["list"] = list_id
    print(f"  create_list: {_answer(created)}; id {_id_shape(list_id)}")
    if not list_id:
        return
    _mine(_title(created), mark)
    seen = _seen_after(time.monotonic(), lambda: _has_list(account, list_id))
    print(f"  read_lists бачить новий список через {seen}")
    task = write.create_task(account, f"{mark} проба", None, list_id)
    bare = "" if isinstance(task, write.Gone) else str(task.get("id") or "")
    print(f"  create_task у списку: {_answer(task)}; id задачі {_id_shape(bare)}")
    if not bare:
        return
    task_ref = plans_read.ref(list_id, bare)
    made["list_task"] = task_ref
    seen = _seen_after(
        time.monotonic(),
        lambda: any(t.id == task_ref for t in plans_read.read_tasks(account, _deadline_s(), list_id=list_id)),
    )
    _STATUS.take()
    print(f"  read_tasks списку бачить задачу (Task.id — посилання) через {seen}")
    by_ref = plans_read.read_task(account, task_ref, _deadline_s())
    print(f"  read_task за посиланням: {_code(by_ref)}")
    if by_ref is not None:
        print(f"  task_of за посиланням дає посилання — {plans_read.task_of(by_ref, list_id).id == task_ref}")
    by_bare = plans_read.read_task(account, bare, _deadline_s())
    print(f"  read_task за голим id через @default: {_code(by_bare)}")
    in_default = any(t.id == bare for t in plans_read.read_tasks(account, _deadline_s()))
    _STATUS.take()
    print(f"  задача списку серед read_tasks @default — {in_default}")
    _mine(by_ref.get("title") if by_ref is not None else None, mark)
    print(f"  delete_task за посиланням: {_answer(write.delete_task(account, task_ref))}")
    made.pop("list_task", None)
    print(f"  delete_list: {_answer(write.delete_list(account, list_id))}")
    print(f"  видалений список ще серед read_lists — {_has_list(account, list_id)}")
    made.pop("list", None)


# П20 (картка 36ж): docs/architecture.md — 2.5 («Списки задач за назвою»: `move_task`), 3.2 (рядок `task_move`;
# посилання `<id списку>.<id задачі>`), 9.2 П20, 2.13 («Запобіжник міток»: списки з міткою на початку назви, задачі
# з міткою); документація Google Tasks `tasks.move`. Підзадача — сирим запитом з `parent` (як `_create_series`): у
# продукті підзадач Згода не створює. Друкує лише коди, так/ні й секунди: ні id, ні назв.
MOVE_LISTS = ("move_from", "move_to")
"""Ключі `made` двох списків П20: прибираються останніми, як `list` (`_clean_made`)."""


def _starts(mark: str) -> Callable[[str], bool]:
    """Назва починається міткою `mark` (без огляду на регістр) — список з міткою (2.13)."""
    return lambda title: title.lower().startswith(mark.lower())


def _marked(mark: str) -> Callable[[str], bool]:
    """У назві є мітка `mark` (без огляду на регістр) — задача з міткою (2.13)."""
    return lambda title: mark.lower() in title.lower()


def _create_subtask(account: Account, list_id: str, parent: str, title: str) -> str:
    """Підзадача під `parent` у списку `list_id` — одним `POST lists/{id}/tasks?parent=…`; голий id чи ""."""
    response = oauth.google_session(account).post(
        plans_read.list_tasks(list_id),
        params={"parent": parent},
        json={"title": title},
        timeout=config.load().call_timeout_s,
    )
    _STATUS.take()
    answer = response.json() if response.status_code == 200 else {}
    print(f"  POST підзадачі (parent): HTTP {response.status_code}; parent той самий — {answer.get('parent') == parent}")
    return str(answer.get("id") or "")


def _in_list(account: Account, list_id: str | None, bare: str) -> plans_read.Task | None:
    """Відкрита задача з голим id `bare` серед `read_tasks` списку `list_id` (None — `@default`)."""
    tasks = plans_read.read_tasks(account, _deadline_s(), list_id=list_id)
    _STATUS.take()
    return next((task for task in tasks if plans_read.split_ref(task.id)[1] == bare), None)


def _moved(answer: write.Answer, bare: str) -> str:
    """Код відповіді `move_task` і чи id у відповіді той самий."""
    same = not isinstance(answer, write.Gone) and answer.get("id") == bare
    return f"{_answer(answer)}; id той самий — {same}"


def _sub_line(account: Account, list_id: str | None, sub: str, parent: str) -> str:
    found = _in_list(account, list_id, sub)
    return f"є — {found is not None}; і далі підзадача — {found is not None and found.parent == parent}"


def _move_probe(account: Account, mark: str, made: dict[str, str]) -> None:
    print("П20 перенесення між списками:")
    lists = plans_read.read_lists(account, _deadline_s())
    _STATUS.take()
    default = next((one for one in lists if one.default), None)
    if default is None:
        print("  списку задач (@default) серед read_lists немає — далі не питаю")
        return
    ids: dict[str, str] = {}
    for key, n in zip(MOVE_LISTS, (1, 2), strict=True):
        created = write.create_list(account, f"{mark} проба перенос {n}")
        ids[key] = "" if isinstance(created, write.Gone) else str(created.get("id") or "")
        if ids[key]:
            made[key] = ids[key]
        print(f"  create_list {n}: {_answer(created)}")
        if not ids[key]:
            return
        _mine(_title(created), mark)
    source, target = ids["move_from"], ids["move_to"]
    task = write.create_task(account, f"{mark} проба перенос", None, source)
    bare = "" if isinstance(task, write.Gone) else str(task.get("id") or "")
    print(f"  create_task у списку 1: {_answer(task)}")
    if not bare:
        return
    made["move_task"] = plans_read.ref(source, bare)
    sub = _create_subtask(account, source, bare, f"{mark} проба перенос підзадача")
    if sub:
        made["move_sub"] = plans_read.ref(source, sub)
    old, new = plans_read.ref(source, bare), plans_read.ref(target, bare)
    moved = write.move_task(account, old, target)
    print(f"  move_task у список 2: {_moved(moved, bare)}")
    if not isinstance(moved, write.Gone) and moved.get("id") == bare:
        made["move_task"] = new
    print(f"  read_task за посиланням у списку 2: {_code(plans_read.read_task(account, new, _deadline_s()))}")
    left = plans_read.read_task(account, old, _deadline_s())
    print(f"  read_task за старим посиланням (список 1): {_read(left, 'deleted', 'hidden', 'status')}")
    seen = _seen_after(time.monotonic(), lambda: _in_list(account, target, bare) is not None)
    print(f"  read_tasks списку 2 бачить задачу через {seen}")
    if sub:
        print(f"  підзадача в списку 2: {_sub_line(account, target, sub, bare)}")
        print(f"  підзадача ще в списку 1 — {_in_list(account, source, sub) is not None}")
        if _in_list(account, target, sub) is not None:
            made["move_sub"] = plans_read.ref(target, sub)
    print(f"  move_task удруге тим самим запитом: {_failed(lambda: write.move_task(account, old, target), 'id')}")
    home = write.move_task(account, new, default.id)
    print(f"  move_task у список задач (id з @default): {_moved(home, bare)}")
    if not isinstance(home, write.Gone):
        made["move_task"] = bare
    print(f"  read_task за голим id через @default: {_code(plans_read.read_task(account, bare, _deadline_s()))}")
    if sub:
        print(f"  підзадача в списку задач: {_sub_line(account, None, sub, bare)}")
        if _in_list(account, None, sub) is not None:
            made["move_sub"] = sub
    back = write.move_task(account, bare, target)
    print(f"  move_task зі списку задач назад у список 2: {_moved(back, bare)}")
    if not isinstance(back, write.Gone):
        made["move_task"] = new
    if sub:
        print(f"  підзадача знову в списку 2: {_sub_line(account, target, sub, bare)}")
        if _in_list(account, target, sub) is not None:
            made["move_sub"] = plans_read.ref(target, sub)
    removed = _clean_list(account, source, _starts(mark), _marked(mark))
    _STATUS.take()
    print(f"  список 1 видалено — {removed >= 0}; задач у ньому було {max(removed, 0)}")
    if removed >= 0:
        made.pop("move_from", None)
        gone = _failed(lambda: write.move_task(account, new, source), "id")
        print(f"  move_task у список, якого вже немає: {gone}")
        print(f"  задача й далі в списку 2 — {_in_list(account, target, bare) is not None}")


def _clean_list(account: Account, list_id: str, starts: Callable[[str], bool], marked: Callable[[str], bool]) -> int:
    """Список, чия назва починається міткою (`starts`) і в якому немає задач без мітки (`marked`): спершу його задачі
    з міткою, тоді сам список (2.13). Скільки задач видалено; -1 — список не чіпано (немає, без мітки, з чужими
    задачами); список видалено — він сам рахується окремо тим, хто кличе."""
    found = next((one for one in plans_read.read_lists(account, _deadline_s()) if one.id == list_id), None)
    if found is None or found.default or not starts(found.title):
        return -1
    inside = plans_read.read_tasks(account, _deadline_s(), completed=True, list_id=list_id)
    if any(not marked(task.title) for task in inside):
        return -1
    removed = sum(not isinstance(write.delete_task(account, task.id), write.Gone) for task in inside)
    write.delete_list(account, list_id)
    return removed


def _clean_made(account: Account, mark: str, made: dict[str, str]) -> None:
    """Прибирання свого запуску: що лишилось від проби (подія, серія цілком, задача, задача списку, список —
    останнім), і після збою теж."""
    if not made:
        print("прибрано: усе своє видалено самою пробою")
        return
    lists = ("list", *MOVE_LISTS)
    for kind, record_id in sorted(made.items(), key=lambda one: one[0] in lists):
        try:
            if kind in lists:
                removed = _clean_list(account, record_id, _starts(mark), _marked(mark))
                _STATUS.take()
                left = "не чіпано (немає, без мітки чи з задачами без мітки)" if removed < 0 else "видалено"
                print(f"прибрано: список — {left}; задач у ньому {max(removed, 0)}")
            elif kind in ("list_task", "move_task", "move_sub"):
                task = plans_read.read_task(account, record_id, _deadline_s())
                if task is not None and not task.get("deleted"):
                    _mine(task.get("title"), mark)
                    print(f"прибрано: задача списку — {_answer(write.delete_task(account, record_id))}")
            elif kind == "task":
                task = plans_read.read_task(account, record_id, _deadline_s())
                if task is not None and not task.get("deleted"):
                    _mine(task.get("title"), mark)
                    print(f"прибрано: задача — {_answer(write.delete_task(account, record_id))}")
            else:
                event = plans_read.read_event(account, record_id, _deadline_s())
                if event is not None and event.get("status") != "cancelled":
                    _mine(event.get("summary"), mark)
                    what = "серія" if kind == "series" else "подія"
                    print(f"прибрано: {what} — {_answer(write.delete_event(account, record_id))}")
        except (errors.Failure, NotMine) as error:
            print(f"не прибрано: {kind} — {type(error).__name__}: {error}")


def plans_clean(account: Account, mark: str | None) -> int:
    """Видаляє події від учора до +365 днів (серію — цілком) і задачі разом з виконаними, у назві яких є мітка
    `mark` (без огляду на регістр) чи, коли `mark` None, будь-яка мітка цього формату; списки задач — лише ті, чия
    назва починається міткою і в яких немає задач без мітки (`_clean_list`, картка 36а); друкує, скільки, а решту —
    лише числом."""
    _listen()
    zone = plans_read.read_zone(account, _deadline_s())

    def marked(title: str) -> bool:
        return mark.lower() in title.lower() if mark else PLAN_LABEL.search(title) is not None

    events = plans_read.read_events(account, _day(zone, -1), _day(zone, 366), _deadline_s())
    targets: dict[str, str] = {}
    for event in events:
        if not marked(event.title):
            continue
        whole = plans_read.read_event(account, event.id, _deadline_s())
        series = str(whole.get("recurringEventId") or "") if whole else ""
        targets[series or event.id] = "серія" if series else "подія"
    removed = {"подія": 0, "серія": 0, "задача": 0}
    for record_id, kind in targets.items():
        removed[kind] += not isinstance(write.delete_event(account, record_id), write.Gone)
    tasks = plans_read.read_tasks(account, _deadline_s(), completed=True)
    for task in tasks:
        if marked(task.title):
            removed["задача"] += not isinstance(write.delete_task(account, task.id), write.Gone)

    def starts(title: str) -> bool:
        return title.lower().startswith(mark.lower()) if mark else PLAN_LABEL.match(title) is not None

    lists = plans_read.read_lists(account, _deadline_s())
    gone_lists = in_lists = 0
    for one in lists:
        if one.default or not starts(one.title):
            continue
        in_list = _clean_list(account, one.id, starts, marked)
        if in_list >= 0:
            gone_lists += 1
            in_lists += in_list
    _STATUS.take()
    which = f"мітки {mark}" if mark else "будь-якої мітки формату mm і 6 hex"
    print(f"прибрано записів {which}: подій {removed['подія']}, серій {removed['серія']}, задач {removed['задача']}")
    print(f"прибрано списків задач з міткою на початку назви: {gone_lists}, задач у них {in_lists}")
    print(f"разом: {sum(removed.values()) + gone_lists + in_lists}")
    print(
        f"без мітки (лише числом, не чіпано): подій {sum(not marked(e.title) for e in events)}, "
        f"задач {sum(not marked(t.title) for t in tasks)}, списків {len(lists) - gone_lists}"
    )
    return 0
