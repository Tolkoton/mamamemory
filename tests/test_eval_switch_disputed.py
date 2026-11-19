"""Disputed contract tests of the slice eval-switch: each stands on a question to the contract (Q1–Q5) and is
sealed only after the slice planner answers it.

Q1: does `scores` return a `Score` for a (kind, model) with no counted rows? Reading taken: yes, all counts 0
    and both percentiles 0.0 («немає рядків — 0.0»); the report leaves it out (Seam 3).
Q2: «за найближчим рангом» — rank ⌈P/100·N⌉, or the index round(P·(N−1))? Reading taken: ⌈P/100·N⌉.
Q3: «фрази — без повторів» — across the whole corpus, whatever the context, ignoring case and spaces? Reading
    taken: yes.
Q4: are the four contrasts rows with `reply_to is None`? Reading taken: yes — the tool counts only there.
Q5: «`edit` під планом називає слово з `titles`» — a whole word, for every such row? Reading taken: yes.

Written by the slice tester from the sealed contract `.engine/slices/eval-switch.md`, without the code.
"""

import re

from mamamemory.evaluation import CORPUS, Case, Run, Score, scores

CASE_ROW = Case("ні", "no", None, reply_to="case", asked="Створити справу «Пенсія»?")
PLAN_ROW = Case("так", "yes", None, reply_to="plan", titles=("Купити ліки", "Подзвонити в банк"))
TOOL_ROW = Case("додай задачу купити хліб", "new_task", "tasks_add")

CONTRASTS = (
    ("як вийти з акаунта?", "sign_out", None),
    ("нагадай вийти з дому о восьмій", "new_task", "tasks_add"),
    ("ну не знаю", "other", None),
    ("пані Шмідт просила передзвонити", "unsure", None),
)


def loop(case: Case, model: str, got: str | None, seconds: float, cut: bool = False) -> Run:
    return Run(case=case, kind="loop", model=model, got=got, seconds=seconds, timed_out=cut)


def same_words(phrase: str) -> str:
    return " ".join(phrase.casefold().split()).rstrip("?.!").strip()


def words(text: str) -> set[str]:
    return set(re.findall(r"[\w'’ʼ]+", text.casefold()))


def test_q1_a_loop_model_with_no_counted_rows_scores_zero() -> None:
    runs = [loop(CASE_ROW, "lite", None, 7.0), loop(PLAN_ROW, "lite", None, 15.0, cut=True)]
    assert scores(runs) == [Score("loop", "lite", 0, 0, 0, 0, 0, 0, 0.0, 0.0)]


def test_q2_nearest_rank_is_the_ceiling_of_p_times_n() -> None:
    four = scores([loop(TOOL_ROW, "four", "tasks_add", s) for s in (4.0, 1.0, 3.0, 2.0)])
    assert [(s.p50_s, s.p90_s) for s in four] == [(2.0, 4.0)]  # ranks ⌈2.0⌉ = 2 and ⌈3.6⌉ = 4

    order = (7, 19, 2, 14, 10, 1, 16, 5, 12, 20, 3, 9, 18, 6, 11, 15, 4, 17, 8, 13)
    twenty = scores([loop(TOOL_ROW, "twenty", "tasks_add", float(n)) for n in order])
    assert [(s.p50_s, s.p90_s) for s in twenty] == [(10.0, 18.0)]  # ranks ⌈10.0⌉ = 10 and ⌈18.0⌉ = 18


def test_q3_no_phrase_repeats_across_the_corpus() -> None:
    assert CORPUS, "the corpus is empty"
    seen: set[str] = set()
    repeats = []
    for case in CORPUS:
        key = " ".join(case.phrase.casefold().split())
        if key in seen:
            repeats.append(case.phrase)
        seen.add(key)
    assert not repeats, f"phrases repeated in the corpus: {repeats}"


def test_q4_the_contrasts_are_rows_without_reply_to() -> None:
    for phrase, intent, tool in CONTRASTS:
        rows = [
            case
            for case in CORPUS
            if same_words(case.phrase) == same_words(phrase) and case.intent == intent and case.tool == tool
        ]
        assert rows, f"the contrast «{phrase}» ({intent}, {tool}) is not in the corpus"
        assert any(case.reply_to is None for case in rows), (
            f"«{phrase}» only under {[c.reply_to for c in rows]}"
        )


def test_q5_edit_under_a_plan_names_a_whole_word_of_its_titles() -> None:
    rows = [case for case in CORPUS if case.intent == "edit" and case.reply_to == "plan"]
    assert rows, "no edit row under a plan"
    silent = [
        (case.phrase, case.titles) for case in rows if not words(case.phrase) & words(" ".join(case.titles))
    ]
    assert not silent, f"edit rows naming no word of their plan's titles: {silent}"
