"""Contract tests of the slice task-names: `matching.compact` / `same_letters` / `near` and the service words,
the search of `_propose_tasks` (broken names, guesses, the names not found), the questions and the last reply
of `actions` («Не знайшла …», «Може, «…»?», the hint, «Добре, «…» лишаю.»), the repeating task (Seam 1-3,
2a, I1-I4).

Written by the slice tester from the sealed contract `.engine/slices/task-names.md`, without the code.
Every expected text is written by hand from the contract; the tasks are those of its Seam 1.
"""

import logging
from datetime import date

import pytest
import requests

from mamamemory import matching
from mamamemory.integrations.google_work import TaskItem
from tests.confirm_core_world import ActionApp, FakeWork, World, asked, not_found, tool
from tests.match_words_world import google
from tests.match_words_world import task as google_task
from tests.task_names_world import (
    ASXSA,
    DEC_1,
    FAILED,
    FIN,
    HINT,
    JAN_1,
    MEDS,
    MEDS_DAD,
    NOTHING,
    NOV_1,
    POTATO,
    SOAP,
    NamedWork,
    Names,
    all_four,
    journal,
    named,
)

FIN_DELETED = "Видалила «Finanzamt Umsatzsteuer, Miete»."
FIN_DONE = "Позначила «Finanzamt Umsatzsteuer, Miete» виконаною."
FIN_NEXT_DEC = (
    "Видалила «Finanzamt Umsatzsteuer, Miete». Це повторювана задача: Google поставив наступну — до 1 "
    "грудня. "
    "Щоб прибрати зовсім, попросіть допомогти вимкнути повтор у Google Tasks."
)
MAYBE_FIN = "Може, «Finanzamt Umsatzsteuer, Miete»? Видалити її?"
DISTORTED = "Finanzamt Umsatzsteuermittel"
OLD_FIELDS = ("missing", "due", "guess_for", "refused", "changed")


def three(prefix: str = "test") -> NamedWork:
    return named(
        TaskItem("t-1", f"{prefix} 1"), TaskItem("t-2", f"{prefix} 2"), TaskItem("t-3", f"{prefix} 3")
    )


def two(prefix: str = "test") -> NamedWork:
    return named(TaskItem("t-1", f"{prefix} 1"), TaskItem("t-2", f"{prefix} 2"))


# --- matching ----------------------------------------------------------------------------------------


def test_service_words_zavdannia_and_zavdan_are_no_words_for_tasks_and_events() -> None:
    assert "завдання" in matching.SERVICE_WORDS
    assert "завдань" in matching.SERVICE_WORDS
    assert matching.words("завдання Finanzamt") == ["finanzamt"]
    assert matching.words("Мої завдань список") == ["список"]
    # events are found through the same `words`: «видали завдання» no longer finds «Домашнє завдання»
    assert matching.matches("завдання", "Домашнє завдання") is False
    names = Names(all_four())
    assert (
        names.ask("tasks_delete", "завдання Finanzamt").text
        == "Видалити задачу «Finanzamt Umsatzsteuer, Miete»?"
    )
    assert names.proposed() == ["t-fin"]


def test_compact_casefolds_joins_and_drops_service_and_function_tokens_and_all_but_letters_and_digits() -> (
    None
):
    cases = [
        ("задачу AS XSA", "asxsa"),
        ("aSXSA", "asxsa"),
        ("a s x s a", "asxsa"),
        (FIN, "finanzamtumsatzsteuermiete"),
        ("про таски", ""),
        ("", ""),
        ("as", "as"),  # a short word stays: only service and function tokens go
        ("тест 1", "тест1"),
        ("таскові", "таскові"),  # a service word goes only as a whole token
        ("завдання для мами", "мами"),
        ("STRAßE 7!", "strasse7"),
        ("«тест» — 2.", "тест2"),
    ]
    for text, expected in cases:
        assert matching.compact(text) == expected, text


def test_same_letters_is_equal_compact_of_at_least_three() -> None:
    yes = [
        ("AS XSA", ASXSA),
        ("a s x s a", ASXSA),
        ("задачу AS XSA", ASXSA),
        ("abc", "A B C"),  # exactly three
        ("Finanzamt Umsatzsteuer Miete", FIN),
        ("пʼятниця", "П'ятниця"),
    ]
    no = [
        ("as", "AS"),  # two letters
        ("ab", "a b"),
        ("", ""),
        ("таски", "таски"),  # nothing left
        ("лікар", "Лікарня"),  # equal, not a part
        ("asxs", ASXSA),
    ]
    for query, title in yes:
        assert matching.same_letters(query, title) is True, (query, title)
    for query, title in no:
        assert matching.same_letters(query, title) is False, (query, title)


def test_near_is_a_guess_by_a_common_start_or_more_than_half_of_the_words() -> None:
    yes = [
        (DISTORTED, FIN),  # (а): «umsatzsteuermittel» starts as «umsatzsteuer»
        ("Finanzamt Umsatzsteuer Mitte", FIN),  # (б): 2 of 3
        ("Купити бул", POTATO),  # (а) at its edge: a common start of exactly 3
        ("купити бульбу", POTATO),  # every word has its pair
    ]
    no = [
        ("Купити слона", POTATO),  # 1 of 2, no common start
        ("купити хліб", POTATO),
        ("Купити слона", SOAP),
        ("купити хліб", SOAP),
        ("Umsatzsteuermittel", FIN),  # a common start, but no word has its pair
        ("", FIN),  # no words
        ("задачу таски", FIN),
    ]
    for query, title in yes:
        assert matching.near(query, title) is True, (query, title)
    for query, title in no:
        assert matching.near(query, title) is False, (query, title)


def test_google_work_find_tasks_takes_neither_broken_nor_distorted_names() -> None:
    work, _ = google(
        tasks=[
            google_task("t-asx", ASXSA),
            google_task("t-fin", FIN),
            google_task("t-soap", SOAP),
            google_task("t-potato", POTATO),
        ]
    )
    assert work.find_tasks("AS XSA") == []
    assert work.find_tasks("a s x s a") == []
    assert work.find_tasks(DISTORTED) == []
    assert work.find_tasks("купити мило") == [TaskItem("t-soap", SOAP)]


# --- Seam 1: the search of `_propose_tasks` -------------------------------------------------------------


def test_seam1_broken_or_spelled_name_is_the_same_task_and_no_guess() -> None:
    for said in ("AS XSA", "a s x s a", "задачу AS XSA"):
        names = Names(all_four())
        reply = names.ask("tasks_delete", said)
        assert reply.text == "Видалити задачу «aSXSA»?", said
        assert names.proposed() == ["t-asx"], said
        assert names.items()[0].get("guess_for") == [], said
        assert names.google.writes == [], said


def test_seam1_tasks_edit_finds_no_broken_or_distorted_name_as_before() -> None:
    for said in ("AS XSA", DISTORTED):
        names = Names(all_four())
        result = tool("tasks_edit").run(names.world.context(), {"title": said, "new_day": "2026-11-20"})
        assert result.reply is not None
        assert result.reply.text == not_found(said), said
        assert names.google.writes == [], said


def test_seam1_distorted_name_is_a_guess_and_nothing_changes() -> None:
    for said in (DISTORTED, "Finanzamt Umsatzsteuer Mitte"):
        names = Names(all_four())
        reply = names.ask("tasks_delete", said)
        assert reply.text == "Може, «Finanzamt Umsatzsteuer, Miete»? Видалити її?", said
        assert names.proposed() == ["t-fin"], said
        assert names.google.writes == [], said


def test_seam1_one_common_everyday_word_is_no_guess_and_nothing_found_is_not_found_as_before() -> None:
    for said in ("купити хліб", "купити слона"):
        names = Names(all_four())
        assert names.ask("tasks_delete", said).text == not_found(said), said
        assert names.current() is None, said
        assert names.google.writes == [], said
    for name in ("tasks_delete", "tasks_complete"):
        empty = World(FakeWork())
        assert empty.propose(name, DISTORTED).text == not_found(DISTORTED), name


def test_seam1_names_without_words_and_with_compact_under_three_are_skipped() -> None:
    names = Names(all_four())
    reply = names.ask("tasks_delete", POTATO, "as", "таски", "", "про", "купити слона")
    assert reply.text == "Не знайшла «купити слона». Видалити задачу «Купити бульбу»?"
    assert names.proposed() == ["t-potato"]


def test_seam1_likar_does_not_find_likarnia() -> None:
    names = Names(named(TaskItem("t-soap", SOAP), TaskItem("t-h", "Лікарня")))
    reply = names.ask("tasks_delete", SOAP, "лікар")
    assert reply.text == "Не знайшла «лікар». Видалити задачу «Купити мило»?"
    assert names.proposed() == ["t-soap"]


def test_seam1_the_open_list_is_read_at_most_once_per_call() -> None:
    names = Names(all_four())
    reply = names.ask("tasks_delete", "AS XSA", DISTORTED, "купити слона", "a s x s a")
    assert names.google.list_calls == 1
    assert names.proposed() == ["t-asx", "t-fin"]
    assert reply.text == "Не знайшла «купити слона». Видалити «aSXSA» (1 з 2)?"


def test_seam1_task_element_has_due_in_iso_or_empty_and_the_names_it_was_guessed_for() -> None:
    names = Names(all_four())
    names.ask("tasks_delete", DISTORTED, "купити мило", "AS XSA")
    items = names.items()
    assert [item["id"] for item in items] == ["t-fin", "t-soap", "t-asx"]
    assert [(item.get("due"), item.get("guess_for")) for item in items] == [
        ("2026-11-01", [DISTORTED]),
        ("", []),
        ("", []),
    ]


def test_seam1_no_task_twice_a_full_match_is_no_guess_and_one_element_for_two_guessing_names() -> None:
    repeated = Names(all_four())
    reply = repeated.ask("tasks_delete", POTATO, "AS XSA", "купити бульбу", "a s x s a")
    assert repeated.proposed() == ["t-potato", "t-asx"]
    assert reply.text == "Видалити «Купити бульбу» (1 з 2)?"

    full = Names(all_four())
    reply = full.ask("tasks_delete", DISTORTED, "Finanzamt")
    assert full.proposed() == ["t-fin"]
    assert full.items()[0].get("guess_for") == []
    # whether the first name is then «Не знайшла» is question Q3 (the disputed file); not a guess either way
    assert reply.text.endswith("Видалити задачу «Finanzamt Umsatzsteuer, Miete»?")
    assert "Може" not in reply.text

    both = Names(all_four())
    reply = both.ask("tasks_delete", DISTORTED, "Finanzamt Umsatzsteuer Mitte")
    assert both.proposed() == ["t-fin"]
    assert sorted(both.items()[0].get("guess_for") or []) == ["Finanzamt Umsatzsteuer Mitte", DISTORTED]
    assert reply.text == MAYBE_FIN


# --- Seam 2: the questions and the last reply -------------------------------------------------------------


def test_seam2_guess_question_text_to_delete_and_to_complete_with_its_counter() -> None:
    completing = Names(all_four())
    reply = completing.ask("tasks_complete", DISTORTED)
    assert reply.text == "Може, «Finanzamt Umsatzsteuer, Miete»? Позначити її виконаною?"

    first_of_two = Names(all_four())
    reply = first_of_two.ask("tasks_complete", DISTORTED, SOAP)
    assert reply.text == "Може, «Finanzamt Umsatzsteuer, Miete»? Позначити її виконаною (1 з 2)?"
    assert first_of_two.run(reply, "так") == [
        "Позначила «Finanzamt Umsatzsteuer, Miete» виконаною. Позначити «Купити мило» виконаною (2 з 2)?"
    ]

    second_of_two = Names(all_four())
    reply = second_of_two.ask("tasks_delete", SOAP, DISTORTED)
    assert reply.text == "Видалити «Купити мило» (1 з 2)?"
    assert second_of_two.run(reply, "ні") == ["Може, «Finanzamt Umsatzsteuer, Miete»? Видалити її (2 з 2)?"]


def test_seam2_first_question_opens_with_not_found_of_each_missing_name() -> None:
    one = Names(all_four())
    reply = one.ask("tasks_delete", POTATO, "Купити слона")
    assert reply.text == "Не знайшла «Купити слона». Видалити задачу «Купити бульбу»?"

    two_missing = Names(all_four())
    reply = two_missing.ask("tasks_delete", "Купити слона", POTATO, "купити хліб")
    assert reply.text == "Не знайшла «Купити слона», «купити хліб». Видалити задачу «Купити бульбу»?"
    assert two_missing.proposed() == ["t-potato"]
    assert two_missing.google.writes == []


def test_seam2_last_reply_ends_with_not_found_and_without_a_guess_no_hint() -> None:
    yes = Names(all_four())
    assert yes.run(yes.ask("tasks_delete", POTATO, "Купити слона"), "так") == [
        "Видалила «Купити бульбу». Не знайшла «Купити слона»."
    ]
    assert yes.google.writes == [("delete_task", "t-potato")]

    no = Names(all_four())
    assert no.run(no.ask("tasks_delete", POTATO, "Купити слона"), "ні") == [
        "Добре, нічого не змінюю. Не знайшла «Купити слона»."
    ]
    assert no.google.writes == []


def test_seam2_guess_first_puts_not_found_after_its_question() -> None:
    names = Names(all_four())
    reply = names.ask("tasks_delete", DISTORTED, "Купити слона")
    assert reply.text == "Може, «Finanzamt Umsatzsteuer, Miete»? Видалити її? Не знайшла «Купити слона»."
    assert names.run(reply, "ні") == [
        "Добре, нічого не змінюю. Не знайшла «Купити слона». Скажіть назву інакше чи спитайте «які в мене "
        "задачі?», щоб побачити список."
    ]
    assert names.google.writes == []


def test_seam2_repeat_gives_the_first_question_with_not_found_and_the_next_one_without() -> None:
    names = Names(all_four())
    first = names.ask("tasks_delete", POTATO, SOAP, "Купити слона")
    assert first.text == "Не знайшла «Купити слона». Видалити «Купити бульбу» (1 з 2)?"
    assert names.run(first, "повтори", "ні", "повтори") == [
        "Не знайшла «Купити слона». Видалити «Купити бульбу» (1 з 2)?",
        "Видалити «Купити мило» (2 з 2)?",
        "Видалити «Купити мило» (2 з 2)?",
    ]

    guess = Names(all_four())
    first = guess.ask("tasks_delete", DISTORTED, "Купити слона")
    assert guess.run(first, "що") == [
        "Може, «Finanzamt Umsatzsteuer, Miete»? Видалити її? Не знайшла «Купити слона»."
    ]
    assert names.google.writes == [] and guess.google.writes == []


def test_seam2_retry_after_a_google_failure_is_as_before_without_not_found() -> None:
    names = Names(all_four())
    names.google.results[("delete_task", "t-potato")] = requests.HTTPError("503 Service Unavailable")
    first = names.ask("tasks_delete", POTATO, "Купити слона")
    failed = names.say(asked(first), "так")
    assert failed.text == "Не вдалося змінити, спробуйте ще раз. Видалити задачу «Купити бульбу»?"
    assert failed.question == first.question


def test_seam2_proposal_written_before_the_rollout_is_answered_as_before() -> None:
    series = Names(three("тест"))
    first = series.ask("tasks_delete", "тест")
    series.strip(*OLD_FIELDS)
    assert series.run(first, "так", "повтори") == [
        "Видалила «тест 1». Видалити «тест 2» (2 з 3)?",
        "Видалити «тест 2» (2 з 3)?",
    ]

    repeating = Names(named(TaskItem("t-fin", FIN, NOV_1)))
    repeating.google.after[("delete_task", "t-fin")] = [TaskItem("t-fin-2", FIN, DEC_1)]
    first = repeating.ask("tasks_delete", "Finanzamt")
    repeating.strip(*OLD_FIELDS)
    assert repeating.run(first, "так") == [FIN_DELETED]

    single = Names(named(TaskItem("t-asx", ASXSA)))
    first = single.ask("tasks_delete", ASXSA)
    single.strip(*OLD_FIELDS)
    assert single.run(first, "ні") == [NOTHING]


def test_seam2_hint_follows_no_itself_by_word_or_button_and_no_other_no_word() -> None:
    for said in ("ні", "Ні.", " НІ "):
        names = Names(all_four())
        assert names.run(names.ask("tasks_delete", DISTORTED), said) == [
            "Добре, нічого не змінюю. Скажіть назву інакше чи спитайте «які в мене задачі?», "
            "щоб побачити список."
        ], said
        assert names.google.writes == [], said
    for said in ("стоп", "не треба", "не", "ні не треба"):
        names = Names(all_four())
        assert names.run(names.ask("tasks_delete", DISTORTED), said) == [NOTHING], said
        assert names.google.writes == [], said
    app = ActionApp(all_four())
    question = asked(app.world.propose("tasks_delete", DISTORTED))
    assert app.button(question.id, "ні")["text"] == (
        "Добре, нічого не змінюю. Скажіть назву інакше чи спитайте «які в мене задачі?», щоб побачити список."
    )
    assert app.google.writes == []


# --- Seam 3: the repeating task ------------------------------------------------------------------------


def test_seam3_deleting_a_repeating_task_says_google_set_the_next_right_after_its_report() -> None:
    names = Names(all_four())
    names.google.after[("delete_task", "t-fin")] = [TaskItem("t-fin-2", FIN, DEC_1)]
    assert names.run(names.ask("tasks_delete", "Finanzamt"), "так") == [
        "Видалила «Finanzamt Umsatzsteuer, Miete». Це повторювана задача: Google поставив наступну — до 1 "
        "грудня. Щоб прибрати зовсім, попросіть допомогти вимкнути повтор у Google Tasks."
    ]

    series = Names(all_four())
    series.google.after[("delete_task", "t-fin")] = [TaskItem("t-fin-2", FIN, DEC_1)]
    assert series.run(series.ask("tasks_delete", "Finanzamt", SOAP), "так") == [
        f"{FIN_NEXT_DEC} Видалити «Купити мило» (2 з 2)?"
    ]

    last = Names(all_four())
    last.google.after[("delete_task", "t-fin")] = [TaskItem("t-fin-2", FIN, DEC_1)]
    assert last.run(last.ask("tasks_delete", DISTORTED, "Купити слона"), "так") == [
        f"{FIN_NEXT_DEC} Не знайшла «Купити слона»."
    ]


def test_seam3_completing_a_repeating_task_names_the_next() -> None:
    names = Names(all_four())
    names.google.after[("complete_task", "t-fin")] = [TaskItem("t-fin-2", FIN, DEC_1)]
    assert names.run(names.ask("tasks_complete", "Finanzamt"), "так") == [
        "Позначила «Finanzamt Umsatzsteuer, Miete» виконаною. Наступна — до 1 грудня."
    ]


def test_seam3_after_completing_the_same_id_open_with_a_later_date_is_the_next() -> None:
    names = Names(all_four())
    names.google.after[("complete_task", "t-fin")] = [TaskItem("t-fin", FIN, DEC_1)]
    assert names.run(names.ask("tasks_complete", "Finanzamt"), "так") == [
        "Позначила «Finanzamt Umsatzsteuer, Miete» виконаною. Наступна — до 1 грудня."
    ]


def test_seam3_a_task_of_the_same_proposal_is_not_the_next() -> None:
    def pair() -> NamedWork:
        return named(TaskItem("t-a", FIN, NOV_1), TaskItem("t-b", FIN, DEC_1))

    waiting = Names(pair())
    first = waiting.ask("tasks_delete", "Finanzamt")
    assert first.text == "Видалити «Finanzamt Umsatzsteuer, Miete» (1 з 2)?"
    assert waiting.run(first, "так") == [
        "Видалила «Finanzamt Umsatzsteuer, Miete». Видалити «Finanzamt Umsatzsteuer, Miete» (2 з 2)?"
    ]

    third = Names(pair())
    third.google.after[("delete_task", "t-a")] = [TaskItem("t-c", FIN, JAN_1)]
    assert third.run(third.ask("tasks_delete", "Finanzamt"), "так") == [
        "Видалила «Finanzamt Umsatzsteuer, Miete». Це повторювана задача: Google поставив наступну — до 1 "
        "січня. Щоб прибрати зовсім, попросіть допомогти вимкнути повтор у Google Tasks. Видалити «Finanzamt "
        "Umsatzsteuer, Miete» (2 з 2)?"
    ]


def test_seam3_a_failed_check_is_the_report_as_before_and_a_repeat_check_failed_line(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    names = Names(all_four())
    names.google.after[("delete_task", "t-fin")] = [TaskItem("t-fin-2", FIN, DEC_1)]
    names.google.fail_list = RuntimeError("Google упав")
    assert names.run(names.ask("tasks_delete", "Finanzamt"), "так") == [FIN_DELETED]
    assert names.google.writes == [("delete_task", "t-fin")]
    _, lines = journal(capsys, caplog)
    assert any(
        line.get("event") == "error"
        and line.get("kind") == "RepeatCheckFailed"
        and str(line.get("error", "")).endswith("RuntimeError")
        for line in lines
    ), lines
    assert [line for line in lines if line.get("event") == "repeat_check"] == []


def test_seam3_every_check_writes_a_repeat_check_line_with_its_counts_and_no_title(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    deleting = Names(all_four())
    deleting.google.after[("delete_task", "t-fin")] = [
        TaskItem("t-fin-3", FIN, JAN_1),
        TaskItem("t-fin-2", FIN, DEC_1),
        TaskItem("t-old", FIN, date(2026, 10, 1)),
        TaskItem("t-tax", "Податок", DEC_1),
    ]
    deleting.run(deleting.ask("tasks_delete", "Finanzamt"), "так")
    completing = Names(all_four())
    completing.google.after[("complete_task", "t-fin")] = [TaskItem("t-fin", FIN, DEC_1)]
    completing.run(completing.ask("tasks_complete", "Finanzamt"), "так")
    gone = Names(all_four())
    gone.google.results[("delete_task", "t-fin")] = False
    assert gone.run(gone.ask("tasks_delete", "Finanzamt"), "так") == [
        "Вже немає «Finanzamt Umsatzsteuer, Miete»."
    ]
    undated = Names(named(TaskItem("t-soap", SOAP)))
    undated.run(undated.ask("tasks_delete", SOAP), "так")

    logged, lines = journal(capsys, caplog)
    checks = [line for line in lines if line.get("event") == "repeat_check"]
    assert [(c.get("kind"), c.get("later_same_title"), c.get("own_id_open")) for c in checks] == [
        ("delete_task", 2, False),
        ("complete_task", 1, True),
    ]
    for check in checks:
        ms = check.get("ms")
        assert isinstance(ms, int | float) and not isinstance(ms, bool) and ms >= 0, check
    for secret in ("Finanzamt", "Umsatzsteuer", "Податок", "мило"):
        assert secret not in logged, secret


# --- Seam 2a: several -------------------------------------------------------------------------------


def test_seam2a_two_found_one_missing_not_found_only_in_the_first_question_and_the_last_reply() -> None:
    names = Names(all_four())
    first = names.ask("tasks_delete", POTATO, SOAP, "Купити слона")
    assert first.text == "Не знайшла «Купити слона». Видалити «Купити бульбу» (1 з 2)?"
    assert names.run(first, "так", "так") == [
        "Видалила «Купити бульбу». Видалити «Купити мило» (2 з 2)?",
        "Видалила «Купити мило». Не знайшла «Купити слона».",
    ]


def test_seam2a_no_on_the_guess_of_one_name_and_yes_on_the_other_gives_the_hint_only_at_the_end() -> None:
    names = Names(all_four())
    first = names.ask("tasks_delete", DISTORTED, POTATO)
    assert first.text == "Може, «Finanzamt Umsatzsteuer, Miete»? Видалити її (1 з 2)?"
    assert names.run(first, "ні", "так") == [
        "Видалити «Купити бульбу» (2 з 2)?",
        "Видалила «Купити бульбу». Скажіть назву інакше чи спитайте «які в мене задачі?», "
        "щоб побачити список.",
    ]
    assert names.google.writes == [("delete_task", "t-potato")]


def test_seam2a_two_guesses_of_one_name_give_the_hint_only_when_both_are_refused() -> None:
    orders = [
        (TaskItem("t-m1", MEDS), TaskItem("t-m2", MEDS_DAD)),
        (TaskItem("t-m2", MEDS_DAD), TaskItem("t-m1", MEDS)),
    ]
    for tasks in orders:
        names = Names(named(*tasks))
        first = names.ask("tasks_delete", "Купити ліки мамі")
        assert first.text in (
            "Може, «Купити ліки»? Видалити її (1 з 2)?",
            "Може, «Купити ліки тату»? Видалити її (1 з 2)?",
        ), tasks
        steps = names.answer_by_title(first, {MEDS: "так", MEDS_DAD: "ні"})
        assert steps in (
            [
                (MEDS, "Видалила «Купити ліки». Може, «Купити ліки тату»? Видалити її (2 з 2)?"),
                (MEDS_DAD, "Добре, «Купити ліки тату» лишаю."),
            ],
            [
                (MEDS_DAD, "Може, «Купити ліки»? Видалити її (2 з 2)?"),
                (MEDS, "Видалила «Купити ліки»."),
            ],
        ), (tasks, steps)
        assert names.google.writes == [("delete_task", "t-m1")], tasks

        refused = Names(named(*tasks))
        first = refused.ask("tasks_delete", "Купити ліки мамі")
        steps = refused.answer_by_title(first, {MEDS: "ні", MEDS_DAD: "ні"})
        assert len(steps) == 2, (tasks, steps)
        assert HINT not in steps[0][1], (tasks, steps)
        assert steps[1][1] == (
            "Добре, нічого не змінюю. Скажіть назву інакше чи спитайте «які в мене задачі?», "
            "щоб побачити список."
        ), (tasks, steps)
        assert refused.google.writes == [], tasks


def test_seam2a_no_on_the_last_after_a_change_leaves_it_by_name() -> None:
    names = Names(three())
    first = names.ask("tasks_delete", "test")
    assert first.text == "Видалити «test 1» (1 з 3)?"
    assert names.run(first, "так", "так", "ні") == [
        "Видалила «test 1». Видалити «test 2» (2 з 3)?",
        "Видалила «test 2». Видалити «test 3» (3 з 3)?",
        "Добре, «test 3» лишаю.",
    ]
    assert names.google.writes == [("delete_task", "t-1"), ("delete_task", "t-2")]

    stop = Names(two())
    assert stop.run(stop.ask("tasks_delete", "test"), "так", "стоп") == [
        "Видалила «test 1». Видалити «test 2» (2 з 2)?",
        "Добре, «test 2» лишаю.",
    ]

    completing = Names(two())
    assert completing.run(completing.ask("tasks_complete", "test"), "так", "ні") == [
        "Позначила «test 1» виконаною. Позначити «test 2» виконаною (2 з 2)?",
        "Добре, «test 2» лишаю.",
    ]

    failed = Names(two())
    failed.google.results[("delete_task", "t-1")] = requests.HTTPError("503 Service Unavailable")
    assert failed.run(failed.ask("tasks_delete", "test"), "так", "ні", "ні") == [
        f"{FAILED} Видалити «test 1» (1 з 2)?",
        "Видалити «test 2» (2 з 2)?",
        NOTHING,
    ]

    gone = Names(two())
    gone.google.results[("delete_task", "t-1")] = False
    assert gone.run(gone.ask("tasks_delete", "test"), "так", "ні") == [
        "Вже немає «test 1». Видалити «test 2» (2 з 2)?",
        NOTHING,
    ]


# --- Invariants ----------------------------------------------------------------------------------------


def test_I1_near_is_false_when_an_unpaired_word_has_no_common_start_and_at_most_half_have_pairs() -> None:
    cases = [
        ("Купити слона", POTATO),  # 1 of 2: half is not more than half
        ("купити хліб", SOAP),
        ("Купити бутса", POTATO),  # a common start of 2, one under the edge
        ("Купити бульбашки слона", POTATO),  # 1 of 3; one unpaired word has a common start, the other none
        ("Finanzamt Umsatzsteuer Mitte Rente", FIN),  # 2 of 4: exactly half
        ("FINANZAMT Rente", FIN),  # Latin, another case
        ("задачу купити слона", POTATO),  # a service word of the query is no word
        ("завдання купити слона", POTATO),
        ("тестові слона", "Тестовий таск"),  # a service word in the title
        ("Купити, слона!", "Купити бульбу."),  # punctuation
        ("слона слона купити", POTATO),  # a repeated word
        ("пʼятниця слона", "П'ятниця з мамою"),  # apostrophes
        ("Податок 1999", "Податок 2025"),  # digits
        ("купити слона", ""),  # an empty title
        ("купити слона", "Нагадування: таски"),  # a title of service words only
        ("слона", POTATO),  # no word has its pair
    ]
    for query, title in cases:
        assert matching.near(query, title) is False, (query, title)


def test_I2_every_searched_name_with_no_match_and_no_guess_is_once_in_not_found_of_the_first_question() -> (
    None
):
    cases: list[tuple[str, str, list[str], str]] = [
        (
            "tasks_delete",
            POTATO,
            ["Купити слона", "купити слона", " Купити СЛОНА ", "таски"],
            "Не знайшла «Купити слона». Видалити задачу «Купити бульбу»?",
        ),
        (
            "tasks_delete",
            "купити хліб",
            ["AS XSA", DISTORTED, "", "as"],
            "Не знайшла «купити хліб». Видалити «aSXSA» (1 з 2)?",
        ),
        (
            "tasks_complete",
            "a s x s a",
            ["купити слона", "купити хліб", SOAP],
            "Не знайшла «купити слона», «купити хліб». Позначити «aSXSA» виконаною (1 з 2)?",
        ),
        (
            "tasks_delete",
            "Finanzamt Umsatzsteuer Mitte",
            ["x y z w q"],
            "Може, «Finanzamt Umsatzsteuer, Miete»? Видалити її? Не знайшла «x y z w q».",
        ),
        ("tasks_delete", "таски", [SOAP], "Видалити задачу «Купити мило»?"),
        ("tasks_delete", SOAP, [POTATO, "купити мило"], "Видалити «Купити мило» (1 з 2)?"),
        (
            "tasks_delete",
            DISTORTED,
            ["Купити слона", "AS XSA", "купити хліб", "Купити слона"],
            "Може, «Finanzamt Umsatzsteuer, Miete»? Видалити її (1 з 2)? "
            "Не знайшла «Купити слона», «купити хліб».",
        ),
    ]
    for name, title, others, expected in cases:
        names = Names(all_four())
        assert names.ask(name, title, *others).text == expected, (title, others)
        assert names.google.writes == [], (title, others)


def test_I3_repeat_appendix_only_for_an_open_same_title_task_outside_the_proposal_with_a_later_date() -> None:
    def after_yes(
        appear: list[TaskItem], *, due: date | None = NOV_1, complete: bool = False, old: bool = False
    ) -> str:
        names = Names(named(TaskItem("t-fin", FIN, due)))
        names.google.after[("complete_task" if complete else "delete_task", "t-fin")] = appear
        first = names.ask("tasks_complete" if complete else "tasks_delete", "Finanzamt")
        if old:
            names.strip("due")
        [text] = names.run(first, "так")
        return text

    # the next one: a day later, the same title in another case with spaces, the earliest of two later
    assert after_yes([TaskItem("t-2", FIN, date(2026, 11, 2))]) == (
        "Видалила «Finanzamt Umsatzsteuer, Miete». Це повторювана задача: Google поставив наступну — до 2 "
        "листопада. Щоб прибрати зовсім, попросіть допомогти вимкнути повтор у Google Tasks."
    )
    assert after_yes([TaskItem("t-2", "  finanzamt umsatzsteuer, MIETE ", DEC_1)]) == FIN_NEXT_DEC
    assert after_yes([TaskItem("t-3", FIN, JAN_1), TaskItem("t-2", FIN, DEC_1)]) == FIN_NEXT_DEC
    assert after_yes([TaskItem("t-fin", FIN, DEC_1)], complete=True) == f"{FIN_DONE} Наступна — до 1 грудня."
    # no next one
    assert after_yes([]) == FIN_DELETED
    assert after_yes([], complete=True) == FIN_DONE
    assert after_yes([TaskItem("t-2", FIN, date(2026, 10, 15))]) == FIN_DELETED  # earlier
    assert after_yes([TaskItem("t-2", FIN, NOV_1)]) == FIN_DELETED  # the same date
    assert after_yes([TaskItem("t-2", FIN)]) == FIN_DELETED  # no date
    assert after_yes([TaskItem("t-2", "Finanzamt Umsatzsteuer", DEC_1)]) == FIN_DELETED  # another title
    assert after_yes([TaskItem("t-2", FIN, DEC_1)], due=None) == FIN_DELETED  # the element has no date
    assert after_yes([TaskItem("t-2", FIN, DEC_1)], old=True) == FIN_DELETED  # the element has no `due` key

    # a same-title task waiting in this proposal is not the next one; a third one is
    waiting = Names(named(TaskItem("t-a", FIN, NOV_1), TaskItem("t-b", FIN, DEC_1)))
    assert waiting.run(waiting.ask("tasks_delete", "Finanzamt"), "так", "так") == [
        "Видалила «Finanzamt Umsatzsteuer, Miete». Видалити «Finanzamt Umsatzsteuer, Miete» (2 з 2)?",
        FIN_DELETED,
    ]
    third = Names(named(TaskItem("t-a", FIN, NOV_1), TaskItem("t-b", FIN, DEC_1)))
    third.google.after[("delete_task", "t-a")] = [TaskItem("t-c", FIN, JAN_1)]
    assert third.run(third.ask("tasks_delete", "Finanzamt"), "так") == [
        "Видалила «Finanzamt Umsatzsteuer, Miete». Це повторювана задача: Google поставив наступну — до 1 "
        "січня. Щоб прибрати зовсім, попросіть допомогти вимкнути повтор у Google Tasks. Видалити «Finanzamt "
        "Umsatzsteuer, Miete» (2 з 2)?"
    ]


def test_I4_hint_is_in_the_last_reply_iff_every_guess_of_some_name_was_refused_by_no() -> None:
    hinted = f"{NOTHING} {HINT}"
    cases: list[tuple[tuple[str, ...], tuple[str, ...], list[str]]] = [
        ((DISTORTED,), ("ні",), [hinted]),
        ((DISTORTED,), ("так",), [FIN_DELETED]),
        ((DISTORTED,), ("стоп",), [NOTHING]),
        ((DISTORTED,), ("повтори", "ні"), [MAYBE_FIN, hinted]),
        ((DISTORTED, "Finanzamt Umsatzsteuer Mitte"), ("ні",), [hinted]),  # one task guessed for two names
        ((DISTORTED, "Купити слона"), ("ні",), [f"{NOTHING} Не знайшла «Купити слона». {HINT}"]),
        ((POTATO, "Купити слона"), ("ні",), [f"{NOTHING} Не знайшла «Купити слона»."]),  # no guess
        (
            (DISTORTED, POTATO),
            ("повтори", "ні", "повтори", "так"),
            [
                "Може, «Finanzamt Umsatzsteuer, Miete»? Видалити її (1 з 2)?",
                "Видалити «Купити бульбу» (2 з 2)?",
                "Видалити «Купити бульбу» (2 з 2)?",
                f"Видалила «Купити бульбу». {HINT}",
            ],
        ),
        ((DISTORTED, POTATO), ("ні", "стоп"), ["Видалити «Купити бульбу» (2 з 2)?", hinted]),
        (
            (DISTORTED, POTATO),
            ("так", "ні"),
            [
                "Видалила «Finanzamt Umsatzsteuer, Miete». Видалити «Купити бульбу» (2 з 2)?",
                "Добре, «Купити бульбу» лишаю.",
            ],
        ),
        (
            (POTATO, DISTORTED),
            ("так", "ні"),
            [
                "Видалила «Купити бульбу». Може, «Finanzamt Umsatzsteuer, Miete»? Видалити її (2 з 2)?",
                f"Добре, «Finanzamt Umsatzsteuer, Miete» лишаю. {HINT}",
            ],
        ),
        (
            (POTATO, DISTORTED),
            ("ні", "так"),
            ["Може, «Finanzamt Umsatzsteuer, Miete»? Видалити її (2 з 2)?", FIN_DELETED],
        ),
    ]
    for said_names, said, expected in cases:
        names = Names(all_four())
        first = names.ask("tasks_delete", *said_names)
        assert HINT not in first.text, said_names
        assert names.run(first, *said) == expected, (said_names, said)

    # two guesses of one name: «ні» on the first asked, «стоп» on the other — not every guess refused
    meds = Names(named(TaskItem("t-m1", MEDS), TaskItem("t-m2", MEDS_DAD)))
    texts = meds.run(meds.ask("tasks_delete", "Купити ліки мамі"), "ні", "стоп")
    assert len(texts) == 2 and HINT not in texts[0], texts
    assert texts[1] == NOTHING, texts

    # four elements of three names: both guesses of «Купити ліки мамі» refused, the rest «так»
    def four() -> NamedWork:
        return named(
            TaskItem("t-m1", MEDS),
            TaskItem("t-m2", MEDS_DAD),
            TaskItem("t-asx", ASXSA),
            TaskItem("t-fin", FIN, NOV_1),
        )

    plans: list[tuple[dict[str, str], str]] = [
        ({MEDS: "ні", MEDS_DAD: "ні", ASXSA: "так", FIN: "так"}, f"{FIN_DELETED} {HINT}"),
        (
            {MEDS: "так", MEDS_DAD: "ні", ASXSA: "ні", FIN: "ні"},
            f"Добре, «Finanzamt Umsatzsteuer, Miete» лишаю. {HINT}",
        ),
        ({MEDS: "ні", MEDS_DAD: "так", ASXSA: "так", FIN: "так"}, FIN_DELETED),
    ]
    for plan, last in plans:
        names = Names(four())
        first = names.ask("tasks_delete", "Купити ліки мамі", "AS XSA", DISTORTED)
        assert HINT not in first.text, plan
        steps = names.answer_by_title(first, plan)
        assert [title for title, _ in steps][2:] == [ASXSA, FIN], (plan, steps)
        assert all(HINT not in text for _, text in steps[:-1]), (plan, steps)
        assert steps[-1][1] == last, (plan, steps)
