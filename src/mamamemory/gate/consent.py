"""Що Згода визнає згодою, відмовою й перепитуванням: натиск «Так» чи «Ні» саме цього питання цієї розмови або
фраза, що цілком дорівнює слову згоди, відмови чи перепитування, під живим питанням цієї розмови. Будь-яка інша
фраза гасить питання (`replaced`) і йде моделі.

Джерело: docs/architecture.md — 2.6 «Згода» («згодою визнає лише натиск «Так» цього питання або фразу, що цілком
дорівнює слову згоди, під живим питанням цієї розмови; будь-яка інша фраза гасить питання й іде моделі»; 10
хвилин рахує сервер; примітка моделі), 2.7 (перед моделлю — чи фраза точне слово згоди чи відмови), «Спільні
домовленості» («Хід і відповідь», «Хто що каже мамі»), 3.2 (`talks/{talk}`: `live`, `notes`; уся таблиця станів),
4.5 «Де тримається згода», 4.8, 9.3 (Є-38); docs/essence.md — E-17, E-18, E-19, E-20; уроки 14–16;
docs/journeys/interference.md; «Нехай буде скасувати, і якщо 10 хвилин не відповідає, то теж скасувати
автоматично.» [власник, 2026-11-23]; «Ні має бути кнопкою» [власник, 2026-12-04]. Основа — `_on_plan` і `confirm`
у `src/mamamemory/lead.py`, `normal` у `src/mamamemory/matching.py` гілки `backup/before-rewrite-2026-12-17`.
Питання про папку для внесеного (`live` = `m:…`) і серії видалень — інші картки.
"""

import re
from datetime import UTC, datetime
from typing import Any

from mamamemory.base import texts
from mamamemory.gate import apply
from mamamemory.gate.questions import (
    ACTIONS,
    DECLINED,
    DONE,
    ENDED,
    NO,
    NOTE_DECLINED,
    NOTE_NOT_YES,
    NOTE_PRESSED,
    NOTE_SAID_YES,
    QUESTIONS,
    REPLACED,
    SHOWN,
    TALKS,
    WRITING,
    YES,
    effective,
    end,
    item,
    settle,
    step_text,
)
from mamamemory.store.account import Account


class NotHere(LookupError):
    """Такого питання в цій розмові немає."""


class NotYet(ValueError):
    """Дія, якої Згода не приймає (лише `yes` і `no`)."""


def normal(said: str) -> str:
    """Ціла фраза без регістру, пунктуації й зайвих пробілів: «Так, видали!» → «так видали» (старий `normal`)."""
    return " ".join(re.sub(r"[^\w\s'ʼ’]", " ", said.casefold()).split())


def word(said: str) -> str | None:
    """`yes`, `no` чи `repeat`, якщо фраза цілком дорівнює слову з `CONSENT_WORDS`, `REFUSAL_WORDS` чи
    `REPEAT_WORDS`; інакше None."""
    phrase = normal(said)
    if phrase in texts.CONSENT_WORDS.words:
        return str(YES["id"])
    if phrase in texts.REFUSAL_WORDS.words:
        return str(NO["id"])
    if phrase in texts.REPEAT_WORDS.words:
        return "repeat"
    return None


def live_question(account: Account, talk: str) -> str | None:
    """Id живого питання-документа розмови (`talks/{talk}.live`), якщо воно є."""
    live = (account.get(f"{TALKS}/{talk}") or {}).get("live")
    if not isinstance(live, str) or not live or live.startswith("m:"):
        return None
    return live


def said(account: Account, talk: str, text: str, turn: str) -> dict[str, Any] | None:
    """Фраза `text` перед моделлю. Під живим питанням (`shown`, не старше 10 хвилин): слово згоди — як натиск
    `yes`, слово відмови — як `no`, перепитування — те саме питання ще раз з `shown_at` = зараз; тоді відповідь
    ходу `{items, live}`, моделі не кличуть. Будь-яка інша фраза — питання `replaced`, нічого не записано, None:
    фраза йде моделі. Немає живого питання — None."""
    question_id = live_question(account, talk)
    if question_id is None:
        return None
    question = settle(account, question_id)
    if question is None or question.get("talk") != talk or effective(question, _now()) != SHOWN:
        return None
    kind = word(text)
    if kind == YES["id"]:
        return _answer(account, talk, [apply.apply(account, question_id, NOTE_SAID_YES)])
    if kind == NO["id"]:
        return _decline(account, talk, turn, question_id, question)
    if kind == "repeat":
        return _repeat(account, talk, question_id)
    end(account, question_id, REPLACED, NOTE_NOT_YES)
    return None


def press(account: Account, talk: str, item_id: str, action: str, turn: str) -> dict[str, Any]:
    """Натиск `action` (`yes` чи `no`) на питання `item_id` розмови `talk` → відповідь ходу `{items, live}`.
    «Так» на питання в стані `shown` пише (`apply`); «Ні» на нього — `declined`, «Добре, нічого не змінюю.»; на
    вже `writing` чи `done` — той самий підсумок без запису; на `declined`, `replaced`, `expired` — «Питання вже
    не діє.». Питання, старше 10 хвилин, спершу стає `expired`."""
    if action not in (YES["id"], NO["id"]):
        raise NotYet(action)
    question = account.get(f"{QUESTIONS}/{item_id}")
    if question is None or question.get("talk") != talk:
        raise NotHere(item_id)
    question = settle(account, item_id) or question
    state = str(question.get("state") or "")
    if state in ENDED:
        return _answer(account, talk, [apply.summary(question, item_id), _text(turn, texts.NOT_VALID.text)])
    if state == SHOWN or (state == WRITING and effective(question, _now()) == SHOWN):
        if action == YES["id"]:
            return _answer(account, talk, [apply.apply(account, item_id, NOTE_PRESSED)])
        return _decline(account, talk, turn, item_id, question)
    return _answer(account, talk, [apply.summary(question, item_id)])


def _decline(account: Account, talk: str, turn: str, question_id: str, question: dict[str, Any]) -> dict[str, Any]:
    """`shown → declined`: живе питання знято, примітка `NOTE_DECLINED`, «Добре, нічого не змінюю.»."""
    if end(account, question_id, DECLINED, NOTE_DECLINED):
        done = {**question, "state": DECLINED}
        return _answer(account, talk, [apply.summary(done, question_id), _text(turn, texts.DECLINED.text)])
    current = account.get(f"{QUESTIONS}/{question_id}") or question
    if current.get("state") in (WRITING, DONE):
        return _answer(account, talk, [apply.summary(current, question_id)])
    return _answer(account, talk, [apply.summary(current, question_id), _text(turn, texts.NOT_VALID.text)])


def _repeat(account: Account, talk: str, question_id: str) -> dict[str, Any]:
    """«повтори», «що?», «зачекай» — те саме питання ще раз, `shown_at` = зараз (10 хвилин наново)."""
    now = _now()

    def again(current: dict[str, Any] | None) -> dict[str, Any] | None:
        if current is None or effective(current, now) != SHOWN:
            return None
        return {**current, "state": SHOWN, "shown_at": now.isoformat()}

    shown = account.change(f"{QUESTIONS}/{question_id}", again)
    if shown is None:
        current = account.get(f"{QUESTIONS}/{question_id}") or {}
        return _answer(account, talk, [apply.summary(current, question_id)])
    return _answer(account, talk, [item(question_id, "live", step_text(shown), [dict(a) for a in ACTIONS])])


def _answer(account: Account, talk: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    live = (account.get(f"{TALKS}/{talk}") or {}).get("live")
    return {"items": items, "live": live}


def _text(turn: str, text: str) -> dict[str, Any]:
    """Відповідь рядком коду (`texts.py`) — елемент `text` з id ходу."""
    return {"id": turn, "kind": "text", "state": "live", "text": text, "actions": [], "speech": text}


def _now() -> datetime:
    return datetime.now(UTC)
