"""Contract tests of name-by-time (f11 S2): Seams 1–17 (13b, 15b–15f), I1–I5, by the slice tester.

Written from the sealed contract `.engine/slices/name-by-time.md` and the public signatures, without the code
(catch-up: the code exists). The world is `tests/name_by_time_contract_world.py`: Monday 30 November 2026
starts the current week; cards are the real `schedule.agenda_card` stored by the real `recent.remember`.
Every expected text, date and id is written by hand from the contract.
"""

from datetime import date
from typing import Any

import requests

from mamamemory.integrations.google_work import TaskItem
from mamamemory.replies import CANNOT_TEXT
from mamamemory.tools import Choice, NotFound, Row, ToolResult, _shown_card, resolve_by_time
from tests.name_by_time_contract_world import (
    BERLIN,
    NOW_MON,
    NOW_TUE,
    NOW_WED,
    SHOWN_MON,
    SHOWN_TUE,
    SHOWN_WED,
    YES_NO,
    CApp,
    CGoogle,
    card_reply,
    context,
    ev,
    hand_card,
    local,
    plain,
    remember,
    shown,
    utc,
)
from tests.rename_contract_world import Body, question_of, tool
from tests.test_one_task_google_work import Answer
from tests.test_one_task_google_work import work as http_work

NO_PLAN_16 = "Не бачу вище плану з 16:00. Спитайте «що в мене сьогодні?» і скажіть ще раз."
NO_PLAN_9 = "Не бачу вище плану з 9:00. Спитайте «що в мене сьогодні?» і скажіть ще раз."
EMPTY_AT_16 = (
    "У плані вище о 16:00 нічого немає. Скажіть усе ще раз із назвою, наприклад: «допиши до Standup нотатки»."
)
EMPTY_AT_15 = (
    "У плані вище о 15:00 нічого немає. Скажіть усе ще раз із назвою, наприклад: «допиши до Standup нотатки»."
)
EMPTY_AT_9 = (
    "У плані вище о 9:00 нічого немає. Скажіть усе ще раз із назвою, наприклад: «допиши до Standup нотатки»."
)

WEEK_HAND_START = "2026-11-30T09:00:00+01:00"
WEEK_HAND_END = "2026-12-07T00:00:00+01:00"
MONDAY = "Понеділок, 30 листопада"
TUESDAY = "Вівторок, 1 грудня"
WEDNESDAY = "Середа, 2 грудня"


def standup_mon_wed(recurring: bool = False) -> CGoogle:
    """«Standup» at 16:00 on Monday 30 November and Wednesday 2 December."""
    return CGoogle(
        events=[
            ev("e-mon", "Standup", 11, 30, 16, recurring=recurring),
            ev("e-wed", "Standup", 12, 2, 16, recurring=recurring),
        ]
    )


def standup_mon_wed_fri(recurring: bool = False) -> CGoogle:
    google = standup_mon_wed(recurring)
    google.events.append(ev("e-fri", "Standup", 12, 4, 16, recurring=recurring))
    return google


def app_with_card(google: CGoogle, kind: str, at: Any, now: Any) -> CApp:
    """The app at `now` whose conversation already holds the card of `kind` shown at `at`."""
    app = CApp(google, now=now)
    remember(app.store, app.conversation, card_reply(google, kind, at), at)
    return app


def say_rename(app: CApp, at_time: str = "16:00", append: str = "нотатки", **extra: str) -> Body:
    return app.say(
        f"допиши до таски на {at_time} {append}", ("rename", {"at_time": at_time, "append": append, **extra})
    )


def run(google: CGoogle, exchanges: list[dict[str, Any]], now: Any, **args: str) -> ToolResult:
    return tool("rename").run(context(google, exchanges, now), dict(args))


def assert_no_question(result: ToolResult, text: str) -> None:
    assert result.reply is not None, result
    assert result.reply.text == text, result
    assert result.reply.question is None, result


def assert_question(result: ToolResult, text: str, choices: list[str]) -> None:
    assert result.reply is not None, result
    assert result.reply.text == text, result
    assert result.reply.question is not None and result.reply.question.kind == "action", result
    assert result.reply.choices == choices, result


# ------------------------------------------------------------------ Seam 1: the week, today among the days


def test_seam1_week_card_with_today_among_days_asks_about_todays_row_without_a_choice() -> None:
    google = standup_mon_wed_fri(recurring=True)
    app = app_with_card(google, "week", SHOWN_MON, NOW_WED)
    asked = say_rename(app)
    assert (
        asked["text"] == "Змінити назву лише цього разу (сьогодні, 16:00): «Standup» на «Standup, нотатки»?"
    )
    assert asked["choices"] == YES_NO
    assert google.writes == []

    done = app.answer(question_of(asked), "так")
    assert done["text"] == "Змінила назву (сьогодні, лише цього разу): «Standup, нотатки»."
    assert google.writes == [("patch_event", "e-wed", "Standup, нотатки")]


# ------------------------------------------------------------------ Seam 2: two days, neither today


def test_seam2_two_days_not_today_is_a_choice_of_days_and_the_pressed_day_is_asked() -> None:
    google = standup_mon_wed()
    app = app_with_card(google, "week", SHOWN_MON, NOW_TUE)
    chosen = say_rename(app)
    assert chosen["text"] == "Котру: «Standup», понеділок, чи «Standup», середа?"
    assert chosen["choices"] == ["Standup, понеділок", "Standup, середа"]
    assert google.writes == []

    asked = app.answer(question_of(chosen), "Standup, середа")
    assert asked["text"] == "Змінити назву (середа, 16:00): «Standup» на «Standup, нотатки»?"
    assert asked["choices"] == YES_NO
    assert google.writes == []

    done = app.answer(question_of(asked), "так")
    assert done["text"] == "Змінила назву (середа): «Standup, нотатки»."
    assert google.writes == [("patch_event", "e-wed", "Standup, нотатки")]


# ------------------------------------------------------------------ Seam 3: the date across month and year


def test_seam3_week_row_date_across_month_and_year_comes_from_the_window() -> None:
    google = CGoogle(events=[ev("e-ny", "Тост", 1, 1, 16, year=2027)])
    card = _shown_card(shown(google, "week", local(12, 28, 9)))
    found = resolve_by_time(card, "16:00", "", utc(12, 28, 10), BERLIN)
    assert isinstance(found, Row), found
    assert found.row_id == "e-ny"
    assert found.date == date(2027, 1, 1)


# ------------------------------------------------------------------ Seam 4: a named day


def test_seam4_named_day_gives_that_days_row_even_when_today_is_among_the_days() -> None:
    card = _shown_card(shown(standup_mon_wed_fri(), "week", SHOWN_MON))
    found = resolve_by_time(card, "16:00", "2026-12-02", NOW_MON, BERLIN)
    assert found == Row("e-wed", date(2026, 12, 2), "середа, 16:00", "")


# ------------------------------------------------------------------ Seam 5: the texts of S5


def test_seam5_no_card_or_last_weeks_card_is_no_plan_and_nothing_at_the_time_is_empty_at() -> None:
    google = CGoogle(events=[ev("e-yoga", "Йога", 12, 2, 16), ev("e-old", "Йога", 11, 26, 16)])
    assert_no_question(
        run(google, [plain(), plain()], NOW_WED, at_time="16:00", append="килимок"), NO_PLAN_16
    )
    last_week = shown(google, "week", local(11, 25, 9))
    assert_no_question(run(google, last_week, NOW_WED, at_time="16:00", append="килимок"), NO_PLAN_16)
    today = shown(google, "today", SHOWN_WED)
    assert_no_question(run(google, today, NOW_WED, at_time="15:00", append="килимок"), EMPTY_AT_15)
    assert google.writes == []


# ------------------------------------------------------------------ Seam 6: one day, two rows


def test_seam6_one_day_two_rows_is_a_choice_of_titles_and_same_titles_are_first_and_second() -> None:
    google = CGoogle(events=[ev("e-a", "Аналіз", 12, 2, 16), ev("e-b", "Бюджет", 12, 2, 16)])
    app = app_with_card(google, "today", SHOWN_WED, NOW_WED)
    chosen = say_rename(app)
    assert chosen["text"] == "Котру: «Аналіз» чи «Бюджет»?"
    assert chosen["choices"] == ["Аналіз", "Бюджет"]
    asked = app.answer(question_of(chosen), "Бюджет")
    assert asked["text"] == "Змінити назву «Бюджет» на «Бюджет, нотатки»?"

    same = CGoogle(events=[ev("e-1", "Standup", 12, 2, 16), ev("e-2", "Standup", 12, 2, 16)])
    app = app_with_card(same, "today", SHOWN_WED, NOW_WED)
    chosen = say_rename(app)
    assert chosen["text"] == "Котру: першу чи другу?"
    assert chosen["choices"] == ["першу", "другу"]
    asked = app.answer(question_of(chosen), "другу")
    assert asked["text"] == "Змінити назву «Standup» на «Standup, нотатки»?"
    app.answer(question_of(asked), "так")
    assert same.writes == [("patch_event", "e-2", "Standup, нотатки")]
    assert google.writes == []


# ------------------------------------------------------------------ Seam 7: «На завтра»


def test_seam7_tomorrow_card_names_the_weekday_in_question_and_report() -> None:
    google = CGoogle(events=[ev("e-yoga", "Йога", 12, 3, 16)])
    app = app_with_card(google, "tomorrow", SHOWN_WED, NOW_WED)
    asked = say_rename(app, append="килимок")
    assert asked["text"] == "Змінити назву (четвер, 16:00): «Йога» на «Йога, килимок»?"
    assert asked["choices"] == YES_NO
    done = app.answer(question_of(asked), "так")
    assert done["text"] == "Змінила назву (четвер): «Йога, килимок»."
    assert google.writes == [("patch_event", "e-yoga", "Йога, килимок")]


# ------------------------------------------------------------------ Seam 8: three and more


def test_seam8_three_rows_at_the_time_is_exactly_cannot_text_and_nothing_written() -> None:
    week = CGoogle(
        events=[
            ev("e-mon", "Standup", 11, 30, 16),
            ev("e-wed", "Standup", 12, 2, 16),
            ev("e-thu", "Standup", 12, 3, 16),
        ]
    )
    assert_no_question(
        run(week, shown(week, "week", SHOWN_MON), NOW_TUE, at_time="16:00", append="x"), CANNOT_TEXT
    )
    day = CGoogle(events=[ev(f"e-{n}", f"Зустріч {n}", 12, 2, 16) for n in (1, 2, 3)])
    assert_no_question(
        run(day, shown(day, "today", SHOWN_WED), NOW_WED, at_time="16:00", append="x"), CANNOT_TEXT
    )
    assert week.writes == [] and day.writes == []


def test_seam8_resolve_gives_a_choice_of_any_count() -> None:
    week = CGoogle(
        events=[
            ev("e-mon", "Standup", 11, 30, 16),
            ev("e-wed", "Standup", 12, 2, 16),
            ev("e-thu", "Standup", 12, 3, 16),
        ]
    )
    found = resolve_by_time(_shown_card(shown(week, "week", SHOWN_MON)), "16:00", "", NOW_TUE, BERLIN)
    assert isinstance(found, Choice), found
    assert found.kind == "days"
    assert [r.row_id for r in found.rows] == ["e-mon", "e-wed", "e-thu"]
    assert found.missed == ""


# ------------------------------------------------------------------ Seam 9: «видали / перенеси» by time


def test_seam9_delete_or_move_named_by_time_under_a_card_writes_nothing() -> None:
    google = CGoogle(events=[ev("e-yoga", "Йога", 12, 2, 16)])
    app = app_with_card(google, "today", SHOWN_WED, NOW_WED)
    app.say("видали таску на 16:00", ("calendar_delete", {"title": "таску на 16:00"}))
    app.say(
        "перенеси таску на 16:00 на четвер",
        ("calendar_edit", {"title": "таску на 16:00", "new_day": "2026-12-03"}),
    )
    app.say("видали ту, що о 16:00")
    assert google.writes == []
    assert google.event("e-yoga").title == "Йога"


# ------------------------------------------------------------------ Seam 10: yesterday's card


def test_seam10_yesterdays_today_card_asks_with_the_weekday() -> None:
    google = CGoogle(events=[ev("e-yoga", "Йога", 12, 1, 16)])
    result = run(google, shown(google, "today", SHOWN_TUE), NOW_WED, at_time="16:00", append="килимок")
    assert_question(result, "Змінити назву (вівторок, 16:00): «Йога» на «Йога, килимок»?", YES_NO)
    assert google.writes == []


# ------------------------------------------------------------------ Seam 11: «другу» by voice


def test_seam11_second_by_voice_on_a_rows_choice_of_same_titles_asks_about_the_second_row() -> None:
    google = CGoogle(events=[ev("e-1", "Standup", 12, 2, 16), ev("e-2", "Standup", 12, 2, 16)])
    app = app_with_card(google, "today", SHOWN_WED, NOW_WED)
    chosen = say_rename(app)
    assert chosen["text"] == "Котру: першу чи другу?"
    asked = app.say("другу", reply_to=question_of(chosen))
    assert asked["text"] == "Змінити назву «Standup» на «Standup, нотатки»?"
    assert asked["choices"] == YES_NO
    assert google.writes == []
    app.answer(question_of(asked), "так")
    assert google.writes == [("patch_event", "e-2", "Standup, нотатки")]


# ------------------------------------------------------------------ Seam 12: the redrawn card


def test_seam12_redrawn_week_card_still_offers_the_recorded_monday() -> None:
    """Fixes today's behaviour; the Deferred item «зв'язати запис з перемальовуванням» replaces this test."""
    google = standup_mon_wed()
    app = app_with_card(google, "week", SHOWN_MON, NOW_TUE)
    redrawn = card_reply(google, "week", local(12, 1, 10))
    assert redrawn.card is not None
    chosen = app.say(
        "допиши до таски на 16:00 нотатки",
        ("rename", {"at_time": "16:00", "append": "нотатки"}),
        shown=[{"card_id": "c1", "source": redrawn.card.source}],
    )
    assert chosen["text"] == "Котру: «Standup», понеділок, чи «Standup», середа?"
    assert chosen["choices"] == ["Standup, понеділок", "Standup, середа"]
    assert google.writes == []


# ------------------------------------------------------------------ Seam 13: last week's card


def test_seam13_a_card_whose_window_ended_before_this_monday_is_no_plan() -> None:
    google = CGoogle(
        events=[
            ev("e-last", "Standup", 11, 25, 16),
            ev("e-sun", "Йога", 11, 29, 16),
            ev("e-wed", "Standup", 12, 2, 16),
        ]
    )
    last_week = _shown_card(shown(google, "week", local(11, 25, 9)))
    assert resolve_by_time(last_week, "16:00", "", NOW_WED, BERLIN) == NotFound(NO_PLAN_16)
    sunday = _shown_card(shown(google, "today", local(11, 29, 9)))
    assert resolve_by_time(sunday, "16:00", "", NOW_MON, BERLIN) == NotFound(NO_PLAN_16)
    # last week's «На наступний тиждень» ends next Monday: it is this week's live card
    next_week = _shown_card(shown(google, "next_week", local(11, 25, 9)))
    assert resolve_by_time(next_week, "16:00", "", NOW_WED, BERLIN) == Row(
        "e-wed", date(2026, 12, 2), "сьогодні, 16:00", ""
    )


def test_seam13b_last_weeks_card_with_untimed_tasks_is_no_plan_not_empty_at() -> None:
    google = CGoogle(events=[ev("e-old", "Лікар", 11, 26, 15)])
    exchanges = shown(google, "week", local(11, 25, 9), tasks=[TaskItem("t-1", "Ліки", date(2026, 11, 27))])
    card = _shown_card(exchanges)
    assert card is not None
    assert any(s.get("heading") == "Задачі без часу" for s in card["sections"]), card
    assert resolve_by_time(card, "16:00", "", NOW_WED, BERLIN) == NotFound(NO_PLAN_16)
    assert_no_question(run(google, exchanges, NOW_WED, at_time="16:00", append="x"), NO_PLAN_16)


# ------------------------------------------------------------------ Seam 14: a morning hour


def test_seam14_morning_hour_with_or_without_leading_zero_is_the_same_row_and_texts_say_9_00() -> None:
    google = CGoogle(events=[ev("e-m", "Зарядка", 12, 2, 9)])
    card = _shown_card(shown(google, "today", local(12, 2, 8)))
    expected = Row("e-m", date(2026, 12, 2), None, "")
    assert resolve_by_time(card, "9:00", "", NOW_WED, BERLIN) == expected
    assert resolve_by_time(card, "09:00", "", NOW_WED, BERLIN) == expected
    assert resolve_by_time(None, "09:00", "", NOW_WED, BERLIN) == NotFound(NO_PLAN_9)
    other = _shown_card(shown(CGoogle(events=[ev("e-x", "Обід", 12, 2, 13)]), "today", local(12, 2, 8)))
    assert resolve_by_time(other, "09:00", "", NOW_WED, BERLIN) == NotFound(EMPTY_AT_9)
    assert resolve_by_time(other, "9:00", "", NOW_WED, BERLIN) == NotFound(EMPTY_AT_9)


# ------------------------------------------------------------------ Seam 15: a named day without a row


def test_seam15_named_day_without_a_row_says_so_before_the_choice_of_days() -> None:
    google = standup_mon_wed()
    result = run(
        google, shown(google, "week", SHOWN_MON), NOW_TUE, at_time="16:00", day="2026-12-03", append="нотатки"
    )
    assert_question(
        result,
        "У четвер о 16:00 нічого немає. Котру: «Standup», понеділок, чи «Standup», середа?",
        ["Standup, понеділок", "Standup, середа"],
    )
    assert google.writes == []


def test_seam15_a_named_past_day_gives_its_row_whatever_date_the_model_gave() -> None:
    card = _shown_card(shown(standup_mon_wed(), "week", SHOWN_MON))
    monday = Row("e-mon", date(2026, 11, 30), "понеділок, 16:00", "")
    assert resolve_by_time(card, "16:00", "2026-11-30", NOW_WED, BERLIN) == monday
    assert resolve_by_time(card, "16:00", "2026-12-07", NOW_WED, BERLIN) == monday


def test_seam15b_rows_without_row_id_are_cannot_text_never_empty_at_nor_another_day() -> None:
    lone = hand_card(
        "На сьогодні",
        "2026-12-02T09:00:00+01:00",
        "2026-12-03T00:00:00+01:00",
        [(None, [("16:00", "Йога", None)])],
    )
    assert resolve_by_time(lone["card"], "16:00", "", NOW_WED, BERLIN) == NotFound(CANNOT_TEXT)

    week = hand_card(
        "На цей тиждень",
        WEEK_HAND_START,
        WEEK_HAND_END,
        [(MONDAY, [("16:00", "Standup", "e-mon")]), (WEDNESDAY, [("16:00", "Standup", None)])],
    )
    assert resolve_by_time(week["card"], "16:00", "2026-12-02", NOW_TUE, BERLIN) == NotFound(CANNOT_TEXT)

    mixed = hand_card(
        "На цей тиждень",
        WEEK_HAND_START,
        WEEK_HAND_END,
        [(TUESDAY, [("16:00", "Нагадування", None)]), (WEDNESDAY, [("16:00", "Standup", "e-wed")])],
    )
    assert resolve_by_time(mixed["card"], "16:00", "", NOW_TUE, BERLIN) == Row(
        "e-wed", date(2026, 12, 2), "середа, 16:00", ""
    )
    google = CGoogle(events=[ev("e-wed", "Standup", 12, 2, 16)])
    result = run(google, [mixed], NOW_TUE, at_time="16:00", append="нотатки")
    assert_question(result, "Змінити назву (середа, 16:00): «Standup» на «Standup, нотатки»?", YES_NO)


def test_seam15c_named_day_missing_on_a_today_card_names_today_in_the_question() -> None:
    google = CGoogle(events=[ev("e-z", "Зустріч", 12, 1, 16)])
    result = run(
        google,
        shown(google, "today", SHOWN_TUE),
        NOW_TUE,
        at_time="16:00",
        day="2026-12-02",
        append="нотатки",
    )
    assert_question(
        result,
        "У середу о 16:00 нічого немає. Змінити назву (сьогодні, 16:00): «Зустріч» на «Зустріч, нотатки»?",
        YES_NO,
    )
    assert google.writes == []


def test_seam15d_named_day_missing_before_a_rows_choice_then_the_question_names_today() -> None:
    google = CGoogle(events=[ev("e-a", "Аналіз", 12, 1, 16), ev("e-b", "Бюджет", 12, 1, 16)])
    app = app_with_card(google, "today", SHOWN_TUE, NOW_TUE)
    chosen = say_rename(app, day="2026-12-02")
    assert chosen["text"] == "У середу о 16:00 нічого немає. Котру: «Аналіз» чи «Бюджет»?"
    assert chosen["choices"] == ["Аналіз", "Бюджет"]
    asked = app.answer(question_of(chosen), "Аналіз")
    assert asked["text"] == "Змінити назву (сьогодні, 16:00): «Аналіз» на «Аналіз, нотатки»?"
    assert google.writes == []


def test_seam15e_the_repeated_question_has_no_missed_day() -> None:
    google = CGoogle(events=[ev("e-z", "Зустріч", 12, 1, 16)])
    app = app_with_card(google, "today", SHOWN_TUE, NOW_TUE)
    asked = say_rename(app, day="2026-12-02")
    assert asked["text"] == (
        "У середу о 16:00 нічого немає. Змінити назву (сьогодні, 16:00): «Зустріч» на «Зустріч, нотатки»?"
    )
    again = app.say("повтори", reply_to=question_of(asked))
    assert again["text"] == "Змінити назву (сьогодні, 16:00): «Зустріч» на «Зустріч, нотатки»?"
    assert google.writes == []


def test_seam15f_three_rows_and_a_missed_day_is_exactly_cannot_text() -> None:
    google = CGoogle(
        events=[
            ev("e-mon", "Standup", 11, 30, 16),
            ev("e-wed", "Standup", 12, 2, 16),
            ev("e-thu", "Standup", 12, 3, 16),
        ]
    )
    result = run(
        google, shown(google, "week", SHOWN_MON), NOW_TUE, at_time="16:00", day="2026-12-06", append="x"
    )
    assert_no_question(result, CANNOT_TEXT)
    assert google.writes == []


# ------------------------------------------------------------------ Seam 16: the newest of three


def test_seam16_rows_come_from_the_newest_card_and_a_card_four_exchanges_back_is_no_plan() -> None:
    google = CGoogle(events=[ev("e-wed", "Standup", 12, 2, 16), ev("e-yoga", "Йога", 12, 2, 16)])
    week = shown(CGoogle(events=[ev("e-wed", "Standup", 12, 2, 16)]), "week", SHOWN_MON)[0]
    today = shown(CGoogle(events=[ev("e-yoga", "Йога", 12, 2, 16)]), "today", SHOWN_WED)[0]
    result = run(google, [week, plain(), today], NOW_WED, at_time="16:00", append="килимок")
    assert_question(result, "Змінити назву «Йога» на «Йога, килимок»?", YES_NO)

    far = run(google, [today, plain(), plain(), plain()], NOW_WED, at_time="16:00", append="килимок")
    assert_no_question(far, NO_PLAN_16)
    assert google.writes == []


# ------------------------------------------------------------------ Seam 17: an event deleted after the card


def test_seam17_cancelled_event_at_the_question_is_cannot_text_and_nothing_written() -> None:
    google = CGoogle(events=[ev("e-yoga", "Йога", 12, 2, 16)], cancelled={"e-yoga"})
    assert_no_question(
        run(google, shown(google, "today", SHOWN_WED), NOW_WED, at_time="16:00", append="килимок"),
        CANNOT_TEXT,
    )
    pair = standup_mon_wed()
    pair.cancelled.add("e-wed")
    assert_no_question(
        run(pair, shown(pair, "week", SHOWN_MON), NOW_TUE, at_time="16:00", append="x"), CANNOT_TEXT
    )
    assert google.writes == [] and pair.writes == []


def test_seam17_cancelled_between_the_question_and_yes_is_already_gone() -> None:
    google = CGoogle(events=[ev("e-yoga", "Йога", 12, 2, 16)])
    app = app_with_card(google, "today", SHOWN_WED, NOW_WED)
    asked = say_rename(app, append="килимок")
    assert asked["text"] == "Змінити назву «Йога» на «Йога, килимок»?"
    google.cancelled.add("e-yoga")
    done = app.answer(question_of(asked), "так")
    assert done["text"] == "Вже немає «Йога»."
    assert google.writes == []


def test_seam17_get_event_answered_with_status_cancelled_is_a_cancelled_event() -> None:
    def answering(status: str) -> Any:
        def route(request: requests.PreparedRequest) -> Answer:
            return 200, {
                "id": "e-yoga",
                "status": status,
                "summary": "Йога",
                "start": {"dateTime": "2026-12-02T16:00:00+01:00"},
                "end": {"dateTime": "2026-12-02T17:00:00+01:00"},
            }

        return route

    calendar, _ = http_work(answering("cancelled"))
    gone = calendar.get_event("e-yoga")
    assert gone is not None and gone.cancelled is True
    calendar, _ = http_work(answering("confirmed"))
    live = calendar.get_event("e-yoga")
    assert live is not None and live.cancelled is False


# ------------------------------------------------------------------ the rest of the seam


def test_todays_rows_are_preferred_and_two_of_them_are_a_rows_choice() -> None:
    google = CGoogle(
        events=[
            ev("e-mon", "Standup", 11, 30, 16),
            ev("e-a", "Аналіз", 12, 2, 16),
            ev("e-b", "Бюджет", 12, 2, 16),
        ]
    )
    found = resolve_by_time(_shown_card(shown(google, "week", SHOWN_MON)), "16:00", "", NOW_WED, BERLIN)
    assert isinstance(found, Choice), found
    assert found.kind == "rows"
    assert [r.row_id for r in found.rows] == ["e-a", "e-b"]


def test_day_card_row_date_is_the_date_of_source_start_in_the_zone() -> None:
    late = hand_card(
        "На сьогодні",
        "2026-12-02T00:30:00+02:00",
        "2026-12-03T00:00:00+02:00",
        [(None, [("16:00", "Йога", "e-yoga")])],
    )
    assert resolve_by_time(late["card"], "16:00", "", NOW_WED, BERLIN) == Row(
        "e-yoga", date(2026, 12, 1), "вівторок, 16:00", ""
    )


def test_todays_row_of_a_today_card_has_no_day_label_and_the_question_of_s1() -> None:
    google = CGoogle(events=[ev("e-yoga", "Йога", 12, 2, 16)])
    exchanges = shown(google, "today", SHOWN_WED)
    assert resolve_by_time(_shown_card(exchanges), "16:00", "", NOW_WED, BERLIN) == Row(
        "e-yoga", date(2026, 12, 2), None, ""
    )
    result = run(google, exchanges, NOW_WED, at_time="16:00", append="килимок")
    assert_question(result, "Змінити назву «Йога» на «Йога, килимок»?", YES_NO)


def test_a_row_whose_event_is_gone_at_the_question_is_cannot_text() -> None:
    google = CGoogle(events=[ev("e-yoga", "Йога", 12, 2, 16)])
    exchanges = shown(google, "today", SHOWN_WED)
    google.gone.add("e-yoga")
    assert_no_question(run(google, exchanges, NOW_WED, at_time="16:00", append="x"), CANNOT_TEXT)
    pair = standup_mon_wed()
    week = shown(pair, "week", SHOWN_MON)
    pair.gone.add("e-mon")
    assert_no_question(run(pair, week, NOW_TUE, at_time="16:00", append="x"), CANNOT_TEXT)
    assert google.writes == [] and pair.writes == []


def test_next_week_card_choice_names_weekdays_and_the_pressed_one_is_written() -> None:
    google = CGoogle(events=[ev("e-tue", "перевірка", 12, 8, 15), ev("e-thu", "перевірка", 12, 10, 15)])
    app = app_with_card(google, "next_week", SHOWN_WED, NOW_WED)
    chosen = say_rename(app, at_time="15:00", append="тест")
    assert chosen["text"] == "Котру: «перевірка», вівторок, чи «перевірка», четвер?"
    assert chosen["choices"] == ["перевірка, вівторок", "перевірка, четвер"]
    asked = app.answer(question_of(chosen), "перевірка, четвер")
    assert asked["text"] == "Змінити назву (четвер, 15:00): «перевірка» на «перевірка, тест»?"
    done = app.answer(question_of(asked), "так")
    assert done["text"] == "Змінила назву (четвер): «перевірка, тест»."
    assert google.writes == [("patch_event", "e-thu", "перевірка, тест")]


def test_rename_description_carries_the_q4_sentence() -> None:
    assert (
        "Only when she names the item by a time that is on several days of a week plan: still call it with "
        "at_time (and day only if she said one), the app picks the row or asks which."
    ) in tool("rename").description


# ------------------------------------------------------------------ invariants


def test_I1_the_title_changes_only_in_the_named_or_chosen_row_and_only_after_yes() -> None:
    # a) the named day has the row: that row, after «так» only («ні» writes nothing)
    google = standup_mon_wed_fri()
    google.events.append(ev("e-doc", "Лікар", 12, 2, 15))
    app = app_with_card(google, "week", SHOWN_MON, NOW_MON)
    asked = say_rename(app, day="2026-12-02")
    assert asked["text"] == "Змінити назву (середа, 16:00): «Standup» на «Standup, нотатки»?"
    app.answer(question_of(asked), "ні")
    assert google.writes == []
    asked = say_rename(app, day="2026-12-02")
    app.answer(question_of(asked), "так")
    assert google.writes == [("patch_event", "e-wed", "Standup, нотатки")]

    # b) a choice: only the pressed row, after «так»
    pair = standup_mon_wed()
    app = app_with_card(pair, "week", SHOWN_MON, NOW_TUE)
    chosen = say_rename(app)
    asked = app.answer(question_of(chosen), "Standup, понеділок")
    assert pair.writes == []
    app.answer(question_of(asked), "так")
    assert pair.writes == [("patch_event", "e-mon", "Standup, нотатки")]

    # c) the named day's row has no row_id, another day's has: no other day, nothing written
    loose = CGoogle(events=[ev("e-mon", "Standup", 11, 30, 16)])
    week = hand_card(
        "На цей тиждень",
        WEEK_HAND_START,
        WEEK_HAND_END,
        [(MONDAY, [("16:00", "Standup", "e-mon")]), (WEDNESDAY, [("16:00", "Standup", None)])],
    )
    assert_no_question(
        run(loose, [week], NOW_TUE, at_time="16:00", day="2026-12-02", append="нотатки"), CANNOT_TEXT
    )
    assert loose.writes == []


def test_I2_a_week_rows_date_is_the_date_in_its_section_heading() -> None:
    # across the month and the year
    year_end = _shown_card(
        shown(CGoogle(events=[ev("e-ny", "Тост", 1, 1, 16, year=2027)]), "week", local(12, 28, 9))
    )
    found = resolve_by_time(year_end, "16:00", "", utc(12, 28, 10), BERLIN)
    assert isinstance(found, Row) and (found.row_id, found.date) == ("e-ny", date(2027, 1, 1)), found

    # sections not on consecutive days (not the order of the sections); the month changes inside the week
    sparse = CGoogle(
        events=[
            ev("e-tue", "Пошта", 12, 1, 11),
            ev("e-thu", "Банк", 12, 3, 12),
            ev("e-sat", "Ринок", 12, 5, 13),
        ]
    )
    card = _shown_card(shown(sparse, "week", SHOWN_MON))
    for at_time, row_id, day in (("11:00", "e-tue", 1), ("12:00", "e-thu", 3), ("13:00", "e-sat", 5)):
        found = resolve_by_time(card, at_time, "", NOW_MON, BERLIN)
        assert isinstance(found, Row) and (found.row_id, found.date) == (row_id, date(2026, 12, day)), found

    # an event begun before the window stands under the first day: its date is that section's
    begun = CGoogle(events=[ev("e-long", "Конференція", 11, 29, 16)])
    begun.events[0].end = utc(12, 1, 18)
    card = _shown_card(shown(begun, "week", SHOWN_MON))
    assert card is not None
    rows = [r for s in card["sections"] for r in s["rows"] if r.get("row_id") == "e-long"]
    assert len(rows) == 1 and rows[0]["time"], card
    found = resolve_by_time(card, rows[0]["time"], "", NOW_WED, BERLIN)
    assert isinstance(found, Row) and (found.row_id, found.date) == ("e-long", date(2026, 11, 30)), found


def test_I3_empty_at_only_when_the_card_has_no_row_at_that_time() -> None:
    week = _shown_card(shown(standup_mon_wed(), "week", SHOWN_MON))
    # the day filter leaves none: the missed day, not EMPTY_AT
    found = resolve_by_time(week, "16:00", "2026-12-03", NOW_TUE, BERLIN)
    assert isinstance(found, Choice) and found.missed == "У четвер о 16:00 нічого немає. ", found
    # the row_id filter leaves none: CANNOT_TEXT, not EMPTY_AT
    bare = hand_card(
        "На цей тиждень", WEEK_HAND_START, WEEK_HAND_END, [(WEDNESDAY, [("16:00", "Standup", None)])]
    )
    assert resolve_by_time(bare["card"], "16:00", "", NOW_TUE, BERLIN) == NotFound(CANNOT_TEXT)
    assert resolve_by_time(bare["card"], "16:00", "2026-12-03", NOW_TUE, BERLIN) == NotFound(CANNOT_TEXT)
    # «9:00» against the row 09:00, with a missed day too
    morning = _shown_card(shown(CGoogle(events=[ev("e-m", "Зарядка", 12, 2, 9)]), "today", local(12, 2, 8)))
    found = resolve_by_time(morning, "9:00", "2026-12-03", NOW_WED, BERLIN)
    assert (
        isinstance(found, Row) and found.row_id == "e-m" and found.missed == "У четвер о 9:00 нічого немає. "
    )
    # no row at the time at all: EMPTY_AT, whatever the day, even with a row at 16:30
    half = _shown_card(shown(CGoogle(events=[ev("e-h", "Обід", 12, 2, 13)]), "today", SHOWN_WED))
    assert resolve_by_time(half, "16:00", "", NOW_WED, BERLIN) == NotFound(EMPTY_AT_16)
    assert resolve_by_time(half, "16:00", "2026-12-03", NOW_WED, BERLIN) == NotFound(EMPTY_AT_16)
    assert resolve_by_time(week, "15:00", "2026-11-30", NOW_TUE, BERLIN) == NotFound(EMPTY_AT_15)


def test_I4_rows_come_only_from_the_newest_agenda_card_of_the_last_three_exchanges() -> None:
    week = shown(standup_mon_wed(), "week", SHOWN_MON)[0]
    today = shown(CGoogle(events=[ev("e-yoga", "Йога", 12, 2, 16)]), "today", SHOWN_WED)[0]
    assert _shown_card([week, today, plain()]) == today["card"]
    assert _shown_card([today, week]) == week["card"]
    assert _shown_card([plain(), week, plain(), plain()]) == week["card"]
    assert _shown_card([week, plain(), plain(), plain()]) is None
    assert _shown_card([today, plain(), plain(), plain()]) is None
    assert _shown_card([]) is None
    tasks_card = {
        "said": "які задачі?",
        "answered": "Задачі",
        "at": "2026-12-02T09:00:00+01:00",
        "card": {
            "source": {
                "kind": "agenda",
                "start": WEEK_HAND_START,
                "end": WEEK_HAND_END,
                "title": "Задачі в списку",
            },
            "sections": [{"heading": None, "rows": [{"time": "16:00", "title": "Ліки", "row_id": "t-1"}]}],
        },
    }
    assert _shown_card([today, tasks_card]) == today["card"]
    found = resolve_by_time(_shown_card([week, plain(), today]), "16:00", "", NOW_WED, BERLIN)
    assert found == Row("e-yoga", date(2026, 12, 2), None, "")


def test_I5_a_named_day_without_a_row_starts_the_answer_and_the_question_names_the_rows_day() -> None:
    # «На сьогодні», its row today, another day named
    google = CGoogle(events=[ev("e-yoga", "Йога", 12, 2, 16, recurring=True)])
    result = run(
        google,
        shown(google, "today", SHOWN_WED),
        NOW_WED,
        at_time="16:00",
        day="2026-12-06",
        append="килимок",
    )
    assert_question(
        result,
        "У неділю о 16:00 нічого немає. "
        "Змінити назву лише цього разу (сьогодні, 16:00): «Йога» на «Йога, килимок»?",
        YES_NO,
    )
    # a morning row, the time said without a zero
    morning = CGoogle(events=[ev("e-m", "Зарядка", 12, 2, 9)])
    result = run(
        morning,
        shown(morning, "today", local(12, 2, 8)),
        NOW_WED,
        at_time="9:00",
        day="2026-12-03",
        append="x",
    )
    assert result.reply is not None and result.reply.question is not None, result
    assert result.reply.text.startswith("У четвер о 9:00 нічого немає. Змінити назву (сьогодні, "), result
    # a week: a choice of two days, then the question names the pressed day
    pair = standup_mon_wed()
    app = app_with_card(pair, "week", SHOWN_MON, NOW_TUE)
    chosen = say_rename(app, day="2026-12-03")
    assert (
        chosen["text"] == "У четвер о 16:00 нічого немає. Котру: «Standup», понеділок, чи «Standup», середа?"
    )
    asked = app.answer(question_of(chosen), "Standup, понеділок")
    assert asked["text"] == "Змінити назву (понеділок, 16:00): «Standup» на «Standup, нотатки»?"
    # a week: one row on another day than the named one
    single = CGoogle(events=[ev("e-wed", "Standup", 12, 2, 16)])
    result = run(
        single, shown(single, "week", SHOWN_MON), NOW_TUE, at_time="16:00", day="2026-11-30", append="нотатки"
    )
    assert_question(
        result,
        "У понеділок о 16:00 нічого немає. Змінити назву (середа, 16:00): «Standup» на «Standup, нотатки»?",
        YES_NO,
    )
    assert google.writes == [] and morning.writes == [] and pair.writes == [] and single.writes == []
