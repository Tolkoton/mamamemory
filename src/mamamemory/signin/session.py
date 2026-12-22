"""Cookie сесії `mm_session` і входу `mm_login` у нинішній формі, вихід, що гасить усі раніше видані сесії.

Джерело: docs/architecture.md — 2.3 «Вхід — `signin`», 3.1 (рядок `private/sign_out` і абзац «Cookie — у нинішній
формі»), 3.4, 4.1 (крок 2), «Спільні домовленості» («Налаштування», «Час»), 9.2 П14 і П18; docs/essence.md — E-02,
E-04, E-05, уроки 32, 33; docs/journeys/J-4-uviity-i-vyity.md (S6, відхилення 1a); основа — `access.py` гілки
`backup/before-rewrite-2026-12-17`: `verify_session_cookie`, `session_cookie_value`, `renewed_session_cookie`,
`record_sign_out`, `signed_out_since`, `login_cookie_value`, `read_login_cookie`, `login_cookie_again`.

Форма та сама, що в живій ревізії, — щоб мама не входила знову: `itsdangerous.URLSafeSerializer(SESSION_KEY)`,
salt `session` над `{sub, email, iat}` і salt `login` над `{state, verifier, iat, again?}`; `iat` і
`private/sign_out.at` — цілі числа epoch-секунд. Ключ — `SESSION_KEY` байт у байт, без `strip`.

Не робить: читання чи запису cookie в HTTP, запитів до Google; нових полів ні в cookie, ні в `private/*` (3.4).
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from itsdangerous import BadData, URLSafeSerializer

from mamamemory.base import config
from mamamemory.store.account import Account

SESSION_COOKIE = "mm_session"
LOGIN_COOKIE = "mm_login"
SESSION_SALT = "session"
LOGIN_SALT = "login"
SIGN_OUT_PATH = "private/sign_out"
RENEW_AFTER_S = 86400
"""Cookie сесії, старшу за добу, видається наново (4.1, крок 2)."""

SIGNATURE = "signature"
AGE = "age"
SIGNED_OUT = "signed_out"


@dataclass(frozen=True)
class SessionClaims:
    sub: str
    email: str
    iat: int


@dataclass(frozen=True)
class LoginClaims:
    state: str
    verifier: str
    iat: int
    again: bool

    def too_old(self, now: datetime) -> bool:
        """Вхід тривав довше за `LOGIN_MAX_AGE_S`."""
        return _epoch(now) - self.iat > config.load().login_max_age_s


def issue_session(sub: str, email: str, now: datetime) -> str:
    """Значення `mm_session` для акаунта `sub`."""
    return _dump({"sub": sub, "email": email, "iat": _epoch(now)}, SESSION_SALT)


def check_session(cookie: str | None, now: datetime) -> SessionClaims | str:
    """Підпис і форма (інакше `"signature"`) → вік не більший за `SESSION_MAX_AGE_S` (інакше `"age"`) → `iat`
    пізніший за `private/sign_out.at` акаунта (інакше `"signed_out"`). Збій читання бази йде вгору."""
    payload = _load(cookie, SESSION_SALT)
    if payload is None:
        return SIGNATURE
    try:
        claims = SessionClaims(sub=str(payload["sub"]), email=str(payload["email"]), iat=int(payload["iat"]))
        account = Account(claims.sub)
    except (KeyError, TypeError, ValueError):
        return SIGNATURE
    if _epoch(now) - claims.iat > config.load().session_max_age_s:
        return AGE
    if _signed_out_since(account, claims.iat):
        return SIGNED_OUT
    return claims


def renew_session(claims: SessionClaims, now: datetime) -> str | None:
    """Нове значення `mm_session` з тими самими `sub` і `email`, коли `iat` старший за `RENEW_AFTER_S`; інакше None."""
    if _epoch(now) - claims.iat <= RENEW_AFTER_S:
        return None
    return issue_session(claims.sub, claims.email, now)


def sign_out(account: Account, now: datetime) -> None:
    """Час виходу акаунта: кожна раніше видана cookie сесії (з `iat` не пізніше за нього) більше не діє."""
    account.set(SIGN_OUT_PATH, {"at": _epoch(now)})


def issue_login(state: str, verifier: str, now: datetime, again: bool) -> str:
    """Значення `mm_login`; `again` — вхід після виходу просить вибір акаунта."""
    payload: dict[str, Any] = {"state": state, "verifier": verifier, "iat": _epoch(now)}
    if again:
        payload["again"] = True
    return _dump(payload, LOGIN_SALT)


def read_login(cookie: str | None) -> LoginClaims | None:
    """`mm_login` за підписом і формою, без перевірки віку (вік — `LoginClaims.too_old`); немає чи не читається — None."""
    payload = _load(cookie, LOGIN_SALT)
    if payload is None:
        return None
    try:
        return LoginClaims(
            state=str(payload["state"]),
            verifier=str(payload["verifier"]),
            iat=int(payload["iat"]),
            again=payload.get("again") is True,
        )
    except (KeyError, TypeError, ValueError):
        return None


def _signed_out_since(account: Account, iat: int) -> bool:
    """Чи був вихід не раніше за `iat`; документа немає чи `at` не число — виходу не було."""
    document = account.get(SIGN_OUT_PATH) or {}
    at = document.get("at")
    return isinstance(at, int | float) and not isinstance(at, bool) and iat <= at


def _serializer(salt: str) -> URLSafeSerializer:
    return URLSafeSerializer(config.secret("SESSION_KEY"), salt=salt)


def _dump(payload: dict[str, Any], salt: str) -> str:
    value: str = _serializer(salt).dumps(payload)
    return value


def _load(cookie: str | None, salt: str) -> dict[str, Any] | None:
    serializer = _serializer(salt)
    if not cookie:
        return None
    try:
        payload = serializer.loads(cookie)
    except (BadData, UnicodeError):
        return None
    return payload if isinstance(payload, dict) else None


def _epoch(now: datetime) -> int:
    return int(now.timestamp())
