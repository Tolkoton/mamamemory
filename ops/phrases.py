"""Прогін справжніх розмов (картка 14а): фрази однієї розмови набору `evals/local/real/conversations.jsonl` (поза
git) ідуть строго по одній у нову розмову акаунта власника в dev-базі тією самою функцією ходу `say`, що й
`mm say`; друкуються лише числа, назви інструментів і види — ні тексту фраз і відповідей, ні назв папок, подій і
задач, ні повідомлень винятків.

Джерело: docs/architecture.md — «Спільні домовленості» («Справжні фрази», «Межа запуску», «Журнал»), 2.13 «Пульт»
(«Від чийого імені», «Запобіжник міток»), 3.2, 6.3; docs/essence.md — уроки 2 (строго по одній фразі) і 8; форма
набору — `DATASET`, `load`, `parse`, `_turn` у `src/mamamemory/real_eval.py` гілки `backup/before-rewrite-2026-12-17`.

З фраз береться лише `text` за порядком: годинник справжній, нічого не засівається, натисків немає. Фраза, що
цілком є словом згоди, під живим питанням не шлеться («згода пропущена»), кнопок «Так» прогін не натискає — мамине
«так» не записує її справи в календар власника; рахуються рядки, що записалися б. Прибирання — тим самим запуском,
хоч би яким він вийшов: розмова з її ходами й усі документи `cases`, `materials`, `work`, `questions`, що з'явились
за прогін; перед `questions` — записане в Google за `result` їхніх рядків (має бути нуль).

У рядку фрази з живим питанням і текстом моделі (елемент `text` з id ходу) — лише числа `shared_words`: скільки
слів тексту моделі, скільки з них є в питанні і скільки з цих — не слова застосунку (architecture «Вивід `mm`»,
картка 36ї); самих слів не друкує.
"""

import contextlib
import functools
import io
import json
import re
import signal
import statistics
import sys
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from types import FrameType
from typing import Any

from mamamemory.api import app
from mamamemory.base import config, errors, texts
from mamamemory.gate import consent, questions
from mamamemory.plans import write
from mamamemory.store.account import CASES, MATERIALS, WORK, Account, firestore_client
from mamamemory.talk import loop
from ops import probes

DATASET = Path(__file__).resolve().parent.parent / "evals" / "local" / "real" / "conversations.jsonl"
"""Набір справжніх розмов (поза git): рядок — розмова (як `DATASET` старого `real_eval.py`)."""
COLLECTIONS = (CASES, MATERIALS, WORK, questions.QUESTIONS)
"""Колекції акаунта, нові документи яких прогін прибирає (п. 5 картки)."""
EVENT_RESULT_OPS = (questions.CALENDAR_ADD, questions.TASK_TO_EVENT)
TASK_RESULT_OPS = (questions.TASK_ADD, questions.LIST_TASK_ADD)
"""Задачі за `result`: у списку задач — голий id, у списку за назвою — посилання (картка 36б; `delete_task` бере
обидва)."""


class BadDataset(ValueError):
    """Рядок набору не тієї форми; повідомлення — лише номер рядка й назва поля, без змісту."""


def load(path: Path = DATASET) -> list[list[str]]:
    """Розмови набору в порядку непорожніх рядків: у кожної — лише `text` її фраз за порядком. Форма — як у `load`,
    `parse`, `_turn` старого `real_eval.py` (розмова з `id`, `who`, непорожніми `turns`; фраза з непорожнім
    `text`); інших полів не перевіряє й не вживає — у наборі є й поля, яких стара форма не знала. Кривий рядок —
    `BadDataset` з номером рядка, без змісту."""
    found: list[list[str]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            raise BadDataset(f"рядок {number}: не JSON") from None
        found.append(_parse(row, number))
    return found


def _parse(row: Any, number: int) -> list[str]:
    if not isinstance(row, dict) or not {"id", "who", "turns"} <= set(row):
        raise BadDataset(f"рядок {number}: розмова — об'єкт з id, who, turns")
    turns = row["turns"]
    if not isinstance(turns, list) or not turns:
        raise BadDataset(f"рядок {number}: turns — непорожній список")
    texts: list[str] = []
    for index, one in enumerate(turns, start=1):
        if not isinstance(one, dict):
            raise BadDataset(f"рядок {number}, фраза {index}: фраза — об'єкт")
        text = one.get("text")
        if not isinstance(text, str) or not text.strip():
            raise BadDataset(f"рядок {number}, фраза {index}: `text` — непорожній рядок")
        texts.append(text)
    return texts


@dataclass
class Tally:
    phrases: int = 0
    questions: int = 0
    skipped: int = 0
    rows: int = 0
    new_lists: int = 0
    failures: int = 0
    seconds: list[float] = field(default_factory=list)


def _would_write(account: Account, talk: str, live: str | None, live_material: str | None) -> int:
    """Скільки рядків записалося б «так» під живим питанням: рядки поточного кроку без `result`; питання про папку
    для внесеного — один рядок."""
    if live_material is not None:
        return 1
    question = account.get(f"{questions.QUESTIONS}/{live}") or {}
    steps = question.get("steps") or []
    cursor = int(question.get("cursor") or 0)
    ops = (steps[cursor].get("ops") or []) if 0 <= cursor < len(steps) else []
    return sum(1 for op in ops if op.get("result") is None)


def _new_list(account: Account, live: str) -> bool:
    """Живе питання пропонує «Новий список»: у поточному кроці є рядок `list_task_add` (картка 36б) чи `list_add`
    (порожній список, картка 36д; architecture 2.6, 3.2) без id списку."""
    question = account.get(f"{questions.QUESTIONS}/{live}") or {}
    steps = question.get("steps") or []
    cursor = int(question.get("cursor") or 0)
    ops = (steps[cursor].get("ops") or []) if 0 <= cursor < len(steps) else []
    new_ops = (questions.LIST_TASK_ADD, questions.LIST_ADD)
    return any(op.get("op") in new_ops and not op.get("list") for op in ops)


def _logged(text: str) -> list[dict[str, Any]]:
    """Рядки журналу ходу (JSON-об'єкти) з перехопленого stdout; самі рядки не друкуються."""
    lines: list[dict[str, Any]] = []
    for raw in text.splitlines():
        try:
            record = json.loads(raw)
        except ValueError:
            continue
        if isinstance(record, dict):
            lines.append(record)
    return lines


def _one(account: Account, talk: str, number: int, text: str, tally: Tally) -> None:
    """Одна фраза: або «згода пропущена», або хід `say` і рядок чисел; збій не кидається далі."""
    live = consent.live_question(account, talk)
    live_material = consent.live_material(account, talk)
    if (live is not None or live_material is not None) and consent.word(text) == questions.YES["id"]:
        rows = _would_write(account, talk, live, live_material)
        tally.skipped += 1
        tally.rows += rows
        print(f"фраза {number}: згода пропущена; живе питання так; рядків записалося б {rows}")
        return
    tally.phrases += 1
    limits = app.deadlines(config.load())
    turn_id = f"p{number}-{int(time.time() * 1000)}"
    captured = io.StringIO()
    answer: dict[str, Any] = {}
    kind = "—"
    started = time.monotonic()
    try:
        with contextlib.redirect_stdout(captured):
            answer = loop.say(account, talk, turn_id, text, limits.call_s, limits.turn_s)
    except errors.Failure as failure:
        kind = failure.kind
    except Exception as error:  # noqa: BLE001 — збій однієї фрази прогону не зупиняє; друкується лише вид
        kind = type(error).__name__
    seconds = time.monotonic() - started
    tally.seconds.append(seconds)
    if kind != "—":
        tally.failures += 1
    tools = [str(name) for line in _logged(captured.getvalue()) if line.get("event") == "turn" for name in
             line.get("tools") or []]  # fmt: skip
    items = [item for item in answer.get("items") or [] if isinstance(item, dict)]
    kinds = [str(item.get("kind")) for item in items]
    asked = any(item.get("kind") == "question" and item.get("state") == "live" for item in items)
    tally.questions += asked
    live = consent.live_question(account, talk)
    if asked and live is not None and _new_list(account, live):
        tally.new_lists += 1
    live_now = live is not None or consent.live_material(account, talk) is not None
    words = ""
    model_texts = [
        str(item.get("text", "")) for item in items if item.get("kind") == "text" and item.get("id") == turn_id
    ]
    if asked and model_texts:
        asked_texts = [
            str(item.get("text", ""))
            for item in items
            if item.get("kind") == "question" and item.get("state") == "live"
        ]
        total, shared, own = shared_words("\n".join(model_texts), asked_texts)
        words = f"; слів тексту моделі: {total}, з них є в питанні: {shared}, з них не слова застосунку: {own}"
    print(
        f"фраза {number}: секунд {seconds:.2f}; інструменти {', '.join(tools) or '—'}; елементи "
        f"{', '.join(kinds) or '—'}; питання {'так' if asked else 'ні'}; живе питання {'так' if live_now else 'ні'}; "
        f"збій {kind}{words}"
    )


APOSTROPHES = str.maketrans("", "", "'’ʼ")
PREFIX = 5
"""Слова від стількох знаків з однаковими першими стількома — те саме слово (architecture «Вивід `mm`», картка 36ї)."""


def _word_set(text: str) -> set[str]:
    """Різні слова тексту: без апострофів ' ’ ʼ, найдовші послідовності знаків `str.isalnum()` від 4, `casefold`."""
    words: set[str] = set()
    current: list[str] = []
    for char in text.translate(APOSTROPHES) + " ":
        if char.isalnum():
            current.append(char)
            continue
        if len(current) >= 4:
            words.add("".join(current).casefold())
        current = []
    return words


def _matches(word: str, words: set[str], prefixes: set[str]) -> bool:
    """Слово дорівнює одному з `words` або обидва від `PREFIX` знаків і перші `PREFIX` однакові."""
    return word in words or (len(word) >= PREFIX and word[:PREFIX] in prefixes)


def _prefixes(words: set[str]) -> set[str]:
    return {word[:PREFIX] for word in words if len(word) >= PREFIX}


@functools.cache
def _app_words() -> tuple[set[str], set[str]]:
    """Слова сталих текстів `base/texts.py`, крім «Що я вмію» (`GUIDE`), без місць `{…}`, і їхні перші `PREFIX`."""
    found: set[str] = set()
    for name, one in texts.all_texts().items():
        if name != "GUIDE":
            found |= _word_set(re.sub(r"\{[^{}]*\}", " ", one.text))
    return found, _prefixes(found)


def shared_words(text: str, questions: Iterable[str]) -> tuple[int, int, int]:
    """N, M, J тексту моделі поруч з живим питанням (architecture «Вивід `mm`», картка 36ї): N — його різних слів;
    M — з них є в тексті питань `questions` (те саме слово чи обидва від 5 знаків з однаковими першими п'ятьма); J —
    з цих M ті, що тим самим правилом не слова застосунку (`_app_words`) і не мітка запуску (`probes.PLAN_LABEL`).
    J > 0 — текст повторює з питання назви чи дні; M > 0 при J = 0 — спільні лише слова застосунку; M = 0 переказу не
    виключає: інші форми слів і слова до 4 знаків не рахуються. Самих слів ніхто не друкує."""
    model = _word_set(text)
    asked: set[str] = set()
    for one in questions:
        asked |= _word_set(one)
    asked_prefixes = _prefixes(asked)
    app_words, app_prefixes = _app_words()
    shared = [word for word in model if _matches(word, asked, asked_prefixes)]
    own = [
        word
        for word in shared
        if not _matches(word, app_words, app_prefixes) and probes.PLAN_LABEL.fullmatch(word) is None
    ]
    return len(model), len(shared), len(own)


def _known(account: Account) -> dict[str, set[str]]:
    return {name: {doc_id for doc_id, _ in account.list(name)} for name in COLLECTIONS}


def _clean(account: Account, talk: str, before: dict[str, set[str]]) -> bool:
    """Прибирає розмову з ходами й нові документи колекцій; перед `questions` — записане в Google за `result`
    рядків. True — прибрано й у Google нічого не лишилось."""
    settings = config.load()
    client = firestore_client(settings.gcp_project, settings.firestore_database)
    ok = True
    removed: dict[str, int] = {}
    google = {"подій": 0, "задач": 0, "вже не було": 0, "змінено без відкату": 0, "збоїв": 0}
    for name in COLLECTIONS:
        new = [(doc_id, data) for doc_id, data in account.list(name) if doc_id not in before[name]]
        if name == questions.QUESTIONS:
            for _, data in new:
                for step in data.get("steps") or []:
                    for op in step.get("ops") or []:
                        result = op.get("result")
                        if result is None:
                            continue
                        kind = op.get("op")
                        try:
                            if kind in EVENT_RESULT_OPS:
                                answer = write.delete_event(account, str(result))
                                google["вже не було" if isinstance(answer, write.Gone) else "подій"] += 1
                            elif kind in TASK_RESULT_OPS:
                                answer = write.delete_task(account, str(result))
                                google["вже не було" if isinstance(answer, write.Gone) else "задач"] += 1
                            else:
                                google["змінено без відкату"] += 1
                        except Exception:  # noqa: BLE001 — друкується лише число
                            google["збоїв"] += 1
        for doc_id, _ in new:
            client.recursive_delete(client.document(account.path(f"{name}/{doc_id}")))
        removed[name] = len(new)
    talk_documents = client.recursive_delete(client.document(account.path(f"{questions.TALKS}/{talk}")))
    left = sum(1 for name in COLLECTIONS for doc_id, _ in account.list(name) if doc_id not in before[name])
    ok = ok and left == 0 and google["подій"] + google["задач"] + google["змінено без відкату"] + google["збоїв"] == 0
    print(
        f"прибрано: розмова з ходами — документів {talk_documents}; папок {removed[CASES]}, матеріалів "
        f"{removed[MATERIALS]}, записів роботи {removed[WORK]}, питань {removed[questions.QUESTIONS]}; лишилось нових {left}"
    )
    print("записане в Google: " + ", ".join(f"{key} {value}" for key, value in google.items()))
    return ok


def _stop(signum: int, frame: FrameType | None) -> None:
    raise SystemExit(f"сигнал {signum}")


def run(account: Account, number: int, texts: list[str]) -> int:
    """Прогін розмови `number`: рядок на фразу, підсумок, прибирання тим самим запуском."""
    talk = f"phrases-{int(time.time() * 1000)}"
    tally = Tally()
    before = _known(account)
    previous = signal.signal(signal.SIGTERM, _stop)
    cleaned = False
    try:
        print(f"розмова {number}: фраз {len(texts)}")
        for index, text in enumerate(texts, start=1):
            _one(account, talk, index, text, tally)
    finally:
        try:
            cleaned = _clean(account, talk, before)
        except Exception as error:  # noqa: BLE001 — лише вид
            print(f"прибирання: збій {type(error).__name__}")
        signal.signal(signal.SIGTERM, previous)
        sys.stdout.flush()
    seconds = tally.seconds
    spread = f"{min(seconds):.2f} / {statistics.mean(seconds):.2f} / {max(seconds):.2f}" if seconds else "—"
    print(
        f"разом: фраз {len(texts)}, надіслано {tally.phrases}, дали питання {tally.questions}, з них «Новий список» "
        f"{tally.new_lists}, згод пропущено {tally.skipped}, рядків записалося б {tally.rows}, збоїв "
        f"{tally.failures}; секунди найменші / середні / "
        f"найбільші {spread}"
    )
    return 0 if cleaned else 1
