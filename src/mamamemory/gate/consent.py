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
Серії видалень — нижче (картка 28).

Питання про папку для внесеного (`live` = `m:{id матеріалу}`, картка 18а): docs/architecture.md — 3.2 (абзац
«Питання про папку для внесеного»: не гасне за 10 хвилин і від нової фрази, кнопки діють, доки `state=pending`),
4.5 п. 5, 4.8 п. 1, 3, 9.3 Є-21 і Є-22; docs/essence.md — E-50, E-51, E-52; docs/journeys/J-3-pokazaty-dokument.md
(кроки 10–11, S12–S14); «Ні має бути кнопкою… має бути ще можливість не додавати» [власник, 2026-12-04]; основа —
`confirm_case`, `decline_case`, `leave_without_case` у `src/mamamemory/cases/__init__.py` гілки
`backup/before-rewrite-2026-12-17`. «Так» → `apply.place`; кнопка «Ні», «Не треба» чи сказане «ні» під «У яку папку
покласти?» → без папки, «Гаразд, лишив без папки.»; сказане «ні» під «Створити папку «…»?» → «У яку папку
покласти?»; інша фраза йде моделі, питання лишається.

Пропозиція «Записати?» з додаванням (картка 26): «Ні» кнопкою чи словом відмови — «Добре, нічого не записую.»,
питання `declined` (J-5 S6, крок 3g, AC-7; architecture 4.8 п. 1); сіра пропозиція `expired` — з рядком «Не
записано.» (`questions.shown_text`; J-5 S3, AC-12; architecture 4.8 п. 4). Решта — як у картці 17.

«Так» на пропозицію з додаванням (картка 27): елемент питання в новому стані й елемент `text` з підсумком
(`apply.apply`); «так» на питання вже `done` нічого не пише й віддає той самий підсумок (`apply.answer`).

Кроки видалень і «виконано» (картка 26а): «Ні» на такий крок — «Добре, «X» лишаю.» (essence E-38; J-2 S8; architecture
4.4 п. 4, 4.8 п. 1), на крок змін — «Добре, нічого не змінюю.»; питання `declined`.

Серія кроків (картка 28): docs/architecture.md — 2.6 («Ні» пропускає один рядок, сказане «стоп» закінчує серію»),
3.2 (таблиця станів: рядок «кнопка «Ні» чи слово відмови» — «у серії видалень лише цей рядок пропущено й показано
наступний (`shown`); сказане «стоп» закінчує серію цілком»), 4.4 п. 4, 4.8 п. 1; docs/essence.md — E-38;
docs/journeys/J-2-zminyty-chy-vydalyty.md S6, S8, AC-24; «треба спитати, підтвердити видалення кожне, це точно»
[власник, 2026-11-15]. «Ні» на крок, за яким є ще крок, — крок `declined`, `cursor` + 1, питання знову `shown` з
`shown_at` = зараз, відповідь — «Добре, «…» лишаю.» і питання наступного кроку тим самим id; на останньому кроці —
питання `declined`, як раніше. Сказане точне «стоп» під живим кроком серії — питання `declined`, решта кроків не
чіпається, «Добре, нічого не змінюю.», примітка `NOTE_DECLINED`.

Крок і питання, які бачив екран (картка 36и): docs/architecture.md — 2.6 («лише на тому кроці й під тим питанням,
які бачив екран»), 2.11 («Запити»: `step`, `shown`), 3.2 (таблиця станів: рядок «натиск зі `step`, що не дорівнює
`cursor`, або слово … коли `shown` з тіла називає інше питання, інший крок чи невідомий»; абзац «Питання про папку
для внесеного»: відбиток), 4.4 п. 4, 4.8, 4.9 п. 1, 9.1 ризик 23; docs/essence.md — E-17, E-38, E-50, уроки 14, 26;
«підтвердити видалення кожне, це точно» [власник, 2026-11-15]. На розбіжність — ні запису, ні пропуску, ні
приміток: живе питання на нинішньому кроці тим самим id (`_stale`), після підсумку кроку `cursor` − 1, коли екран
бачив крок до нинішнього; `cursor` звіряється й у транзакції запису (`apply.apply`) і пропуску (`_skip`) — `Moved`.
Без `step` і `shown` — як досі.
"""

import dataclasses
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from mamamemory.base import texts
from mamamemory.folders import notes
from mamamemory.gate import apply
from mamamemory.gate.questions import (
    CREATE,
    DECLINED,
    DONE,
    ENDED,
    MATERIAL,
    NO,
    NOTE_DECLINED,
    NOTE_MATERIAL,
    NOTE_NOT_YES,
    NOTE_PRESSED,
    NOTE_SAID_YES,
    PENDING,
    QUESTIONS,
    REPLACED,
    SHOWN,
    SKIP,
    TALKS,
    WHICH,
    WRITING,
    YES,
    Moved,
    close_talk,
    effective,
    end,
    item,
    kept,
    live_item,
    material,
    material_item,
    material_step,
    material_text,
    proposal,
    remind,
    settle,
)
from mamamemory.store.account import Account

STOP = "стоп"
"""Сказане «стоп» під кроком серії закінчує серію цілком (architecture 2.6, 3.2, 4.4 п. 4); це слово стоїть і в
`texts.REFUSAL_WORDS`, тож поза серією воно — звичайна відмова."""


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
    if not isinstance(live, str) or not live or live.startswith(MATERIAL):
        return None
    return live


def live_material(account: Account, talk: str) -> str | None:
    """Id матеріалу, чиє питання про папку — живе питання розмови (`talks/{talk}.live` = `m:{id}`), якщо є."""
    live = (account.get(f"{TALKS}/{talk}") or {}).get("live")
    if not isinstance(live, str) or not live.startswith(MATERIAL) or len(live) == len(MATERIAL):
        return None
    return live[len(MATERIAL) :]


def said(
    account: Account, talk: str, text: str, turn: str, shown: Mapping[str, Any] | None = None
) -> dict[str, Any] | None:
    """Фраза `text` перед моделлю. Під живим питанням (`shown`, не старше 10 хвилин): слово згоди — як натиск
    `yes`, слово відмови — як `no`, перепитування — те саме питання ще раз з `shown_at` = зараз; тоді відповідь
    ходу `{items, live}`, моделі не кличуть. Будь-яка інша фраза — питання `replaced`, нічого не записано, None:
    фраза йде моделі. Немає живого питання — None. Живе питання про папку для внесеного (`m:…`) приймає ті самі
    слова (`_on_material`), а іншої фрази не гасить — вона йде моделі.

    `shown` — останнє живе питання на екрані `{question, step}` (картка 36и; None — тіло без нього, як досі): фраза —
    слово, а `question` — не живе питання розмови чи `step` не ціле — лише живе питання ще раз (`_repeat`, для `m:…`
    — `repeat`), нічого не записано й не пропущено; інакше — як натиск зі `step` (`press`)."""
    material_id = live_material(account, talk)
    if material_id is not None:
        kind = word(text)
        if kind is None:
            return None
        step = None
        if shown is not None:
            step = _whole(shown.get("step"))
            if shown.get("question") != MATERIAL + material_id or step is None:
                return _on_material(account, talk, turn, material_id, "repeat", NOTE_SAID_YES, said=True)
        return _on_material(account, talk, turn, material_id, kind, NOTE_SAID_YES, said=True, step=step)
    question_id = live_question(account, talk)
    if question_id is None:
        return None
    question = settle(account, question_id)
    if question is None or question.get("talk") != talk or effective(question, _now()) != SHOWN:
        return None
    kind = word(text)
    step = None
    if shown is not None and kind is not None:
        step = _whole(shown.get("step"))
        if shown.get("question") != question_id or step is None:
            return _repeat(account, talk, question_id)
        if step != _cursor(question):
            return _stale(account, talk, question_id, step)
    if normal(text) == STOP and len(question.get("steps") or []) > 1:
        return _stop(account, talk, turn, question_id, question)
    try:
        if kind == YES["id"]:
            return _answer(account, talk, _written(turn, *apply.apply(account, question_id, NOTE_SAID_YES, step)))
        if kind == NO["id"]:
            return _decline(account, talk, turn, question_id, question, step)
    except Moved:
        return _stale(account, talk, question_id, step)
    if kind == "repeat":
        return _repeat(account, talk, question_id)
    end(account, question_id, REPLACED, NOTE_NOT_YES)
    return None


def press(
    account: Account, talk: str, item_id: str, action: str, turn: str, step: int | None = None
) -> dict[str, Any]:
    """Натиск `action` (`yes` чи `no`) на питання `item_id` розмови `talk` → відповідь ходу `{items, live}`.
    «Так» на питання в стані `shown` пише (`apply`); «Ні» на нього — `declined`, «Добре, нічого не змінюю.»; на
    вже `writing` чи `done` — той самий підсумок без запису; на `declined`, `replaced`, `expired` — «Питання вже
    не діє.». Питання, старше 10 хвилин, спершу стає `expired`. Питання `m:{id матеріалу}` приймає ще й `skip`
    і не прив'язане до розмови: його показують і при відкритті нової (`_on_material`).

    `step` — крок намальованого питання (картка 36и; None — тіло без нього, як досі): під `shown` чи мертвим
    `writing` він не дорівнює `cursor` (і в транзакції запису чи пропуску — `Moved`) — нічого не записано й не
    пропущено, живе питання на нинішньому кроці (`_stale`); у `m:…` — відбиток тексту (`material_step`)."""
    if item_id.startswith(MATERIAL):
        if action not in (YES["id"], NO["id"], SKIP["id"]):
            raise NotYet(action)
        material_id = item_id[len(MATERIAL) :]
        return _on_material(account, talk, turn, material_id, action, NOTE_PRESSED, said=False, step=step)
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
        if step is not None and step != _cursor(question):
            return _stale(account, talk, item_id, step)
        try:
            if action == YES["id"]:
                return _answer(account, talk, _written(turn, *apply.apply(account, item_id, NOTE_PRESSED, step)))
            return _decline(account, talk, turn, item_id, question, step)
        except Moved:
            return _stale(account, talk, item_id, step)
    if action == YES["id"]:
        return _answer(account, talk, _written(turn, *apply.answer(account, question, item_id)))
    return _answer(account, talk, [apply.summary(question, item_id)])


def _on_material(
    account: Account,
    talk: str,
    turn: str,
    material_id: str,
    act: str,
    note: str,
    *,
    said: bool,
    step: int | None = None,
) -> dict[str, Any]:
    """Дія `act` (`yes`, `no`, `skip`, `repeat`) на питання про папку матеріалу `material_id`: «так» під
    «Створити папку «…»?» — `apply.place`, «Поклав у «…».»; «так» під «У яку папку покласти?» чи «повтори» — те
    саме питання; сказане «ні» під «Створити папку «…»?» — `asked=which` і «У яку папку покласти?» з «Не треба»;
    кнопка «Ні», «Не треба» чи сказане «ні» під «У яку папку покласти?» — `unplaced`, «Гаразд, лишив без
    папки.». Матеріал уже покладений — «так» дає той самий підсумок без запису; `unplaced`, `new` чи немає —
    «Питання вже не діє.». `step` — відбиток тексту, який бачив екран (картка 36и): матеріал `pending`, а відбиток
    інший — лише питання, яким воно є тепер; нічого не покладено, не знято й не перепитано, примітки немає."""
    question_id = MATERIAL + material_id
    found = material(account, material_id)
    if found is None or found.state != PENDING:
        shown = apply.place(account, talk, material_id, note) if found is not None and act == YES["id"] else None
        return _answer(account, talk, [_text(turn, shown or texts.NOT_VALID.text)])
    asked = material_item(found)
    if step is not None and step != material_step(found):
        return _answer(account, talk, [asked])
    if act == "repeat" or (act == YES["id"] and found.asked == WHICH):
        return _answer(account, talk, [asked])
    if act == YES["id"]:
        shown = apply.place(account, talk, material_id, note)
        done = item(question_id, DONE, material_text(found), [])
        return _answer(account, talk, [done, _text(turn, shown or texts.NOT_VALID.text)])
    if act == NO["id"] and said and found.asked == CREATE:
        if not notes.ask_which(account, material_id):
            return _answer(account, talk, [_text(turn, texts.NOT_VALID.text)])
        which = dataclasses.replace(found, asked=WHICH)
        remind(account, talk, NOTE_MATERIAL.format(text=texts.ASK_WHICH.text, material=material_id))
        return _answer(account, talk, [material_item(which)])
    if not notes.unplace(account, material_id):
        return _answer(account, talk, [_text(turn, texts.NOT_VALID.text)])
    close_talk(account, talk, question_id, NOTE_DECLINED)
    left = item(question_id, DECLINED, material_text(found), [])
    return _answer(account, talk, [left, _text(turn, texts.LEFT_UNPLACED.text)])


def _decline(
    account: Account, talk: str, turn: str, question_id: str, question: dict[str, Any], step: int | None = None
) -> dict[str, Any]:
    """`shown → declined`: живе питання знято, примітка `NOTE_DECLINED`, «Добре, нічого не змінюю.»; на
    пропозицію з додаванням — «Добре, нічого не записую.» (J-5 S6, картка 26); на крок видалення чи «виконано» —
    «Добре, «X» лишаю.» (J-2 S8, картка 26а). За кроком є ще крок — лише цей крок пропущено (`_skip`, картка 28).
    `step` — крок, який бачив екран (картка 36и): у транзакції `_skip` інший `cursor` — `Moved`, нічого не змінено."""
    said = _declined_text(question)
    skipped = _skip(account, question_id, step)
    if skipped is not None:
        return _answer(account, talk, [live_item(question_id, skipped, said)])
    if end(account, question_id, DECLINED, NOTE_DECLINED):
        done = {**question, "state": DECLINED}
        return _answer(account, talk, [apply.summary(done, question_id), _text(turn, said)])
    current = account.get(f"{QUESTIONS}/{question_id}") or question
    if current.get("state") in (WRITING, DONE):
        return _answer(account, talk, [apply.summary(current, question_id)])
    return _answer(account, talk, [apply.summary(current, question_id), _text(turn, texts.NOT_VALID.text)])


def _declined_text(question: dict[str, Any]) -> str:
    """Що мама чує на «Ні» поточного кроку: «Добре, «X» лишаю.» на видалення чи «виконано», «Добре, нічого не
    записую.» на пропозицію з додаванням, інакше «Добре, нічого не змінюю.» (картки 26, 26а)."""
    name = kept(question)
    if name is not None:
        return texts.KEPT.text.format(title=name)
    return texts.DECLINED_WRITE.text if proposal(question) else texts.DECLINED.text


def _skip(account: Account, question_id: str, step: int | None = None) -> dict[str, Any] | None:
    """«Ні» на крок, за яким є ще крок (3.2: «у серії видалень лише цей рядок пропущено й показано наступний»): у
    транзакції крок `declined`, `cursor` + 1, наступний крок і питання `shown`, `shown_at` = зараз (10 хвилин
    наново). None — питання вже не `shown` чи крок останній, нічого не змінено. `step` не None і не `cursor` у
    транзакції — `Moved`, нічого не змінено (картка 36и)."""
    now = _now()
    moved: list[bool] = []

    def move(current: dict[str, Any] | None) -> dict[str, Any] | None:
        moved.clear()
        if current is None or effective(current, now) != SHOWN:
            return None
        steps = [dict(one) for one in current.get("steps") or []]
        cursor = int(current.get("cursor") or 0)
        if step is not None and step != cursor:
            moved.append(True)
            return None
        if not 0 <= cursor < len(steps) - 1:
            return None
        steps[cursor] = {**steps[cursor], "state": DECLINED}
        steps[cursor + 1] = {**steps[cursor + 1], "state": SHOWN}
        return {
            **current,
            "steps": steps,
            "cursor": cursor + 1,
            "state": SHOWN,
            "shown_at": now.isoformat(),
            "writing_at": None,
        }

    skipped = account.change(f"{QUESTIONS}/{question_id}", move)
    if moved:
        raise Moved(question_id)
    return skipped


def _stop(account: Account, talk: str, turn: str, question_id: str, question: dict[str, Any]) -> dict[str, Any]:
    """Сказане «стоп» під живим кроком серії (2.6, 4.4 п. 4): питання `declined`, решта кроків не чіпається, живе
    питання знято, примітка `NOTE_DECLINED`, «Добре, нічого не змінюю.»."""
    if end(account, question_id, DECLINED, NOTE_DECLINED):
        done = {**question, "state": DECLINED}
        return _answer(account, talk, [apply.summary(done, question_id), _text(turn, texts.DECLINED.text)])
    current = account.get(f"{QUESTIONS}/{question_id}") or question
    return _answer(account, talk, [apply.summary(current, question_id), _text(turn, texts.NOT_VALID.text)])


def _repeat(account: Account, talk: str, question_id: str, seen: int | None = None) -> dict[str, Any]:
    """«повтори», «що?», «зачекай» — те саме питання ще раз, `shown_at` = зараз (10 хвилин наново). `seen` — крок,
    який бачив екран (`_stale`, картка 36и): ціле й менше за `cursor` — спершу підсумок кроку `cursor` − 1, як у
    відповіді, що не дійшла: записаного — `apply.step_summary`, пропущеного — `_declined_text`."""
    now = _now()

    def again(current: dict[str, Any] | None) -> dict[str, Any] | None:
        if current is None or effective(current, now) != SHOWN:
            return None
        return {**current, "state": SHOWN, "shown_at": now.isoformat()}

    shown = account.change(f"{QUESTIONS}/{question_id}", again)
    if shown is None:
        current = account.get(f"{QUESTIONS}/{question_id}") or {}
        return _answer(account, talk, [apply.summary(current, question_id)])
    return _answer(account, talk, [live_item(question_id, shown, _before(account, shown, seen))])


def _stale(account: Account, talk: str, question_id: str, step: int | None) -> dict[str, Any]:
    """Натиск чи слово з кроком, якого вже немає (картка 36и; 3.2, 4.9 п. 1): нічого не записано й не пропущено,
    примітки немає — живе питання на нинішньому кроці тим самим id (`_repeat` з `seen`)."""
    return _repeat(account, talk, question_id, seen=step)


def _before(account: Account, question: dict[str, Any], seen: int | None) -> str | None:
    """Підсумок кроку `cursor` − 1 (картка 36и), коли екран бачив крок до нинішнього (`seen` ціле й менше за
    `cursor`): записаного (`done`) — `apply.step_summary`, пропущеного (`declined`) — `_declined_text`; інакше
    None."""
    cursor = _cursor(question)
    steps = question.get("steps") or []
    seen = _whole(seen)
    if seen is None or seen >= cursor or not 0 < cursor <= len(steps):
        return None
    previous = steps[cursor - 1]
    if previous.get("state") == DONE:
        return apply.step_summary(account, question, cursor - 1)
    if previous.get("state") == DECLINED:
        return _declined_text({**question, "cursor": cursor - 1})
    return None


def _cursor(question: Mapping[str, Any]) -> int:
    return int(question.get("cursor") or 0)


def _whole(value: Any) -> int | None:
    """Крок з тіла (картка 36и): ціле ≥ 0, не bool; інакше None."""
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def _answer(account: Account, talk: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    live = (account.get(f"{TALKS}/{talk}") or {}).get("live")
    return {"items": items, "live": live}


def _written(turn: str, shown: dict[str, Any], text: str | None) -> list[dict[str, Any]]:
    """Відповідь на «так»: елемент питання в новому стані і, якщо є, елемент `text` з підсумком (картка 27)."""
    return [shown] if text is None else [shown, _text(turn, text)]


def _text(turn: str, text: str) -> dict[str, Any]:
    """Відповідь рядком коду (`texts.py`) — елемент `text` з id ходу."""
    return {"id": turn, "kind": "text", "state": "live", "text": text, "actions": [], "speech": text}


def _now() -> datetime:
    return datetime.now(UTC)
