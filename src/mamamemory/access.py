"""Доступ: перевірка cookie сесії, дозволений акаунт, облікові дані Google. Без фреймворку.

Не робить: читання чи запису cookie в HTTP (це `http`).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from google.oauth2.credentials import Credentials
from itsdangerous import BadData, BadSignature, URLSafeSerializer

from mamamemory.errors import LoginExpired, NotSignedIn
from mamamemory.integrations.google_auth import GoogleAuth, Tokens
from mamamemory.integrations.store import Store


class LoginTooSlow(NotSignedIn):
    """Cookie входу чинне, але вхід тривав довше за `LOGIN_MAX_AGE_S` (sign-in-pages, J-4 S7)."""


SESSION_SALT = "session"
LOGIN_SALT = "login"
TOKENS_PATH = "private/google"
PROFILE_PATH = "settings/profile"
SIGN_OUT_PATH = "private/sign_out"
RENEW_AFTER_S = 86400  # [тех] cookie сесії оновлюється не частіше раз на добу (stay-signed-in)
LANGUAGES = ("uk",)
DEFAULT_LANGUAGE = "uk"


@dataclass(frozen=True)
class SessionClaims:
    sub: str
    email: str
    iat: int


@dataclass(frozen=True)
class Session:
    account_id: str
    google_credentials: Callable[[], Credentials]


def verify_session_cookie(
    cookie: str | None,
    now: datetime,
    *,
    key: str,
    max_age_s: int,
) -> SessionClaims:
    """Flow: підпис → вік. Будь-який акаунт Google (C10); ідентичність — `sub`."""
    payload = _load(cookie, key=key, salt=SESSION_SALT)
    claims = _session_claims(payload)
    if _age_s(claims.iat, now) > max_age_s:
        raise LoginExpired("session is older than allowed")
    return claims


def session_cookie_value(sub: str, email: str, now: datetime, *, key: str) -> str:
    return _dump({"sub": sub, "email": email, "iat": _epoch(now)}, key=key, salt=SESSION_SALT)


def renewed_session_cookie(cookie: str | None, now: datetime, *, key: str, max_age_s: int) -> str | None:
    """Чинне cookie сесії, старше за `RENEW_AFTER_S`, — нове значення з тими самими `sub` і `email`, `iat` =
    зараз; молодше, нечинне чи прострочене — `None` (stay-signed-in)."""
    try:
        claims = verify_session_cookie(cookie, now, key=key, max_age_s=max_age_s)
    except (NotSignedIn, LoginExpired, BadData):
        return None
    if _age_s(claims.iat, now) <= RENEW_AFTER_S:
        return None
    return session_cookie_value(claims.sub, claims.email, now, key=key)


def record_sign_out(store: Store, account_id: str, now: datetime) -> None:
    """Час виходу акаунта (sign-out): cookie сесії з `iat` не пізніше за нього — відкликані."""
    store.set(account_id, SIGN_OUT_PATH, {"at": _epoch(now)})


def signed_out_since(store: Store, account_id: str, iat: int) -> bool:
    """Cookie з `iat` не пізніше за записаний вихід; документа немає чи `at` не число — `False`."""
    document = store.get(account_id, SIGN_OUT_PATH) or {}
    at = document.get("at")
    return isinstance(at, int | float) and not isinstance(at, bool) and iat <= at


def login_cookie_again(cookie: str | None, *, key: str) -> bool:
    """`mm_login` з чинним підписом і прапорцем «знову з вибором акаунта» (sign-out); інакше `False`."""
    try:
        payload = _load(cookie, key=key, salt=LOGIN_SALT)
    except (NotSignedIn, BadData):
        return False
    return payload.get("again") is True


def login_cookie_value(
    state: str, code_verifier: str, now: datetime, *, key: str, again: bool = False
) -> str:
    """Значення `mm_login` (salt `login`); `again` — вхід після виходу просить вибір акаунта (sign-out)."""
    payload: dict[str, Any] = {"state": state, "verifier": code_verifier, "iat": _epoch(now)}
    if again:
        payload["again"] = True
    return _dump(payload, key=key, salt=LOGIN_SALT)


def read_login_cookie(cookie: str | None, now: datetime, *, key: str, max_age_s: int) -> tuple[str, str]:
    """(state, code_verifier) з `mm_login`; відсутнє чи не читається — `NotSignedIn`, старше за `max_age_s` —
    `LoginTooSlow` (sign-in-pages)."""
    payload = _load(cookie, key=key, salt=LOGIN_SALT)
    try:
        state, verifier, iat = str(payload["state"]), str(payload["verifier"]), int(payload["iat"])
    except (KeyError, TypeError, ValueError) as exc:
        raise NotSignedIn("malformed login cookie") from exc
    if _age_s(iat, now) > max_age_s:
        raise LoginTooSlow("login cookie older than allowed")
    return state, verifier


def login_cookie_state(cookie: str | None, *, key: str) -> str | None:
    """`state` з `mm_login` без перевірки віку; не читається — `None` (чия це спроба входу, sign-in-pages)."""
    try:
        return str(_load(cookie, key=key, salt=LOGIN_SALT)["state"])
    except (NotSignedIn, KeyError):
        return None


def google_credentials(store: Store, google: GoogleAuth, account_id: str) -> Credentials:
    """Свіжі облікові дані Google акаунта; немає токенів чи Google їх не оновлює — LoginExpired."""
    stored = store.get(account_id, TOKENS_PATH)
    if stored is None:
        raise LoginExpired("no Google tokens for the account")
    return google.refresh(tokens_from_document(stored))


def tokens_document(tokens: Tokens, now: datetime) -> dict[str, Any]:
    return {
        "access_token": tokens.access_token,
        "refresh_token": tokens.refresh_token,
        "id_token": tokens.id_token,
        "scopes": sorted(tokens.scopes),
        "updated_at": now.isoformat(),
    }


def tokens_from_document(document: dict[str, Any]) -> Tokens:
    return Tokens(
        access_token=str(document.get("access_token", "")),
        refresh_token=str(document["refresh_token"]),
        id_token=str(document.get("id_token", "")),
        scopes=frozenset(document.get("scopes", [])),
    )


def _session_claims(payload: dict[str, Any]) -> SessionClaims:
    try:
        return SessionClaims(sub=str(payload["sub"]), email=str(payload["email"]), iat=int(payload["iat"]))
    except (KeyError, TypeError, ValueError) as exc:
        raise NotSignedIn("malformed session cookie") from exc


def _dump(payload: dict[str, Any], *, key: str, salt: str) -> str:
    value: str = URLSafeSerializer(key, salt=salt).dumps(payload)
    return value


def _load(cookie: str | None, *, key: str, salt: str) -> dict[str, Any]:
    if not cookie:
        raise NotSignedIn("no cookie")
    try:
        payload = URLSafeSerializer(key, salt=salt).loads(cookie)
    except BadSignature as exc:
        raise NotSignedIn("bad signature") from exc
    if not isinstance(payload, dict):
        raise NotSignedIn("malformed cookie")
    return payload


def _epoch(now: datetime) -> int:
    return int(now.timestamp())


def _age_s(iat: int, now: datetime) -> int:
    return _epoch(now) - iat


def language(session: Session, store: Store) -> str:
    """Мова розмови акаунта (F5 S1): `settings/profile.language` з `LANGUAGES`, інакше `DEFAULT_LANGUAGE`;
    помилка читання — теж `DEFAULT_LANGUAGE` (розпізнавання не падає через налаштування)."""
    try:
        profile = store.get(session.account_id, PROFILE_PATH)
    except Exception:
        return DEFAULT_LANGUAGE
    chosen = profile.get("language") if profile else None
    return chosen if chosen in LANGUAGES else DEFAULT_LANGUAGE
