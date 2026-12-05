"""Застосунок FastAPI: `create_app`, маршрути S1 (оболонка, вхід, маніфест, статика) і `/api/*` S3.

Одна обробка помилок перекладає власні помилки модулів у відповіді й пише в stdout один рядок без
токенів, cookie чи email. FastAPI живе лише в цьому пакеті.
"""

import dataclasses
import hmac
import html
import json
import os
import re
import time
import urllib.parse
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from mamamemory import access, actions, assistant, cases, lead, planning, recent, trace, walker
from mamamemory.access import Session
from mamamemory.cases import documents
from mamamemory.config import Config
from mamamemory.errors import (
    AudioRejected,
    LoginExpired,
    MissingScopes,
    NotSignedIn,
)
from mamamemory.integrations import tts
from mamamemory.integrations.ai import AI, request_deadline, speech
from mamamemory.integrations.files import Files
from mamamemory.integrations.google_auth import GoogleAuth
from mamamemory.integrations.google_work import GoogleWork, TaskItem
from mamamemory.integrations.store import Store
from mamamemory.integrations.tts import Speaker
from mamamemory.planning import schedule
from mamamemory.replies import Card, Question, Reply

SESSION_COOKIE = "mm_session"
LOGIN_COOKIE = "mm_login"
LOGIN_COOKIE_S = 34560000  # [тех] межа браузера 400 днів: «задовго» видно будь-коли, вік перевіряє сервер
SIGN_IN_PAGES: dict[str, tuple[str, str]] = {
    "scopes": (
        "Без обох галочок я не бачу вашого календаря й задач. Натисніть «Увійти ще раз» і поставте обидві "
        "галочки.",
        "Увійти ще раз",
    ),
    "cancelled": (
        "Вхід скасовано. Натисніть «Увійти»; на попередженні Google — маленьке «Advanced», як в інструкції.",
        "Увійти",
    ),
    "slow": ("Вхід тривав задовго. Натисніть «Увійти ще раз».", "Увійти ще раз"),
    "failed": ("Вхід не вдався. Натисніть «Увійти ще раз».", "Увійти ще раз"),
}
"""Сторінки входу (sign-in-pages, J-4 S3, S4, S7, S8): причина → (текст, напис кнопки)."""
SIGNED_OUT_PAGE = ("Ви вийшли.", "Увійти")
"""Сторінка після виходу (sign-out, J-4 S6): кнопка — вхід з вибором акаунта."""
SIGN_IN_STATES = {"scopes": "error", "cancelled": "empty", "slow": "error", "failed": "error"}
"""`data-state` сторінки входу — вид її стану з «Вид» J-4 (e2e-seam)."""
WEB = Path(__file__).resolve().parents[1] / "web"
TO_LOGIN = "/auth/login"
AGAIN_LOGIN = "/auth/login?again=1"
SIGNED_OUT = "/auth/signed-out"
FAILED_TEXT = "Не вдалося, спробуйте ще раз."
FAILED_SPEAK = "Не вдалося озвучити."
MAX_SPEAK_CHARS = 10_000
NOT_HEARD_TEXT = "Не почула, спробуйте ще раз."
API = "/api/"
CLIENT_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
UPLOAD_ID = re.compile(r"[A-Za-z0-9_-]{1,59}")
"""`X-Material-Id` — до 59 знаків, щоб похідний `"{id}-file"` вмістився в 64."""
UPLOAD_TYPES = frozenset(
    {"image/png", "image/jpeg", "image/webp", "image/heic", "image/heif", "application/pdf", "text/plain"}
)
NOT_READ_TEXT = "Такий файл я не читаю. Надішліть фото або PDF."
EMPTY_FILE_TEXT = "Файл порожній."
"""Ідентифікатор від клієнта (`message_id`, `material_id`) — сегмент шляху Firestore без сюрпризів."""


CalendarFactory = Callable[[Session, datetime], GoogleWork]
"""Календар запиту: з облікових даних сесії й моменту початку запиту (для дедлайну)."""


def create_app(
    config: Config,
    store: Store,
    google: GoogleAuth,
    now: Callable[[], datetime],
    *,
    ai: AI | None = None,
    calendar: CalendarFactory | None = None,
    files: Files | None = None,
    speaker: Speaker | None = None,
) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.config, app.state.store, app.state.google, app.state.now = config, store, google, now
    app.state.ai, app.state.calendar, app.state.files = ai, calendar, files
    app.state.speaker = speaker
    _add_error_handling(app)
    _add_no_cache(app)
    _add_routes(app)
    app.mount("/static", StaticFiles(directory=WEB / "static"), name="static")
    return app


def current_session(request: Request) -> Session:
    """Сесія запиту: підпис і вік cookie, дозволений акаунт; облікові дані Google — на вимогу."""
    state = request.app.state
    claims = access.verify_session_cookie(
        request.cookies.get(SESSION_COOKIE),
        state.now(),
        key=state.config.session_key,
        max_age_s=state.config.session_max_age_s,
    )
    if claims.sub == walker.WALKER_ACCOUNT and not state.config.walker_token:
        raise LoginExpired("the walker's session is not valid on a service without the walker token")
    if access.signed_out_since(state.store, claims.sub, claims.iat):
        raise LoginExpired("signed out")
    return Session(
        account_id=claims.sub,
        google_credentials=partial(access.google_credentials, state.store, state.google, claims.sub),
    )


def _add_routes(app: FastAPI) -> None:
    app.add_api_route("/", _shell, methods=["GET"])
    app.add_api_route("/manifest.webmanifest", _manifest, methods=["GET"])
    app.add_api_route("/privacy", _privacy, methods=["GET"])
    app.add_api_route("/auth/login", _login, methods=["GET"])
    app.add_api_route("/auth/callback", _callback, methods=["GET"])
    app.add_api_route("/auth/logout", _logout, methods=["POST"])
    app.add_api_route("/auth/signed-out", _signed_out, methods=["GET"])
    app.add_api_route("/app.js", _script("app.js"), methods=["GET"])
    app.add_api_route("/reply_to.js", _script("reply_to.js"), methods=["GET"])
    app.add_api_route("/voice_state.js", _script("voice_state.js"), methods=["GET"])
    app.add_api_route("/reveal.js", _script("reveal.js"), methods=["GET"])
    app.add_api_route("/screen_state.js", _script("screen_state.js"), methods=["GET"])
    app.add_api_route("/recorder.js", _script("recorder.js"), methods=["GET"])
    app.add_api_route("/open_questions.js", _script("open_questions.js"), methods=["GET"])
    app.add_api_route("/message.js", _script("message.js"), methods=["GET"])
    app.add_api_route("/upload.js", _script("upload.js"), methods=["GET"])
    app.add_api_route("/picker.js", _script("picker.js"), methods=["GET"])
    app.add_api_route("/speak.js", _script("speak.js"), methods=["GET"])
    app.add_api_route("/player.js", _script("player.js"), methods=["GET"])
    app.add_api_route("/speak_button.js", _script("speak_button.js"), methods=["GET"])
    app.add_api_route("/help.js", _script("help.js"), methods=["GET"])
    app.add_api_route("/buttons.js", _script("buttons.js"), methods=["GET"])
    app.add_api_route("/dialog.js", _script("dialog.js"), methods=["GET"])
    app.add_api_route("/card.js", _script("card.js"), methods=["GET"])
    app.add_api_route("/stale.js", _script("stale.js"), methods=["GET"])
    app.add_api_route("/narrow.js", _script("narrow.js"), methods=["GET"])
    app.add_api_route("/shown_cards.js", _script("shown_cards.js"), methods=["GET"])
    app.add_api_route("/documents.js", _script("documents.js"), methods=["GET"])
    app.add_api_route("/api/files/{material_id}", _file, methods=["GET", "HEAD"])
    app.add_api_route("/api/document/answer", _document_answer, methods=["POST"])
    if app.state.config.walker_token:
        _add_walker_login(app)
    app.add_api_route("/api/open", _open, methods=["GET"])
    app.add_api_route("/api/guide", _guide, methods=["GET"])
    app.add_api_route("/api/message", _message, methods=["POST"])
    app.add_api_route("/api/transcribe", _transcribe, methods=["POST"])
    app.add_api_route("/api/plan/confirm", _confirm, methods=["POST"])
    app.add_api_route("/api/case/confirm", _case_confirm, methods=["POST"])
    app.add_api_route("/api/case/answer", _case_answer, methods=["POST"])
    app.add_api_route("/api/upload", _upload, methods=["POST"])
    app.add_api_route("/api/clarify", _clarify, methods=["POST"])
    app.add_api_route("/api/action/answer", _action_answer, methods=["POST"])
    app.add_api_route("/api/task/press", _task_press, methods=["POST"])
    app.add_api_route("/api/speak", _speak, methods=["POST"])


def _shell(request: Request) -> Response:
    current_session(request)
    response = FileResponse(WEB / "index.html", media_type="text/html")
    response.headers["Cache-Control"] = "no-cache, no-store"  # «назад» після виходу не показує розмову з кешу
    _renew_session(request, response)
    return response


def _renew_session(request: Request, response: Response) -> None:
    """Відкриття застосунку з сесією, старшою за добу, — новий строк того самого cookie (stay-signed-in)."""
    state = request.app.state
    value = access.renewed_session_cookie(
        request.cookies.get(SESSION_COOKIE),
        state.now(),
        key=state.config.session_key,
        max_age_s=state.config.session_max_age_s,
    )
    if value is not None:
        _set_cookie(response, SESSION_COOKIE, value, state.config.session_max_age_s)


def _open(request: Request) -> dict[str, Any]:
    """`GET /api/open` → `{replies, login_needed}` — незакриті питання на відкритті (S4)."""
    session = current_session(request)
    state = request.app.state
    now = state.now()
    found = assistant.open_questions(
        session,
        calendar=lambda: state.calendar(session, now),
        store=state.store,
        now=now,
        config=state.config,
    )
    for source in found.failed:
        _log_error(request, OpenQuestionSourceFailed(source), 200)
    return {"replies": [_reply_json(r) for r in found.replies], "login_needed": found.login_needed}


def _guide(request: Request) -> dict[str, Any]:
    """`GET /api/guide` → `{reply}` — гайд мовою акаунта для кнопки «Що я вмію» (calm-open).

    Нічого не пише."""
    session = current_session(request)
    state = request.app.state
    text = assistant.guide_text(access.language(session, state.store))
    claims = access.verify_session_cookie(
        request.cookies.get(SESSION_COOKIE),
        state.now(),
        key=state.config.session_key,
        max_age_s=state.config.session_max_age_s,
    )
    return {"reply": _reply_json(Reply(text)), "email": claims.email}


class SpeakTooLong(Exception):
    """Текст для озвучення понад `MAX_SPEAK_CHARS` (видно в журналі — тригер перегляду межі)."""


class SpeakerMissing(Exception):
    """Застосунок зібрано без озвучувача (`speaker=None`)."""


class OpenQuestionSourceFailed(Exception):
    """Одне джерело незакритих питань упало; у журнал іде лише назва типу."""


async def _message(request: Request) -> dict[str, Any]:
    """`{text, reply_to, message_id?, conversation?}` → `Reply` (через `assistant.handle_message`); з
    `conversation` — обмін записано в останні обміни розмови (recent-turns)."""
    session, calendar, now = _api_call(request)
    body = await request.json()
    reply_to = Question(**body["reply_to"]) if body.get("reply_to") else None
    state = request.app.state
    text = str(body.get("text", ""))
    given = body.get("message_id")
    message_id = (
        given if isinstance(given, str) and CLIENT_ID.fullmatch(given) is not None else uuid.uuid4().hex
    )
    conversation = _conversation(body)
    deadline = _deadline(state.config, now)
    started, failed = time.monotonic(), []  # клас винятку `handle_message` — для траси
    remember = _remembering(session, state.store, conversation, text, now, message_id)

    def handle() -> Reply:
        try:
            return assistant.handle_message(
                session, text, reply_to, ai=state.ai, calendar=calendar, store=state.store,
                config=state.config, now=now, message_id=message_id, deadline=deadline, clock=state.now,
                conversation=conversation,
            )  # fmt: skip
        except Exception as exc:
            failed.append(type(exc).__name__)
            raise

    def answered(reply: Reply) -> None:
        """Обмін — у розмову (recent-turns); рядок траси (turn-trace) — один, з відповіддю клієнта."""
        if remember is not None:
            remember(reply)
        trace.emit(reply.text, _reply_kind(reply), time.monotonic() - started, failed[-1] if failed else None)

    revision = os.environ.get("K_REVISION", "")
    with (
        trace.turn(
            account=session.account_id, conversation=conversation, message_id=message_id, text=text,
            revision=revision, now=now,
        ),
        request_deadline(deadline),
    ):  # fmt: skip
        return _answer(request, handle, answered, shown=body.get("shown"), calendar=calendar, now=now)


def _reply_kind(reply: Reply) -> str:
    """Вид відповіді для траси: вид питання, план, картка, документи, варіанти чи текст."""
    if reply.question is not None:
        return reply.question.kind
    if reply.plan is not None:
        return "plan"
    if reply.card is not None:
        return "card"
    if reply.documents:
        return "documents"
    if reply.choices:
        return "choices"
    return "text"


CASE_REFUSALS = ("ні", "не треба")


async def _case_answer(request: Request) -> dict[str, Any]:
    """`{material_id, answer}` — «ні» під «Створити справу «X»?», «Не треба» під «У яку справу покласти?»
    (J-3 v3 S12, S14; відгук 011): матеріал без справи, нічого не створено, другого питання немає.
    Без моделі маршрутизації (власник 2026-12-04: «Кнопку ні треба доробити.»)."""
    session = current_session(request)
    body = await request.json()
    material_id = body.get("material_id")
    valid = isinstance(material_id, str) and CLIENT_ID.fullmatch(material_id) is not None
    if body.get("answer") not in CASE_REFUSALS or not valid:
        return _reply_json(Reply(cases.NOT_ACTUAL))
    store = request.app.state.store
    return _answer(request, lambda: cases.leave_without_case(session, material_id, store=store))


async def _case_confirm(request: Request) -> dict[str, Any]:
    """`{material_id}` → `cases.confirm_case` без моделі маршрутизації (кнопка «так» під «Створити
    справу?»)."""
    session = current_session(request)
    now = request.app.state.now()
    body = await request.json()
    material_id = body.get("material_id")
    if not isinstance(material_id, str) or CLIENT_ID.fullmatch(material_id) is None:
        return _reply_json(Reply(cases.NOT_ACTUAL))
    state = request.app.state
    return _answer(
        request,
        lambda: cases.confirm_case(
            session,
            material_id,
            ai=state.ai,
            store=state.store,
            now=now,
            config=state.config,
            deadline=_deadline(state.config, now),
            clock=state.now,
        ),  # fmt: skip
    )


ACTION_ID = re.compile(r"[0-9a-f]{32}:\d+")


async def _action_answer(request: Request) -> dict[str, Any]:
    """`{action_id, answer: «так» | «ні»}` → `actions.answer` (кнопки під питанням дії, F6 S3a)."""
    session, calendar, now = _api_call(request)
    body = await request.json()
    action_id, said = body.get("action_id"), body.get("answer")
    state = request.app.state
    if not isinstance(action_id, str) or ACTION_ID.fullmatch(action_id) is None or not isinstance(said, str):
        return _reply_json(Reply(actions.NOT_ACTUAL))
    if said not in actions.YES_NO and said not in actions.labels(session, state.store):
        return _reply_json(Reply(actions.NOT_ACTUAL))
    return _answer(
        request,
        lambda: (
            actions.answer(
                session, action_id, said, store=state.store, calendar=calendar, now=now, ai=state.ai
            )
            or Reply(actions.NOT_ACTUAL)
        ),
        _remembering(session, state.store, _conversation(body), said, now),
        shown=body.get("shown"),
        calendar=calendar,
        now=now,
    )


PRESS_FAILED = "Не вдалося, натисніть ще раз."
PRESS_SAID = {"delete": "Видалити «{}»", "complete": "Зроблено «{}»"}


async def _task_press(request: Request) -> dict[str, Any]:
    """`{task_id, title, press, conversation?, shown?}` → `actions.press` без моделі (кнопки рядка картки
    «Задачі в списку», row-press); натиск — обмін розмови й один рядок траси, як фраза."""
    session, calendar, now = _api_call(request)
    body = await request.json()
    if not _press_body(body):
        return _reply_json(Reply(PRESS_FAILED))
    state = request.app.state
    said = PRESS_SAID[body["press"]].format(body["title"])
    conversation = _conversation(body)
    message_id = uuid.uuid4().hex
    started, failed = time.monotonic(), []
    remember = _remembering(session, state.store, conversation, said, now, message_id)

    def handle() -> Reply:
        try:
            return actions.press(
                session, body["task_id"], body["title"], body["press"], store=state.store, calendar=calendar,
                now=now,
            )  # fmt: skip
        except Exception as exc:
            failed.append(type(exc).__name__)
            raise

    def answered(reply: Reply) -> None:
        if remember is not None:
            remember(reply)
        trace.emit(reply.text, _reply_kind(reply), time.monotonic() - started, failed[-1] if failed else None)

    with trace.turn(
        account=session.account_id, conversation=conversation, message_id=message_id, text=said,
        revision=os.environ.get("K_REVISION", ""), now=now,
    ):  # fmt: skip
        return _answer(
            request,
            handle,
            answered,
            shown=body.get("shown"),
            calendar=calendar,
            failed_text=PRESS_FAILED,
            now=now,
        )


def _press_body(body: Any) -> bool:
    """Тіло натиску за схемою: `task_id` — рядок 1–256 символів, не `.` / `..`; `press` — один з двох;
    `title` — рядок до 1024 символів."""
    if not isinstance(body, dict):
        return False
    task_id, title = body.get("task_id"), body.get("title")
    return (
        isinstance(task_id, str)
        and 0 < len(task_id) <= 256
        and task_id not in (".", "..")
        and body.get("press") in PRESS_SAID
        and isinstance(title, str)
        and len(title) <= 1024
    )


TASKS_SOURCE = {"kind": "tasks"}


def _redraw(
    reply: Reply, shown: Any, calendar: Any, config: Config, now: datetime | None = None
) -> list[dict[str, Any]] | None:
    """Свіжі картки, які сторінка показує (row-press, redraw-all): «Задачі в списку» і картки дня й тижня —
    після запису цього запиту чи рядка, якого вже немає. Одне `list_open_tasks` на запит, одне `list_agenda`
    на вікно, один `timezone`, усе з накладанням власних записів; застаріла картка — без читань, `drop` /
    `patch`; збій — `failed` лише карткам, що показують непрочитане."""
    tasks_cards = _tasks_cards(shown)
    agendas = _agenda_cards(shown) if now is not None else []  # без `now` запиту — лише картка задач
    if not tasks_cards and not agendas:
        return None
    changes = list(getattr(calendar, "changes", []))
    if not changes and not reply.stale_row:
        return None
    event_changes = list(getattr(calendar, "event_changes", []))
    live = [(card_id, source) for card_id, source in agendas if now is not None and not _stale(source, now)]
    found: dict[str, dict[str, Any]] = {}
    tasks: list[TaskItem] | None = None
    if tasks_cards or (live and config.use_tasks):
        try:
            tasks = schedule.overlaid(
                calendar.list_open_tasks(), changes, list(getattr(calendar, "task_inserts", []))
            )
        except Exception:
            tasks = None
    for card_id in tasks_cards:
        found[card_id] = _tasks_entry(card_id, tasks)
    if live and now is not None:
        found |= _agenda_entries(live, calendar, config, now, tasks, event_changes)
    for card_id, source in agendas:
        if card_id not in found and now is not None and _stale(source, now):
            record = schedule.stale_record(card_id, source, changes, event_changes)
            if record is not None:
                found[card_id] = record
    order = [card_id for card_id in _shown_ids(shown) if card_id in found]
    return [found[card_id] for card_id in order] or None


def _tasks_entry(card_id: str, tasks: list[TaskItem] | None) -> dict[str, Any]:
    if tasks is None:
        return {"card_id": card_id, "failed": True}
    card, text = schedule.tasks_card(tasks)
    return {"card_id": card_id, "card": _card_json(card), "text": text}


def _agenda_entries(
    live: list[tuple[str, dict[str, str]]],
    calendar: Any,
    config: Config,
    now: datetime,
    tasks: list[TaskItem] | None,
    event_changes: list[Any],
) -> dict[str, dict[str, Any]]:
    """Картки агенди з тривалим днем: пояс — один раз; вікно — одне читання на ключ `(title, max(start, now),
    end)`; збій пояса — `failed` усім, збій вікна — його карткам, збій задач (з `use_tasks`) — усім."""
    try:
        tz = ZoneInfo(calendar.timezone())
    except Exception:
        return {card_id: {"card_id": card_id, "failed": True} for card_id, _ in live}
    windows: dict[tuple[str, datetime, datetime], list[Any] | None] = {}
    found: dict[str, dict[str, Any]] = {}
    for card_id, source in live:
        start = max(datetime.fromisoformat(source["start"]), now).astimezone(tz)
        end = datetime.fromisoformat(source["end"]).astimezone(tz)
        key = (source["title"], start, end)
        if key not in windows:
            try:
                windows[key] = schedule.overlaid_events(
                    calendar.list_agenda(start, end), event_changes, start, end, tz
                )
            except Exception:
                windows[key] = None
        events = windows[key]
        if events is None or (config.use_tasks and tasks is None):
            found[card_id] = {"card_id": card_id, "failed": True}
            continue
        try:
            card, text = schedule.agenda_card(
                source, now=now, tz=tz, config=config, events=events, tasks=tasks or []
            )
        except Exception:
            found[card_id] = {"card_id": card_id, "failed": True}
            continue
        found[card_id] = {"card_id": card_id, "card": _card_json(card), "text": text}
    return found


def _stale(source: dict[str, str], now: datetime) -> bool:
    """Застаріла картка агенди: її вікно минуло, чи «На завтра» / «На наступний тиждень», чий день настав."""
    start, end = datetime.fromisoformat(source["start"]), datetime.fromisoformat(source["end"])
    ahead = source["title"] in (schedule.HEADERS["tomorrow"], schedule.HEADERS["next_week"])
    return now >= end or (ahead and now >= start)


def _card_id(entry: Any) -> str | None:
    card_id = entry.get("card_id") if isinstance(entry, dict) else None
    return card_id if isinstance(card_id, str) and 0 < len(card_id) <= 16 else None


def _shown_ids(shown: Any) -> list[str]:
    if not isinstance(shown, list):
        return []
    return list(dict.fromkeys(card_id for entry in shown if (card_id := _card_id(entry)) is not None))


def _tasks_cards(shown: Any) -> list[str]:
    """`card_id` записів `shown` за схемою (рядок 1–16 символів, `source` — `{kind: "tasks"}`); решта — ні."""
    if not isinstance(shown, list):
        return []
    return [
        card_id
        for entry in shown
        if (card_id := _card_id(entry)) is not None and entry.get("source") == TASKS_SOURCE
    ]


def _agenda_cards(shown: Any) -> list[tuple[str, dict[str, str]]]:
    """Записи `shown` з `source.kind == "agenda"` за схемою (redraw-all): `start` і `end` — ISO datetime з
    поясом, `end` пізніше за `start`, `title` — один із заголовків `HEADERS`; інакше пропущено."""
    if not isinstance(shown, list):
        return []
    found = []
    for entry in shown:
        card_id = _card_id(entry)
        source = entry.get("source") if isinstance(entry, dict) else None
        if card_id is not None and isinstance(source, dict) and _agenda_source(source):
            found.append((card_id, {key: source[key] for key in ("kind", "start", "end", "title")}))
    return found


def _agenda_source(source: dict[str, Any]) -> bool:
    if source.get("kind") != "agenda" or source.get("title") not in schedule.HEADERS.values():
        return False
    try:
        start, end = datetime.fromisoformat(source["start"]), datetime.fromisoformat(source["end"])
    except (KeyError, TypeError, ValueError):
        return False
    return start.tzinfo is not None and end.tzinfo is not None and end > start


class FileReadFailed(Exception):
    """Оригінал не прочитано зі сховища (подробиці — не в журнал)."""


NOT_FOUND_BODY = {"detail": "Not Found"}


def _file(request: Request, material_id: str) -> Response:
    """`GET|HEAD /api/files/{material_id}` — оригінал фото чи файла свого акаунта (show-document); чужий,
    неіснуючий, нотатка, кривий id — той самий 404 (I2)."""
    session = current_session(request)
    state = request.app.state
    material = (
        documents.stored_file(session, state.store, material_id)
        if CLIENT_ID.fullmatch(material_id) is not None and state.files is not None
        else None
    )
    if material is None:
        return JSONResponse(NOT_FOUND_BODY, status_code=404)
    mime = material.mime or "application/octet-stream"
    headers = {
        "Content-Disposition": "inline",
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    }
    media_type = f"{mime}; charset=utf-8" if mime.startswith("text/") else mime
    if request.method == "HEAD":
        return Response(status_code=200, media_type=media_type, headers=headers)
    try:
        data = state.files.get(session.account_id, material.material_id)
    except Exception:
        _log_error(request, FileReadFailed(), 502)
        return Response(status_code=502)
    return Response(content=data, media_type=media_type, headers=headers)


async def _document_answer(request: Request) -> dict[str, Any]:
    """`{question_id, material_id}` → `documents.press` (натиск у списку документів, show-document)."""
    session, calendar, _ = _api_call(request)
    try:
        body = await request.json()
    except ValueError:
        return _reply_json(Reply(actions.NOT_ACTUAL))
    if not isinstance(body, dict):
        return _reply_json(Reply(actions.NOT_ACTUAL))
    question_id, material_id = body.get("question_id"), body.get("material_id")
    if not isinstance(question_id, str) or not isinstance(material_id, str):
        return _reply_json(Reply(actions.NOT_ACTUAL))
    state = request.app.state
    return _answer(
        request,
        lambda: documents.press(session, question_id, material_id, store=state.store, calendar=calendar),
    )


async def _clarify(request: Request) -> dict[str, Any]:
    """`{clarify_id, option}` → `assistant.answer_clarify` (кнопка під уточненням, clarify)."""
    session, calendar, now = _api_call(request)
    body = await request.json()
    clarify_id, option = body.get("clarify_id"), body.get("option")
    if not isinstance(clarify_id, str) or CLIENT_ID.fullmatch(clarify_id) is None or option not in (1, 2):
        return _reply_json(Reply(cases.NOT_ACTUAL))
    state = request.app.state
    return _answer(
        request,
        lambda: assistant.answer_clarify(
            session,
            clarify_id,
            option,
            ai=state.ai,
            calendar=calendar,
            store=state.store,
            config=state.config,
            now=now,
            deadline=_deadline(state.config, now),
            clock=state.now,
        ),  # fmt: skip
    )


async def _upload(request: Request) -> dict[str, Any]:
    """Фото чи файл (F3 S2): тіло — сам файл, `X-Material-Id`. Порядок: повтор лише заголовком → дороблення;
    тип; порожнє; завелике; інакше `cases.add_file`. Відмова — словами, без запису."""
    session = current_session(request)
    state = request.app.state
    now = state.now()
    header_id = request.headers.get("x-material-id", "")
    material_id = header_id if UPLOAD_ID.fullmatch(header_id) else uuid.uuid4().hex
    raw_type = request.headers.get("content-type")
    limit = state.config.max_upload_bytes
    data = await _body_at_most(request, limit + 1)
    mime = (raw_type or "").split(";", 1)[0].strip().lower()
    if data or raw_type:
        refusal = _refusal(mime, data, limit)
        if refusal is not None:
            return _reply_json(Reply(refusal))
    return _answer(
        request,
        lambda: cases.add_file(
            session,
            material_id,
            data or None,
            mime or None,
            ai=state.ai,
            files=state.files,
            store=state.store,
            now=now,
            config=state.config,
            deadline=_deadline(state.config, now),
            clock=state.now,
        ),  # fmt: skip
    )


def _refusal(mime: str, data: bytes, limit: int) -> str | None:
    if mime not in UPLOAD_TYPES:
        return NOT_READ_TEXT
    if not data:
        return EMPTY_FILE_TEXT
    if len(data) > limit:
        return f"Файл завеликий — до {limit // (1024 * 1024)} MB."
    return None


async def _body_at_most(request: Request, limit: int) -> bytes:
    """Тіло в пам'ять, але не більше `limit` байтів (решту не читає)."""
    received = bytearray()
    async for chunk in request.stream():
        received += chunk
        if len(received) >= limit:
            break
    return bytes(received)


async def _speak(request: Request) -> Response:
    """Flow (F5 S3): сесія (401) → `{text, part}` (400) → частина `part` тексту → TTS → 200 аудіо з `X-Parts`
    і `X-Voice` (basics-1127);
    помилка TTS чи немає озвучувача — 502, у журнал лише тип помилки (C1)."""
    session = current_session(request)
    state = request.app.state
    started = state.now()
    body = await _json_or_none(request)
    if isinstance(body, dict) and isinstance(body.get("text"), str) and len(body["text"]) > MAX_SPEAK_CHARS:
        _log_error(request, SpeakTooLong(), 400)
    chunks = _speak_parts(body)
    if chunks is None:
        return JSONResponse({"error": FAILED_SPEAK}, status_code=400)
    if isinstance(body.get("question_id"), str):
        # rename-narrow-name Seam 4: 🔊 під живим вужчим питанням — 10 хвилин від цього показу
        await run_in_threadpool(actions.touch, session, state.store, body["question_id"], started)
    found, part = chunks
    try:
        if state.speaker is None:
            raise SpeakerMissing()
        language = await run_in_threadpool(access.language, session, state.store)
        audio = await run_in_threadpool(
            partial(
                state.speaker.say,
                found[part],
                language,
                deadline=_deadline(state.config, started),
                now=state.now,
            )
        )
    except Exception as exc:
        _log_error(request, exc, 502)
        return JSONResponse({"error": FAILED_SPEAK}, status_code=502)
    headers = {"Cache-Control": "no-store", "X-Parts": str(len(found)), "X-Voice": tts.VOICE}
    return Response(audio, media_type="audio/ogg", headers=headers)


def _speak_parts(body: Any) -> tuple[list[str], int] | None:
    """Частини тексту й чинний номер `part` (лише JSON-ціле) — або `None`, коли запит нечинний."""
    if not isinstance(body, dict):
        return None
    text, part = body.get("text"), body.get("part")
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_SPEAK_CHARS:
        return None
    found = tts.parts(text)
    if type(part) is not int or not 0 <= part < len(found):
        return None
    return found, part


async def _json_or_none(request: Request) -> Any:
    try:
        return await request.json()
    except ValueError:
        return None


def _deadline(config: Config, started: datetime) -> datetime:
    """Дедлайн ланцюжка викликів запиту: таймаут запиту мінус два найдовші таймаути одного виклику."""
    return started + timedelta(seconds=config.request_timeout_s - 2 * config.call_timeout_s)


async def _transcribe(request: Request) -> Response:
    """Flow: сесія (401) → тип і тіло в пам'яті до межі (400) → розпізнавання → 200 `{text}`; помилка — 502.

    Тіло читається потоком у пам'ять і обривається, щойно межу перевищено; файлів і `store` звук не бачить."""
    session = current_session(request)
    state = request.app.state
    started = state.now()
    mime = request.headers.get("content-type", "")
    if mime.split(";", 1)[0].strip().lower().startswith("multipart/"):
        raise AudioRejected("multipart is not taken")
    audio = await _body_up_to(request, state.config.max_audio_bytes)
    deadline = started + timedelta(seconds=state.config.request_timeout_s - 2 * state.config.call_timeout_s)
    try:
        text = await run_in_threadpool(
            speech,
            audio,
            mime,
            language=await run_in_threadpool(access.language, session, state.store),
            deadline=deadline,
            client=state.ai.client(),
            config=state.config,
        )
    except AudioRejected:
        raise
    except Exception as exc:
        _log_error(request, exc, 502)
        return JSONResponse({"error": FAILED_TEXT}, status_code=502)
    return JSONResponse({"text": text})


async def _body_up_to(request: Request, limit: int) -> bytes:
    received = bytearray()
    async for chunk in request.stream():
        received += chunk
        if len(received) > limit:
            raise AudioRejected("audio over the limit")
    if not received:
        raise AudioRejected("empty audio")
    return bytes(received)


async def _confirm(request: Request) -> dict[str, Any]:
    """`{plan_id, fingerprint}` → `Reply` (через `planning.confirm`; план моделі `lead-…` —
    `lead.confirm`)."""
    session, calendar, now = _api_call(request)
    body = await request.json()
    state = request.app.state
    plan_id, fingerprint = str(body["plan_id"]), str(body["fingerprint"])

    def confirmed() -> Reply:
        if plan_id.startswith(lead.PLAN_PREFIX):
            return lead.confirm(session, plan_id, fingerprint, calendar=calendar, store=state.store, now=now)
        return planning.confirm(
            session, plan_id, fingerprint, calendar=calendar, store=state.store, now=now, config=state.config
        )

    return _answer(
        request,
        confirmed,
        shown=body.get("shown"),
        calendar=calendar,
        now=now,
    )


def _api_call(request: Request) -> tuple[Session, GoogleWork, datetime]:
    """Сесія (помилки входу → 401) і календар запиту від моменту його початку."""
    session = current_session(request)
    now = request.app.state.now()
    return session, request.app.state.calendar(session, now), now


def _reply_json(reply: Reply) -> dict[str, Any]:
    """`Reply` як JSON; `choices` — лише під уточненням (clarify), щоб решта відповідей лишилась як була."""
    data = dataclasses.asdict(reply)
    data.pop("stale_row", None)
    if data.get("question") is not None and data["question"].get("expires_in_s") is None:
        data["question"].pop("expires_in_s", None)
    if data.get("redraw") is None:
        data.pop("redraw", None)
    if data.get("choices") is None:
        data.pop("choices", None)
    if data.get("card") is None:
        data.pop("card", None)
    else:
        _trim_card(data["card"])
    if data.get("documents") is None:
        data.pop("documents", None)
    if data.get("state") is None:
        data.pop("state", None)
    return data


def _card_json(card: Card) -> dict[str, Any]:
    made = dataclasses.asdict(card)
    _trim_card(made)
    return made


def _trim_card(card: dict[str, Any]) -> None:
    """Без порожніх полів рядків (`material_id`, `task_id`, `row_id`) і без `source: None` (row-press)."""
    if card.get("source") is None:
        card.pop("source", None)
    for section in card["sections"]:
        for item in section["items"]:
            for name in ("material_id", "task_id", "row_id"):
                if item.get(name) is None:
                    item.pop(name, None)


def _answer(
    request: Request,
    handle: Callable[[], Reply],
    remember: Callable[[Reply], None] | None = None,
    *,
    shown: Any = None,
    calendar: Any = None,
    failed_text: str = FAILED_TEXT,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Помилка моделі чи Calendar — «Не вдалося» без питання; рядок у журнал без подробиць. `remember` — і
    відповідь «Не вдалося» теж (recent-turns). З `calendar` — перемальовування показаних карток."""
    try:
        reply = handle()
    except Exception as exc:
        _log_error(request, exc, 200)
        reply = Reply(failed_text, state="error")
    if calendar is not None:
        moment = now if now is not None else request.app.state.now()
        reply = dataclasses.replace(
            reply, redraw=_redraw(reply, shown, calendar, request.app.state.config, moment)
        )
    if remember is not None:
        remember(reply)
    return _reply_json(reply)


def _conversation(body: Any) -> str | None:
    """Id розмови на екрані з тіла запиту; не рядок чи не `CLIENT_ID` — `None`."""
    value = body.get("conversation")
    return value if isinstance(value, str) and CLIENT_ID.fullmatch(value) is not None else None


def _remembering(
    session: Session,
    store: Store,
    conversation: str | None,
    said: str,
    now: datetime,
    message_id: str | None = None,
) -> Callable[[Reply], None] | None:
    """Запис обміну після відповіді; без розмови — нічого."""
    if conversation is None:
        return None
    return lambda reply: recent.remember(session, store, conversation, said, reply, now, message_id)


def _script(name: str) -> Callable[[Request], Response]:
    """Код застосунку — лише з чинною сесією, як і оболонка (I1 S1)."""

    def serve(request: Request) -> Response:
        current_session(request)
        return FileResponse(WEB / name, media_type="text/javascript")

    return serve


def _privacy() -> Response:
    """Політика конфіденційності для екрана входу Google — без сесії, без вмісту оболонки (ADR-0007)."""
    return FileResponse(WEB / "privacy.html", media_type="text/html")


def _manifest() -> Response:
    return FileResponse(WEB / "manifest.webmanifest", media_type="application/manifest+json")


def _login(request: Request) -> Response:
    state = request.app.state
    again = request.query_params.get("again") == "1"
    if again:
        url, oauth_state, verifier = state.google.authorization_url(choose_account=True)
    else:
        url, oauth_state, verifier = state.google.authorization_url()
    response = RedirectResponse(url, status_code=302)
    key = state.config.session_key
    value = access.login_cookie_value(oauth_state, verifier, state.now(), key=key, again=again)
    _set_cookie(response, LOGIN_COOKIE, value, LOGIN_COOKIE_S)
    return response


def _callback(request: Request) -> Response:
    """Повернення з Google за таблицею sign-in-pages (перший рядок згори): відмова, помилка Google, cookie
    входу, «задовго», state, обмін, ID token, токени — сторінка входу з кнопкою; вдалося — сесія, 302 `/`."""
    state = request.app.state
    params = request.query_params
    cookie = request.cookies.get(LOGIN_COOKIE)
    another_attempt = access.login_cookie_state(cookie, key=state.config.session_key) not in (
        None,
        params.get("state"),
    )
    if params.get("error") == "access_denied":
        return _sign_in_failed(request, "cancelled", "SignInCancelled", keep_login=another_attempt)
    if params.get("error") or not params.get("code"):
        return _sign_in_failed(request, "failed", "SignInError", keep_login=another_attempt)
    try:
        expected_state, verifier = access.read_login_cookie(
            cookie, state.now(), key=state.config.session_key, max_age_s=state.config.login_max_age_s
        )
    except access.LoginTooSlow:
        return _sign_in_failed(request, "slow", "LoginTooSlow")
    except NotSignedIn:
        if _signed_in(request):
            return RedirectResponse("/", status_code=302)
        return _sign_in_failed(request, "failed", "NotSignedIn")
    if params.get("state") != expected_state:
        return _sign_in_failed(request, "failed", "OAuthStateMismatch", keep_login=True)
    try:
        tokens = state.google.exchange(params["code"], verifier)
        claims = state.google.verify_id_token(tokens.id_token)
        state.store.set(claims.sub, access.TOKENS_PATH, access.tokens_document(tokens, state.now()))
    except MissingScopes:
        return _sign_in_failed(request, "scopes", "MissingScopes")
    except Exception as exc:
        return _sign_in_failed(request, "failed", type(exc).__name__)
    response = RedirectResponse("/", status_code=302)
    value = access.session_cookie_value(claims.sub, claims.email, state.now(), key=state.config.session_key)
    _set_cookie(response, SESSION_COOKIE, value, state.config.session_max_age_s)
    response.delete_cookie(LOGIN_COOKIE, secure=True, httponly=True, samesite="lax")
    return response


def _logout(request: Request) -> Response:
    """`POST /auth/logout` (sign-out): чинна сесія — запис виходу (крім walker-а, Q6); cookie сесії знято,
    коли запит його приніс (`POST` з чужого сайту cookie `SameSite=Lax` не несе — і не знімає)."""
    response = RedirectResponse(SIGNED_OUT, status_code=303)
    if request.cookies.get(SESSION_COOKIE) is None:
        return response
    session = _session_or_none(request)
    if session is not None and session.account_id != walker.WALKER_ACCOUNT:
        access.record_sign_out(request.app.state.store, session.account_id, request.app.state.now())
    response.delete_cookie(SESSION_COOKIE, secure=True, httponly=True, samesite="lax")
    return response


def _session_or_none(request: Request) -> Session | None:
    try:
        return current_session(request)
    except (NotSignedIn, LoginExpired):
        return None


def _signed_out(request: Request) -> Response:
    """`GET /auth/signed-out` — «Ви вийшли.» з «Увійти», що веде на вибір акаунта (J-4 S6)."""
    return sign_in_page(*SIGNED_OUT_PAGE, AGAIN_LOGIN, "ideal")


def _sign_in_failed(request: Request, reason: str, kind: str, *, keep_login: bool = False) -> Response:
    """Сторінка входу причини з кнопкою на вхід, рядок журналу з `kind`; cookie входу знято, крім чужої
    спроби."""
    print(json.dumps({"event": "error", "kind": kind, "path": request.url.path, "status": 200}), flush=True)
    text, button = SIGN_IN_PAGES[reason]
    key = request.app.state.config.session_key
    again = access.login_cookie_again(request.cookies.get(LOGIN_COOKIE), key=key)
    response = sign_in_page(text, button, AGAIN_LOGIN if again else TO_LOGIN, SIGN_IN_STATES[reason])
    if not keep_login:
        response.delete_cookie(LOGIN_COOKIE, secure=True, httponly=True, samesite="lax")
    return response


def _signed_in(request: Request) -> bool:
    """Сесія запиту чинна (callback перезавантажено після входу); збій сховища — ні (сторінка S8)."""
    try:
        current_session(request)
    except Exception:
        return False
    return True


def _add_walker_login(app: FastAPI) -> None:
    """`/walker/login` для будь-якого методу (і TRACE, PROPFIND) — до маршрутизації, тож не 405."""

    @app.middleware("http")
    async def walker_login(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        if request.url.path == WALKER_LOGIN:
            return await _walker_login(request)
        return await call_next(request)


WALKER_LOGIN = "/walker/login"


async def _walker_login(request: Request) -> Response:
    """`POST /walker/login` (тіло `token=…`) → сесія тестового акаунта `walker` (walker-mode); інакше — 404,
    як неіснуючий маршрут."""
    state = request.app.state
    token = await _walker_token(request) if request.method == "POST" else None
    expected = state.config.walker_token.encode()
    if token is None or not expected or not hmac.compare_digest(token, expected):
        return JSONResponse(NOT_FOUND_BODY, status_code=404)
    response = RedirectResponse("/", status_code=302)
    value = access.session_cookie_value(
        walker.WALKER_ACCOUNT, walker.WALKER_EMAIL, state.now(), key=state.config.session_key
    )
    _set_cookie(response, SESSION_COOKIE, value, state.config.session_max_age_s)
    return response


async def _walker_token(request: Request) -> bytes | None:
    """Токен з тіла форми як байти; кривий розбір — `None`."""
    try:
        fields = urllib.parse.parse_qs((await request.body()).decode("utf-8"), strict_parsing=True)
    except ValueError:
        return None
    values = fields.get("token") or []
    return values[0].encode() if len(values) == 1 else None


def _set_cookie(response: Response, name: str, value: str, max_age_s: int) -> None:
    response.set_cookie(name, value, max_age=max_age_s, secure=True, httponly=True, samesite="lax")


SIGN_IN_HTML = """<!doctype html>
<html lang="uk">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Мамина пам'ять</title>
<style>
  body {{ font-family: sans-serif; font-size: 22px; margin: 0; padding: 24px 16px; background: #faf8f4;
          color: #222; }}
  h1 {{ font-size: 26px; margin: 0 0 16px; color: #2f6b4f; }}
  p {{ line-height: 1.4; margin: 0 0 28px; }}
  a {{ display: inline-block; font-size: 24px; padding: 16px 32px; border-radius: 12px; background: #2f6b4f;
       color: #fff; text-decoration: none; }}
</style>
</head>
<body data-state="{state}">
<h1>Мамина пам'ять</h1>
<p>{text}</p>
<a href="{href}">{button}</a>
</body>
</html>
"""


def sign_in_page(text: str, button: str, href: str, state: str = "error") -> HTMLResponse:
    """Сторінка входу (sign-in-pages, J-4 S3, S4, S7, S8): заголовок, текст і одна кнопка-посилання; без сесії
    й скриптів, не кешується."""
    page = SIGN_IN_HTML.format(
        text=html.escape(text), button=html.escape(button), href=html.escape(href), state=html.escape(state)
    )
    return HTMLResponse(page, headers={"Cache-Control": "no-store"})


def _to_login() -> Response:
    return RedirectResponse(TO_LOGIN, status_code=302)


def _add_error_handling(app: FastAPI) -> None:
    app.add_exception_handler(AudioRejected, _not_heard)
    for login_error in (NotSignedIn, LoginExpired, MissingScopes):
        app.add_exception_handler(login_error, _login_needed)


def _not_heard(request: Request, exc: Exception) -> Response:
    _log_error(request, exc, 400)
    return JSONResponse({"error": NOT_HEARD_TEXT}, status_code=400)


def _login_needed(request: Request, exc: Exception) -> Response:
    """На `/api/*` — 401 без `Location` (`fetch` не йде за 302 на Google); деінде — 302 на вхід S1."""
    if request.url.path.startswith(API):
        _log_error(request, exc, 401)
        return Response(status_code=401)
    _log_error(request, exc, 302)
    return _to_login()


def _log_error(request: Request, exc: Exception, status: int) -> None:
    line = {"event": "error", "kind": type(exc).__name__, "path": request.url.path, "status": status}
    print(json.dumps(line), flush=True)


def _add_no_cache(app: FastAPI) -> None:
    @app.middleware("http")
    async def no_cache(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-cache")
        return response
