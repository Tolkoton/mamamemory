"""Disputed contract tests of rename-core (f11 S1): each one takes a reading of a line the contract lets two
ways, named by its question id; sealed after the slice planner answers.

Written by the slice tester from the sealed contract `.engine/slices/rename-core.md`, without the code.
"""

from tests.rename_contract_world import (
    TODAY_SOURCE,
    YES_NO,
    App,
    Ev,
    Google,
    berlin,
    context,
    exchange,
    question_of,
    run_rename,
    shown_card,
)


def test_q1_two_rows_at_the_time_one_without_row_id_asks_about_the_one_with_it() -> None:
    """Superseded by name-by-time (f11 S2): only rows with a row_id are candidates."""
    google = Google(events=[Ev("e-yoga", "Йога", berlin(16), berlin(17))])
    card = exchange(TODAY_SOURCE, ("16:00", "Йога", "e-yoga"), ("16:00", "Нагадування", None))
    result = run_rename(context(google, [card]), at_time="16:00", append="килимок")
    assert result.reply is not None
    assert result.reply.text == "Змінити назву «Йога» на «Йога, килимок»?", result
    assert result.reply.question is not None and result.reply.question.kind == "action"
    assert result.reply.choices == YES_NO
    assert google.writes == []


def test_q2_no_rename_to_a_lowercase_y_capitalises_its_first_letter() -> None:
    google = Google(events=[Ev("e-yoga", "Йога", berlin(16), berlin(17))])
    app = App(google)
    day = app.say("що в мене сьогодні?", ("calendar_list", {"period": "today"}))
    asked = app.say("допиши до таски на 16:00 килимок", ("rename", {"at_time": "16:00", "append": "килимок"}))
    got = app.say("ні, перейменуй на пілатес з Lutz", reply_to=question_of(asked), shown=shown_card(day))
    assert got["text"] == "Змінити назву «Йога» на «Пілатес з Lutz»?"
    assert got["choices"] == YES_NO
