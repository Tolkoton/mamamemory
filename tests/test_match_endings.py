"""Contract tests of the slice match-endings: `matching.same_word` takes as an ending only the letters of
`ENDING_LETTERS`, after the reflexive «ся» / «сь» is cut from the end of the tail (Seam 1-2, I1-I2).

Written by the slice tester from the sealed contract `.engine/slices/match-endings.md`, without the code.
Every expected value is written by hand from the contract's rule.
"""

from mamamemory import matching
from tests.match_words_world import TIME_MAX, TIME_MIN, event, google

ENDING_LETTERS_BY_CONTRACT = "аеєиіїоуюяйьмхв" + "aeiouynrs"


# --- the two constants -----------------------------------------------------------------------------


def test_ending_letters_are_the_vowels_and_y_soft_m_kh_v_with_latin_aeiouynrs_and_no_apostrophe() -> None:
    letters: str = vars(matching)["ENDING_LETTERS"]
    assert set(letters) == set(ENDING_LETTERS_BY_CONTRACT)
    assert "'" not in letters


def test_reflexive_is_sya_and_s_soft() -> None:
    reflexive: tuple[str, ...] = vars(matching)["REFLEXIVE"]
    assert len(reflexive) == 2
    assert set(reflexive) == {"ся", "сь"}


# --- Seam 1: the rule ------------------------------------------------------------------------------


def test_seam1_same_word_yes_and_no_pairs() -> None:
    yes = [
        ("тестові", "тестовий"),
        ("тестові", "тестова"),
        ("тест", "тестова"),
        ("лікаря", "лікар"),
        ("ліки", "ліків"),
        ("нотаріусу", "нотаріус"),
        ("бульбу", "бульбою"),
        ("магазин", "магазину"),
        ("зустріти", "зустрітися"),
        ("записатися", "записатись"),
        ("miete", "mieten"),
        ("arzt", "arztes"),
    ]
    no = [
        ("лікар", "ліки"),
        ("лікаря", "ліки"),
        ("бульбу", "булку"),
        ("тест", "тестування"),
        ("лікарня", "лікар"),
        ("купити", "купила"),
        ("бул", "булка"),
        ("лік", "лікар"),
        ("світл", "світлиці"),
    ]
    for a, b in yes:
        assert matching.same_word(a, b) is True, (a, b)
        assert matching.same_word(b, a) is True, (b, a)
    for a, b in no:
        assert matching.same_word(a, b) is False, (a, b)
        assert matching.same_word(b, a) is False, (b, a)


def test_same_word_tail_of_three_only_from_a_common_start_of_four() -> None:
    # p = 3: tails of ending letters up to 2 — yes, 3 — no
    assert matching.same_word("ліки", "ліків") is True
    assert matching.same_word("лік", "ліками") is False
    # p >= 4: tails of ending letters up to 3 — yes, 4 — no
    assert matching.same_word("тест", "тестова") is True
    assert matching.same_word("лікар", "лікарями") is True
    assert matching.same_word("тест", "тестовою") is False


def test_reflexive_suffix_is_cut_once_from_the_end_of_the_tail_before_the_tail_is_checked() -> None:
    # tail «ємося» → «ємо»: p = 5, three ending letters
    assert matching.same_word("навча", "навчаємося") is True
    assert matching.same_word("навчаємось", "навча") is True
    # tail «ся» alone → empty
    assert matching.same_word("купити", "купитися") is True
    # a consonant before «ся» stays in the tail
    assert matching.same_word("купитися", "купилася") is False


# --- Seam 2: the calendar --------------------------------------------------------------------------


def test_seam2_likar_finds_likar_and_do_likarya_not_the_daily_vypyty_liky() -> None:
    pages = [
        [
            event("e-1", "Лікар", "2026-11-16T10:00:00+01:00", "2026-11-16T10:30:00+01:00"),
            event("e-2", "Випити ліки", "2026-11-17T08:00:00+01:00", "2026-11-17T08:10:00+01:00"),
            event("e-3", "до лікаря", "2026-11-19T12:00:00+01:00", "2026-11-19T13:00:00+01:00"),
            event("e-4", "Випити ліки", "2026-11-20T08:00:00+01:00", "2026-11-20T08:10:00+01:00"),
        ]
    ]
    work, _ = google(pages=pages)
    found = work.find_events("лікар", TIME_MIN, TIME_MAX)
    assert [(f.id, f.title) for f in found] == [("e-1", "Лікар"), ("e-3", "до лікаря")]


# --- match-words I1, narrowed ----------------------------------------------------------------------


def test_matches_a_title_word_cut_by_ending_letters_or_reflexive_but_not_by_a_consonant() -> None:
    yes = [
        ("записати", "Записатися до лікаря"),  # «ся» cut
        ("записатис", "Записатися до лікаря"),  # «я» cut
        ("лікар", "Записатися до лікаря"),  # «я» cut
        ("тестов", "Тестові таски"),  # «і» cut
        ("лік", "Ліків купити"),  # «ів» cut, common start 3 left
    ]
    no = [
        ("ліка", "Лікар"),  # «р» cut
        ("лік", "Лікар"),  # «ар» cut
        ("бул", "Купити булку"),  # «ку» cut
        ("магази", "Магазин"),  # «н» cut
    ]
    for query, title in yes:
        assert matching.matches(query, title) is True, (query, title)
    for query, title in no:
        assert matching.matches(query, title) is False, (query, title)


# --- Invariants ------------------------------------------------------------------------------------


def test_I1_same_word_is_false_when_a_tail_holds_a_letter_outside_the_ending_letters() -> None:
    cases = [
        ("лікар", "ліки"),  # «ар» against «и»: «р»
        ("Лікар", "ЛІКИ"),  # another case
        ("лік", "лікар"),  # an empty tail against «ар»
        ("магазин", "магазик"),  # long common start, one consonant each («н» Cyrillic is not «n»)
        ("бульбу", "булку"),  # both tails hold a consonant
        ("сім", "сім'я"),  # the apostrophe is not an ending letter
        ("купитися", "купилася"),  # a consonant before «ся» after the cut
        ("знайтись", "знайдись"),  # a consonant before «сь» after the cut
        ("miete", "mietk"),  # Latin «k»
        ("arzt", "arztl"),  # Latin «l»
        ("тест", "тестц"),  # one letter only, outside the endings
    ]
    for a, b in cases:
        assert matching.same_word(a, b) is False, (a, b)
        assert matching.same_word(b, a) is False, (b, a)


def test_I2_a_word_of_four_or_more_with_an_ending_of_one_to_three_ending_letters_is_the_same_word() -> None:
    cases = [
        ("тест", "а"),
        ("тест", "ові"),  # w of exactly 4, e of 3
        ("тест", "ьвм"),  # any three ending letters
        ("тест", "ьвмся"),  # 3 + «ся» on the shortest w
        ("Лікар", "ям"),  # another case
        ("лікар", "ях"),
        ("нотаріус", "у"),
        ("адрес", "я"),  # w ends in «с», e = «я»: «ся» is not the tail
        ("адрес", "ь"),  # w ends in «с», e = «ь»: «сь» is not the tail
        ("зустріт", "ися"),
        ("записат", "ись"),
        ("навча", "ємося"),
        ("навча", "ємось"),
        ("miete", "n"),
        ("arzt", "ers"),
        ("arzt", "es"),
    ]
    for w, e in cases:
        assert matching.same_word(w, w + e) is True, (w, e)
        assert matching.same_word(w + e, w) is True, (w, e)
