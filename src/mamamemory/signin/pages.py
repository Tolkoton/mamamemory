"""Сторінки входу: заголовок, текст і одна кнопка-посилання — на кожну невдачу входу і після виходу.

Джерело: docs/architecture.md — 2.3 «Вхід — `signin`», 4.1 (крок 4); docs/essence.md — E-03, E-05;
docs/journeys/J-4-uviity-i-vyity.md (S3, S4, S6, S7, S8; відхилення 2a–2c, 3a); основа — `sign_in_page`,
`SIGN_IN_PAGES`, `SIGN_IN_STATES` і `_signed_out` у `src/mamamemory/http/app.py` гілки
`backup/before-rewrite-2026-12-17`. Тексти й написи кнопок — `PAGE_*` з `base/texts.py`.

Без сесії й скриптів; не кешується (`HEADERS`). Не робить: HTTP-відповідей і cookie — це Сервер.
"""

import html
from pathlib import Path
from string import Template

from mamamemory.base import texts

TO_LOGIN = "/auth/login"
AGAIN_LOGIN = "/auth/login?again=1"
HEADERS = {"Cache-Control": "no-store"}

SCOPES = "scopes"
CANCELLED = "cancelled"
SLOW = "slow"
FAILED = "failed"
_REASONS: dict[str, tuple[texts.Page, str]] = {
    SCOPES: (texts.PAGE_SCOPES, "error"),
    CANCELLED: (texts.PAGE_CANCELLED, "empty"),
    SLOW: (texts.PAGE_SLOW, "error"),
    FAILED: (texts.PAGE_FAILED, "error"),
}
"""Причина невдачі → (сторінка, `data-state` — вид її стану з J-4)."""

_TEMPLATE = Path(__file__).resolve().parents[1] / "web" / "signin" / "page.html"


def failed_page(reason: str, again: bool) -> str:
    """Сторінка невдачі входу; кнопка — на вхід, а коли вхід почато після виходу (`again`) — з вибором акаунта."""
    page, state = _REASONS[reason]
    return _render(page, AGAIN_LOGIN if again else TO_LOGIN, state)


def signed_out_page() -> str:
    """Сторінка після виходу: «Увійти» веде на вибір акаунта, навіть коли він один (J-4 S6)."""
    return _render(texts.PAGE_SIGNED_OUT, AGAIN_LOGIN, "ideal")


def _render(page: texts.Page, href: str, state: str) -> str:
    return Template(_TEMPLATE.read_text(encoding="utf-8")).substitute(
        text=html.escape(page.text.text),
        button=html.escape(page.button.text),
        href=html.escape(href),
        state=html.escape(state),
    )
