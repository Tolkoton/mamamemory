"""Вхід через Google: адреса входу з PKCE S256, обмін коду прямим запитом, перевірка виданих scopes і ID token,
токени в `private/google` у нинішній формі; `google_session` для інших модулів з оновленням доступу.

Джерело: docs/architecture.md — 2.3 «Вхід — `signin`», 3.1 (рядок `private/google`), 4.1 (крок 4), 4.9 (пункт 3),
«Спільні домовленості» («Налаштування», «Збій для мами»); docs/essence.md — E-02, E-03, E-06, уроки 30, 32;
основа — `GoogleAuth.authorization_url`, `exchange`, `refresh` у `src/mamamemory/integrations/google_auth.py`
і `tokens_document`, `google_credentials` у `src/mamamemory/access.py` гілки `backup/before-rewrite-2026-12-17`.

Клієнт входу — нинішній «Mama memory» (`OAUTH_CLIENT_ID`), другого немає [власник, 2026-12-19]. Токена в Google
не відкликає ніщо. Не робить: cookie (це `session.py`), сторінок (`pages.py`), викликів Calendar і Tasks.
"""

import base64
import functools
import hashlib
import secrets
import urllib.parse
from datetime import UTC, datetime
from typing import Any

import requests
from google.api_core import exceptions as api_exceptions
from google.auth import exceptions as auth_exceptions
from google.auth.transport.requests import AuthorizedSession, Request
from google.oauth2 import id_token as google_id_token
from google.oauth2.credentials import Credentials

from mamamemory.base import config, errors
from mamamemory.store.account import Account

AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
TOKEN_URI = "https://oauth2.googleapis.com/token"
CALLBACK = "/auth/callback"
GOOGLE_PATH = "private/google"
"""Токени Google людини (3.1)."""
_AUTH = "https://www.googleapis.com/auth/"
SCOPES: tuple[str, ...] = (
    "openid",
    _AUTH + "userinfo.email",
    _AUTH + "calendar.events",
    _AUTH + "calendar.readonly",
    _AUTH + "tasks",
)
"""Ті самі п'ять scopes, що в живій ревізії (3.1): `calendar.readonly` — лише пояс календаря."""
INVALID_GRANT = "invalid_grant"


class GoogleRefused(Exception):
    """Google відмовив обміну коду; `error` — його код (`invalid_grant`…), без опису й токенів."""

    def __init__(self, error: str) -> None:
        super().__init__(error)
        self.error = error


class MissingScopes(Exception):
    """Не обидві галочки: у виданих scopes бракує названих."""

    def __init__(self, missing: frozenset[str]) -> None:
        super().__init__(" ".join(sorted(missing)))
        self.missing = missing


def login_url(again: bool) -> tuple[str, str, str]:
    """(адреса входу Google, `state`, `code_verifier`); `again` — після виходу Google дає вибрати акаунт."""
    settings = config.load()
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=")
    query = {
        "response_type": "code",
        "client_id": settings.oauth_client_id,
        "redirect_uri": settings.base_url + CALLBACK,
        "scope": " ".join(SCOPES),
        "state": state,
        "code_challenge": challenge.decode("ascii"),
        "code_challenge_method": "S256",
        "access_type": "offline",
        "prompt": "select_account consent" if again else "consent",
    }
    return f"{AUTH_URI}?{urllib.parse.urlencode(query, quote_via=urllib.parse.quote)}", state, verifier


class LoginFailed(Exception):
    """Інший збій повернення (мережа, ID token, відповідь без поля, база); `kind` — вид збою, без змісту."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


def finish_login(code: str, verifier: str) -> tuple[str, str]:
    """Обмінює код, перевіряє видані scopes і ID token, кладе токени в `private/google`; повертає (sub, email).
    Відмова Google — `GoogleRefused`; не обидві галочки — `MissingScopes`; інший збій — `LoginFailed`."""
    try:
        return _finish_login(code, verifier)
    except (
        requests.RequestException,
        auth_exceptions.GoogleAuthError,
        api_exceptions.GoogleAPICallError,
        KeyError,
        ValueError,
    ) as error:
        raise LoginFailed(type(error).__name__) from error


def _finish_login(code: str, verifier: str) -> tuple[str, str]:
    settings = config.load()
    response = requests.post(
        TOKEN_URI,
        data={
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": verifier,
            "client_id": settings.oauth_client_id,
            "client_secret": config.secret("OAUTH_CLIENT_SECRET"),
            "redirect_uri": settings.base_url + CALLBACK,
        },
        timeout=settings.call_timeout_s,
    )
    token = _json(response)
    if response.status_code != 200 or "error" in token:
        raise GoogleRefused(str(token.get("error") or f"http_{response.status_code}"))
    scope = token.get("scope", "")
    granted = frozenset(scope.split() if isinstance(scope, str) else ())
    missing = frozenset(SCOPES) - granted
    if missing:
        raise MissingScopes(missing)
    id_token = str(token.get("id_token", ""))
    info = google_id_token.verify_oauth2_token(id_token, _request(), audience=settings.oauth_client_id)
    sub, email = str(info["sub"]), str(info["email"])
    Account(sub).set(
        GOOGLE_PATH,
        {
            "access_token": str(token["access_token"]),
            "refresh_token": str(token.get("refresh_token", "")),
            "id_token": id_token,
            "scopes": sorted(granted),
            "updated_at": datetime.now(UTC).isoformat(),
        },
    )
    return sub, email


def google_session(account: Account) -> AuthorizedSession:
    """Сесія Google акаунта з уже оновленим доступом. Токенів немає чи Google каже `invalid_grant` —
    `SignInAgain("")` (дію підставляє модуль, що кличе); інший збій оновлення — `GoogleFailed`."""
    stored = account.get(GOOGLE_PATH) or {}
    refresh_token = stored.get("refresh_token")
    if not isinstance(refresh_token, str) or not refresh_token:
        raise errors.SignInAgain("")
    settings = config.load()
    credentials = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri=TOKEN_URI,
        client_id=settings.oauth_client_id,
        client_secret=config.secret("OAUTH_CLIENT_SECRET"),
        scopes=list(SCOPES),
    )
    try:
        credentials.refresh(_request())
    except auth_exceptions.RefreshError as error:
        if _is_invalid_grant(error):
            raise errors.SignInAgain("") from error
        raise errors.GoogleFailed(type(error).__name__) from error
    except auth_exceptions.TransportError as error:
        raise errors.GoogleFailed(type(error).__name__) from error
    return AuthorizedSession(credentials)


def _request() -> Any:
    """Транспорт `google-auth` з дедлайном виклику `CALL_TIMEOUT_S`."""
    return functools.partial(Request(), timeout=config.load().call_timeout_s)


def _json(response: requests.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _is_invalid_grant(error: auth_exceptions.RefreshError) -> bool:
    details = error.args[1] if len(error.args) > 1 else None
    return isinstance(details, dict) and details.get("error") == INVALID_GRANT
