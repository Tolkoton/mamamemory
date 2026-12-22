"""Сервер: фабрика застосунку FastAPI, дедлайни в одному місці, один middleware (сесія до маршрутизації, дедлайн
запиту, `Cache-Control`) і єдине перетворення збою на `{error: {kind, text}}`, код відповіді й рядок журналу.

Джерело: docs/architecture.md — 2.11 «Сервер», «Спільні домовленості» («Налаштування», «Збій для мами», «Журнал»),
3.1 (абзац «Cookie»), 4.1 (кроки 1–2); docs/essence.md — E-01, E-08, E-21, урок 33; основа — `create_app`,
`_login_needed`, `_add_no_cache` у `src/mamamemory/http/app.py` гілки `backup/before-rewrite-2026-12-17`.

Без сесії `/api/*` дістає 401 без тіла (`fetch` не йде за 302 — урок 33); сторінкам відповідає маршрут (302 на
вхід). Довідкових сторінок FastAPI немає: сервіс відкритий без входу.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from mamamemory.api import routes
from mamamemory.base import config, errors, log, texts
from mamamemory.signin import session

API = "/api/"
OPEN_PATHS = ("/manifest.webmanifest", "/privacy")
"""Шляхи без сесії, крім `/static/…`."""
STATIC = "/static/"
TURN_TIMEOUT_S = 30
"""Дедлайн ходу (2.11: «виклик моделі 15 с, хід 30 с, запит 60 с»); змінної для нього немає — нових не додаємо."""

_STATUS: dict[type[errors.Failure], int] = {
    errors.SignInAgain: 401,
    errors.BadFile: 400,
    errors.TooSlow: 504,
    errors.GoogleFailed: 502,
    errors.ModelFailed: 502,
}


@dataclass(frozen=True)
class Deadlines:
    """Єдине місце дедлайнів, у секундах: виклик моделі, хід, увесь запит."""

    call_s: int
    turn_s: int
    request_s: int


def deadlines(settings: config.Settings) -> Deadlines:
    """Дедлайни з налаштувань — і для сервера, і для `mm say` (той самий хід поза HTTP)."""
    return Deadlines(settings.call_timeout_s, TURN_TIMEOUT_S, settings.request_timeout_s)


def create_app() -> FastAPI:
    """Застосунок; налаштування читаються тут, під час виклику, а не при імпорті."""
    settings = config.load()
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.deadlines = deadlines(settings)
    app.add_exception_handler(errors.Failure, _failure_handler)
    app.middleware("http")(_every_request)
    app.include_router(routes.router)
    return app


def failure_response(request: Request, failure: errors.Failure) -> JSONResponse:
    """Збій → `{error: {kind, text}}` з текстом для мами, код відповіді й рядок журналу `error`."""
    kind = type(failure).__name__
    status = next((code for cls, code in _STATUS.items() if isinstance(failure, cls)), 500)
    log.event("error", kind=kind, path=request.url.path, status=status)
    return JSONResponse({"error": {"kind": kind, "text": _text(failure)}}, status_code=status)


def _text(failure: errors.Failure) -> str:
    if isinstance(failure, errors.SignInAgain):
        return texts.SIGN_IN_AGAIN.text.format(action=failure.action)
    if isinstance(failure, errors.BadFile):
        return texts.BAD_FILE.get(failure.reason, texts.FAILED).text
    return texts.FAILED.text


async def _failure_handler(request: Request, exc: Exception) -> Response:
    if not isinstance(exc, errors.Failure):
        raise exc
    return failure_response(request, exc)


async def _every_request(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Дедлайн запиту, сесія до маршрутизації, `Cache-Control`."""
    path = request.url.path
    deadlines: Deadlines = request.app.state.deadlines
    now = datetime.now(UTC)
    request.state.deadline = now + timedelta(seconds=deadlines.request_s)
    if path in OPEN_PATHS or path.startswith(STATIC):
        request.state.session = None
    else:
        request.state.session = await run_in_threadpool(
            session.check_session, request.cookies.get(session.SESSION_COOKIE), now
        )
    if path.startswith(API) and not isinstance(request.state.session, session.SessionClaims):
        log.event("error", kind=request.state.session, path=path, status=401)
        response = Response(status_code=401)
    else:
        response = await call_next(request)
    if path == "/":
        response.headers["Cache-Control"] = "no-cache, no-store"
    else:
        response.headers.setdefault("Cache-Control", "no-cache")
    return response
