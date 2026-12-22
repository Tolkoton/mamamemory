"""Запити сторінок: `GET /`, `/manifest.webmanifest`, `/static/{name}`, `/privacy`.

Джерело: docs/architecture.md — 2.11 «Сервер» («Запити»), 3.1 (абзац «Cookie»), 4.1 (кроки 1–2); docs/essence.md —
E-01, E-04; основа — `_shell`, `_renew_session`, `_set_cookie`, `_manifest`, `_privacy` у
`src/mamamemory/http/app.py` гілки `backup/before-rewrite-2026-12-17`. Manifest і значки — ті самі файли й адреси,
що в живій ревізії (значок на маминому телефоні).

Сесію перевіряє middleware ще до маршрутизації і кладе в `request.state.session` (`SessionClaims` або причина
відмови).
"""

from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Request, Response
from fastapi.responses import FileResponse, RedirectResponse

from mamamemory.base.config import Settings
from mamamemory.signin import session

WEB = Path(__file__).resolve().parents[1] / "web"
WEB_STATIC = WEB / "static"
TO_LOGIN = "/auth/login"
_FROM_WEB = (".js", ".css")
_TYPES = {".js": "text/javascript", ".css": "text/css"}

router = APIRouter()


@router.get("/")
def screen(request: Request) -> Response:
    """Без сесії — 302 на вхід; із сесією — Екран і, якщо cookie старша за добу, вона ж наново."""
    claims = request.state.session
    if not isinstance(claims, session.SessionClaims):
        return RedirectResponse(TO_LOGIN, status_code=302)
    response = FileResponse(WEB / "index.html", media_type="text/html")
    renewed = session.renew_session(claims, datetime.now(UTC))
    if renewed is not None:
        settings: Settings = request.app.state.settings
        response.set_cookie(
            session.SESSION_COOKIE,
            renewed,
            max_age=settings.session_max_age_s,
            secure=True,
            httponly=True,
            samesite="lax",
        )
    return response


@router.get("/manifest.webmanifest")
def manifest() -> Response:
    return FileResponse(WEB / "manifest.webmanifest", media_type="application/manifest+json")


@router.get("/static/{name}")
def static(name: str) -> Response:
    """Файл з `web/static/`; немає там — `.js` чи `.css` з `web/` (без підтек); решта — 404."""
    found = _plain_file(WEB_STATIC, name)
    if found is None and name.endswith(_FROM_WEB):
        found = _plain_file(WEB, name)
    if found is None:
        return Response(status_code=404)
    return FileResponse(found, media_type=_TYPES.get(found.suffix))


@router.get("/privacy")
def privacy() -> Response:
    return FileResponse(WEB / "privacy.html", media_type="text/html")


def _plain_file(folder: Path, name: str) -> Path | None:
    """Файл саме в цій теці (не в підтеці й не поза нею) або None."""
    if name in ("", ".", "..") or "/" in name or "\\" in name:
        return None
    candidate = folder / name
    return candidate if candidate.parent == folder and candidate.is_file() else None
