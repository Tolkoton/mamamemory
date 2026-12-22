"""Один конструктор питання Згоди: документ `questions/{id}`, живе питання розмови й елемент `question` ходу.

Джерело: docs/architecture.md — 2.6 «Згода» (кожне питання має «Так» і «Ні» — без виходу питання не будується),
«Спільні домовленості» («Хід і відповідь»: «Питання будує один конструктор у Згоді, і без дії «Ні» він не
працює»; «Час»: `expire_at` — Firestore Timestamp), 3.2 (`questions/{id}`, `talks/{talk}.live`, таблиця станів:
рядок «показала»), абзац під таблицею slice 3; docs/essence.md — E-17, E-20; «Ні має бути кнопкою»
[власник, 2026-12-04]. Дієслово «Записую…» — з картки 16 (кнопка стає реплікою з дієсловом — 2.12, урок 23).

Стани й кінці питання (картка 17): docs/architecture.md — 3.2 (уся таблиця станів; `talks/{talk}.live`, `notes`),
2.6 («10 хвилин від показу рахує сервер»; «чим би питання не скінчилось, лишає моделі примітку»), 4.8, 4.9 п. 1–2;
docs/essence.md — E-18, E-19, уроки 14–16; «якщо 10 хвилин не відповідає, то теж скасувати автоматично»
[власник, 2026-11-23]. Тексти приміток — сталі `NOTE_NOT_YES`, `NOTE_DECLINED`, `NOTE_SAID_YES`, `NOTE_PRESSED` у
`src/mamamemory/lead.py` гілки `backup/before-rewrite-2026-12-17` дослівно, лише «план» → «питання».

Не робить: нічого не пише в папки й Google; згоди не приймає (це `consent.py`) і не записує (це `apply.py`).
"""

import secrets
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from mamamemory.base import config, texts
from mamamemory.store.account import Account

QUESTIONS = "questions"
TALKS = "talks"
"""Та сама колекція розмов, що `talk.turn.TALKS` (Згода не імпортує Розмову — напрям залежностей)."""

SHOWN = "shown"
WRITING = "writing"
DONE = "done"
DECLINED = "declined"
REPLACED = "replaced"
EXPIRED = "expired"
ENDED = (DECLINED, REPLACED, EXPIRED)
"""Питання скінчилось без запису: будь-яка дія на нього — «Питання вже не діє.»."""

LIFE = timedelta(minutes=10)
"""Питання `shown`, старше 10 хвилин від `shown_at`, — `expired` (3.2; [власник, 2026-11-23])."""
WRITING_DEAD_EXTRA_S = 5
"""`writing`, старше за `REQUEST_TIMEOUT_S` + 5 с, читається як `shown` (3.2; те саме число, що в
`talk.turn.DEAD_AFTER_EXTRA_S`)."""

NOTE_NOT_YES = "Застосунок: на питання «так» не сказано — нічого не записано; питання більше не чекає."
NOTE_DECLINED = "Застосунок: питання відхилено, нічого не записано; питання більше не чекає."
NOTE_SAID_YES = "Застосунок: людина сказала «так» на питання; виконано: {}"
NOTE_PRESSED = "Застосунок: людина натиснула «Так» під питанням; виконано: {}"

WRITING_VERB = "Записую…"
YES: dict[str, Any] = {"id": "yes", "label": texts.YES.text, "verb": WRITING_VERB}
NO: dict[str, Any] = {"id": "no", "label": texts.NO.text}
ACTIONS: tuple[dict[str, Any], ...] = (YES, NO)


class NoWayOut(ValueError):
    """Питання без дії «Ні» не будується (2.6)."""


def build(
    account: Account,
    talk: str,
    turn: str,
    steps: list[dict[str, Any]],
    actions: Sequence[dict[str, Any]] = ACTIONS,
) -> dict[str, Any]:
    """Пише `questions/{id}` (id — 32 hex) у стані `shown` і id у `talks/{talk}.live`; повертає елемент
    `question` у стані `live` з діями й текстом першого кроку. Без дії `no` — `NoWayOut`, нічого не написано.
    Одне живе питання на розмову: попереднє `shown` стає `replaced` (а старше 10 хвилин — `expired`)."""
    if not any(action.get("id") == NO["id"] for action in actions):
        raise NoWayOut("питання без дії «Ні»")
    if not steps:
        raise ValueError("питання без кроків")
    before = (account.get(f"{TALKS}/{talk}") or {}).get("live")
    if isinstance(before, str) and before and not before.startswith("m:") and settle(account, before) is not None:
        end(account, before, REPLACED, NOTE_NOT_YES)
    question_id = secrets.token_hex(16)
    now = datetime.now(UTC)
    account.set(
        f"{QUESTIONS}/{question_id}",
        {
            "talk": talk,
            "turn": turn,
            "steps": steps,
            "cursor": 0,
            "shown_at": now.isoformat(),
            "state": SHOWN,
            "writing_at": None,
            "expire_at": now + timedelta(days=config.TALK_KEEP_DAYS),
        },
    )

    def live(current: dict[str, Any] | None) -> dict[str, Any]:
        return {**(current or {}), "live": question_id}

    account.change(f"{TALKS}/{talk}", live)
    text = str(steps[0]["text"])
    return item(question_id, "live", text, [dict(action) for action in actions])


def item(question_id: str, state: str, text: str, actions: list[dict[str, Any]]) -> dict[str, Any]:
    """Елемент питання у відповіді ходу (форма «Хід і відповідь»)."""
    return {"id": question_id, "kind": "question", "state": state, "text": text, "actions": actions, "speech": text}


def step_text(question: dict[str, Any]) -> str:
    """Текст поточного кроку питання."""
    steps = question.get("steps") or []
    cursor = int(question.get("cursor") or 0)
    return str(steps[cursor].get("text") or "") if 0 <= cursor < len(steps) else ""


def effective(question: dict[str, Any], now: datetime) -> str:
    """Стан питання на `now` за таблицею 3.2: `writing`, старше за `REQUEST_TIMEOUT_S` + 5 с, читається як
    `shown`; `shown`, старше 10 хвилин від `shown_at`, — `expired`."""
    state = str(question.get("state") or "")
    if state == WRITING:
        dead_after = timedelta(seconds=config.load().request_timeout_s + WRITING_DEAD_EXTRA_S)
        writing_at = _moment(question.get("writing_at"))
        if writing_at is None or now - writing_at >= dead_after:
            state = SHOWN
    if state == SHOWN:
        shown_at = _moment(question.get("shown_at"))
        if shown_at is None or now - shown_at > LIFE:
            return EXPIRED
    return state


def minutes_since_shown(question: dict[str, Any], now: datetime) -> float | None:
    """Скільки хвилин минуло від `shown_at` питання."""
    shown_at = _moment(question.get("shown_at"))
    return None if shown_at is None else (now - shown_at).total_seconds() / 60


def settle(account: Account, question_id: str) -> dict[str, Any] | None:
    """Будь-яке звернення до питання: `shown` (чи мертве `writing`), старше 10 хвилин, стає `expired` —
    живе питання розмови знято, примітка `NOTE_NOT_YES`. Повертає документ питання (None — немає)."""
    path = f"{QUESTIONS}/{question_id}"
    now = datetime.now(UTC)
    moved: list[bool] = []

    def expire(current: dict[str, Any] | None) -> dict[str, Any] | None:
        moved.clear()
        if current is None or current.get("state") == EXPIRED or effective(current, now) != EXPIRED:
            return None
        moved.append(True)
        return {**current, "state": EXPIRED}

    expired = account.change(path, expire)
    if moved and expired is not None:
        close_talk(account, str(expired.get("talk") or ""), question_id, NOTE_NOT_YES)
        return expired
    return account.get(path)


def end(account: Account, question_id: str, state: str, note: str) -> bool:
    """Питання, що зараз `shown`, стає `state` (`declined` чи `replaced`) у транзакції: живе питання розмови
    знято, у `notes` — `note`. False — питання вже не `shown`, нічого не змінено."""
    now = datetime.now(UTC)
    moved: list[bool] = []

    def move(current: dict[str, Any] | None) -> dict[str, Any] | None:
        moved.clear()
        if current is None or effective(current, now) != SHOWN:
            return None
        moved.append(True)
        return {**current, "state": state}

    ended = account.change(f"{QUESTIONS}/{question_id}", move)
    if not moved or ended is None:
        return False
    close_talk(account, str(ended.get("talk") or ""), question_id, note)
    return True


def close_talk(account: Account, talk: str, question_id: str, note: str) -> None:
    """Кінець питання в розмові: `talks/{talk}.live` знято, лише якщо там досі це питання; `note` дописано в
    `talks/{talk}.notes` — модель дістане її на початку свого наступного ходу."""
    if not talk:
        return

    def close(current: dict[str, Any] | None) -> dict[str, Any]:
        current = dict(current or {})
        if current.get("live") == question_id:
            current["live"] = None
        current["notes"] = [*(current.get("notes") or []), note]
        return current

    account.change(f"{TALKS}/{talk}", close)


def _moment(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    try:
        moment = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)
