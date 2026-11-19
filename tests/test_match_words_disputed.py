"""Disputed tests of the slice match-words: each takes one reading of a question to the contract
`.engine/slices/match-words.md` (Q1-Q3) and is sealed after the slice planner answers.

Written by the slice tester from the sealed contract, without the code.
"""

from mamamemory import matching
from tests.match_words_world import PROPOSING, tool_text


def test_q1_liky_and_likar_match_by_the_same_word_numbers() -> None:
    # Superseded by match-endings: «ліки» / «лікар» — common start «лік» p = 3, tails «и» and «ар»;
    # «р» is not one of ENDING_LETTERS -> not the same word.
    assert matching.same_word("ліки", "лікар") is False
    assert matching.matches("ліки", "Лікар") is False


def test_q2_edge_apostrophes_are_cut_before_the_length_and_service_filters() -> None:
    assert matching.words("'ab'") == []
    assert matching.words("'таски' 'про'") == []


def test_q3_descriptions_carry_the_several_names_example_in_ukrainian() -> None:
    for name in PROPOSING:
        assert "написати нотаріусу" in tool_text(name), name
