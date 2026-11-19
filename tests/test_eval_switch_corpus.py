"""Contract tests of the slice eval-switch: the corpus of mama's phrases (`evaluation.CORPUS`, Seam 1).

Written by the slice tester from the sealed contract `.engine/slices/eval-switch.md` («Seam (contract)»,
«Hardest seams» Seam 1), without the code. The intents and the tool names are read from `ROUTE_SCHEMA` and
`tools.TOOLS`, as the contract names them. The readings that stand on a question to the contract are in
`tests/test_eval_switch_disputed.py`.
"""

import re

from mamamemory.assistant import ROUTE_SCHEMA
from mamamemory.evaluation import CORPUS
from mamamemory.tools import TOOLS

INTENTS: list[str] = list(ROUTE_SCHEMA["properties"]["intent"]["enum"])
TOOL_NAMES = [tool.name for tool in TOOLS]
CASE_ANSWERS = ("no", "not_needed", "case_name")

CONTRASTS = (
    ("як вийти з акаунта?", "sign_out", None),
    ("нагадай вийти з дому о восьмій", "new_task", "tasks_add"),
    ("ну не знаю", "other", None),
    ("пані Шмідт просила передзвонити", "unsure", None),
)


def same_words(phrase: str) -> str:
    """The phrase as words: case, spaces around and the closing mark do not make another phrase."""
    return " ".join(phrase.casefold().split()).rstrip("?.!").strip()


def test_every_tool_is_expected_on_a_row_without_reply_to() -> None:
    expected = {case.tool for case in CORPUS if case.reply_to is None}
    missing = [name for name in TOOL_NAMES if name not in expected]
    assert TOOL_NAMES, "tools.TOOLS is empty"
    assert not missing, f"no row with reply_to None expects these tools: {missing}"


def test_every_route_intent_is_the_intent_of_a_row() -> None:
    served = {case.intent for case in CORPUS}
    missing = [intent for intent in INTENTS if intent not in served]
    assert INTENTS, "ROUTE_SCHEMA names no intent"
    assert not missing, f"no row of the corpus has these intents: {missing}"


def test_case_answers_stand_only_under_a_case_question() -> None:
    rows = [case for case in CORPUS if case.intent in CASE_ANSWERS]
    assert {case.intent for case in rows} == set(CASE_ANSWERS), "a row for each of no, not_needed, case_name"
    wrong = [case.phrase for case in rows if case.reply_to != "case" or not case.asked]
    assert not wrong, f'no / not_needed / case_name outside a "case" row with its question: {wrong}'


def test_yes_and_edit_stand_under_a_shown_plan() -> None:
    for intent in ("yes", "edit"):
        assert any(case.intent == intent and case.reply_to == "plan" and case.titles for case in CORPUS), (
            f'no {intent!r} row under "plan" with the plan\'s titles'
        )


def test_plan_rows_have_titles_and_case_rows_have_a_question() -> None:
    plan = [case for case in CORPUS if case.reply_to == "plan"]
    asked = [case for case in CORPUS if case.reply_to == "case"]
    assert plan, 'the corpus has no row under "plan"'
    assert asked, 'the corpus has no row under "case"'
    assert not [case.phrase for case in plan if not case.titles], 'a "plan" row without titles'
    assert not [case.phrase for case in asked if not case.asked], 'a "case" row without the question'


def test_reply_to_is_none_plan_or_case() -> None:
    assert CORPUS, "the corpus is empty"
    wrong = [(case.phrase, case.reply_to) for case in CORPUS if case.reply_to not in (None, "plan", "case")]
    assert not wrong, f'reply_to other than None, "plan", "case": {wrong}'


def test_every_intent_is_one_of_the_router() -> None:
    assert CORPUS, "the corpus is empty"
    wrong = [
        (case.phrase, case.intent)
        for case in CORPUS
        if case.intent is not None and case.intent not in INTENTS
    ]
    assert not wrong, f"intents ROUTE_SCHEMA does not have: {wrong}"


def test_every_tool_is_one_of_the_loop() -> None:
    assert CORPUS, "the corpus is empty"
    wrong = [
        (case.phrase, case.tool) for case in CORPUS if case.tool is not None and case.tool not in TOOL_NAMES
    ]
    assert not wrong, f"tools tools.TOOLS does not have: {wrong}"


def test_no_phrase_repeats_in_the_same_context() -> None:
    assert CORPUS, "the corpus is empty"
    seen: set[tuple[str, str | None, tuple[str, ...], str]] = set()
    repeats = []
    for case in CORPUS:
        key = (case.phrase, case.reply_to, case.titles, case.asked)
        if key in seen:
            repeats.append(case.phrase)
        seen.add(key)
    assert not repeats, f"phrases repeated in the same context: {repeats}"


def test_the_contrasts_are_in_the_corpus() -> None:
    for phrase, intent, tool in CONTRASTS:
        rows = [case for case in CORPUS if same_words(case.phrase) == same_words(phrase)]
        assert rows, f"the contrast «{phrase}» is not in the corpus"
        assert any(case.intent == intent and case.tool == tool for case in rows), (
            f"«{phrase}»: expected intent {intent!r} and tool {tool!r}, the corpus has "
            f"{[(case.intent, case.tool) for case in rows]}"
        )


def test_the_phrases_are_ukrainian() -> None:
    assert CORPUS, "the corpus is empty"
    not_cyrillic = [case.phrase for case in CORPUS if not re.search("[а-щьюяієїґ]", case.phrase.casefold())]
    russian = [case.phrase for case in CORPUS if re.search("[ыэъё]", case.phrase.casefold())]
    assert not not_cyrillic, f"phrases with no Ukrainian letter: {not_cyrillic}"
    assert not russian, f"phrases with letters Ukrainian does not have: {russian}"
