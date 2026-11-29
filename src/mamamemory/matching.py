"""Збіг назви задачі чи події зі словами мами (match-words): ті самі слова, будь-яке закінчення
(«тестові таски» ↔ «Тестовий таск»); службові («таски», «задачу») і короткі слова не шукаються.

Закінчення — лише літери закінчень і «ся» / «сь» (match-endings): «лікар» ≠ «ліки». Розірвана назва — ті самі
літери без пробілів («AS XSA» ↔ «aSXSA»), перекручена — здогадка `near` (task-names, J-2 1d).
Не робить: синонімів, зміни основи («Львів» ↔ «Львова»), відстані редагування.
"""

import os
import re


def normal(said: str) -> str:
    """Ціла фраза без регістру, пунктуації й зайвих пробілів: «Так, видали!» → «так видали» (одна для
    `actions` і `planning`, when-exits Seam 7)."""
    return " ".join(re.sub(r"[^\w\s'ʼ’]", " ", said.casefold()).split())


SERVICE_WORDS = frozenset(
    "таск таска таски тасок таску задача задачу задачі задач подія подію події подій нагадування "
    "завдання завдань".split()
)
ENDING_LETTERS = frozenset("аеєиіїоуюяйьмхв" + "aeiouynrs")
REFLEXIVE = ("ся", "сь")
FUNCTION_WORDS = frozenset("про для всі усі мої оці ці цю ту той все від при без над під або".split())


APOSTROPHES = str.maketrans({"’": "'", "ʼ": "'", "`": "'"})
SPLIT = re.compile(r"[^\w']|_")


def words(text: str) -> list[str]:
    """Слова без регістру, без коротших за 3 символи, службових і допоміжних."""
    found = (w.strip("'") for w in SPLIT.split(text.casefold().translate(APOSTROPHES)))
    return [w for w in found if len(w) >= 3 and w not in SERVICE_WORDS and w not in FUNCTION_WORDS]


def same_word(a: str, b: str) -> bool:
    """Відрізняються лише закінчення (match-endings): спільний початок ≥ 3, хвости без «ся» / «сь» — лише
    літери закінчень, до 2 літер, а від спільних 4 — до 3."""
    a, b = a.casefold(), b.casefold()
    common = len(os.path.commonprefix([a, b]))
    tails = [_ending(a[common:]), _ending(b[common:])]
    if common < 3 or any(letter not in ENDING_LETTERS for tail in tails for letter in tail):
        return False
    longest = max(len(tail) for tail in tails)
    return longest <= 2 or (common >= 4 and longest <= 3)


def _ending(tail: str) -> str:
    """Хвіст без кінцевого зворотного суфікса («ся», «сь»), один раз."""
    for suffix in REFLEXIVE:
        if tail.endswith(suffix):
            return tail[: -len(suffix)]
    return tail


def matches(query: str, title: str) -> bool:
    """Кожне слово запиту — те саме слово назви з будь-яким закінченням."""
    wanted, have = words(query), words(title)
    return bool(wanted) and all(any(same_word(w, h) for h in have) for w in wanted)


def compact(text: str) -> str:
    """Літери й цифри без пробілів, без цілих службових і допоміжних слів: «задачу AS XSA» → «asxsa»."""
    tokens = SPLIT.split(text.casefold().translate(APOSTROPHES))
    kept = (t for t in tokens if t.strip("'") not in SERVICE_WORDS and t.strip("'") not in FUNCTION_WORDS)
    return "".join(ch for token in kept for ch in token if ch.isalnum())


def same_letters(query: str, title: str) -> bool:
    """Та сама назва, розірвана чи злита пробілами (≥ 3 літер)."""
    letters = compact(query)
    return len(letters) >= 3 and letters == compact(title)


def near(query: str, title: str) -> bool:
    """Здогадка (J-2 1d): хоч одне слово запиту — те саме слово назви, і кожне інше починається так само, як
    якесь слово назви (≥ 3 літер), або те саме слово мають більше половини слів запиту."""
    wanted, have = words(query), words(title)
    paired = [w for w in wanted if any(same_word(w, h) for h in have)]
    if not paired:
        return False
    unpaired = [w for w in wanted if w not in paired]
    started = all(any(len(os.path.commonprefix([w, h])) >= 3 for h in have) for w in unpaired)
    return started or len(paired) > len(wanted) / 2
