"""Contract tests of the slice when-answer-all: one answer gives times to every task it names, a bare clock
time is an answer — Seam 1–4, I1, I2.

Written by the slice tester from the sealed contract `.engine/slices/when-answer-all.md`, without the code.
`NOW` is Friday 20 November 2026, 12:35:41 Berlin (11:35:41Z, CET, UTC+1): the step of 15 minutes after it is
12:45 Berlin. Saturday 21 November 10:00 Berlin = 09:00Z. Every time below is written by hand in UTC.
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from mamamemory import planning
from mamamemory.config import DEFAULT_MODELS, ModelChoice
from mamamemory.replies import Question, Reply
from tests.add_simply_world import ask_hour, ask_when, local, utc, when, when_question
from tests.guide_world import plain
from tests.several_tasks_world import task
from tests.test_one_task_planning import shown
from tests.when_answer_all_world import (
    BREAD,
    CALL,
    LUZ,
    MAIL,
    NAMED_OUTSIDE,
    NOT_ACTUAL,
    NOW,
    OWNERS_ANSWER,
    REPORT,
    SATURDAY,
    SUNDAY,
    TODAY,
    AnswerAll,
    answer,
    answer_all,
    asking,
    owners_answer,
    plan_of,
    row,
    three_today,
    unplaced,
    written,
)

SAT_TEN = "2026-11-21T10:00"
WHEN_ALL_FIELDS = {"is_answer", "day", "start_local", "end_local", "from_now", "others"}
ROW_FIELDS = {"task_id", "day", "start_local", "end_local", "from_now"}
EXAMPLE = "Скажіть день і годину, наприклад «у п'ятницю о десятій»."
"""when-exits, Seam step 3: the first answer with no time."""


def past_today(hhmm: str, title: str) -> str:
    """when-exits, Seam step 5: a time today that is already past."""
    return f"{hhmm} сьогодні вже минула. На коли «{title}»?"


def asked_about(w: AnswerAll, *spoken: dict[str, Any], title: str, now: datetime = NOW) -> Question:
    """`start` with the tasks the model parses; the when question is about `title`."""
    return asking(w.add(*spoken, text="додай задачі", now=now), w, title)


def is_array(prop: Any) -> bool:
    kind = prop.get("type") if isinstance(prop, dict) else None
    return kind == "array" or (isinstance(kind, list) and "array" in kind)


# ------------------------------------------------------------------ Seam 1: `clock_time`


def test_seam1_clock_time_reads_an_unambiguous_hour_that_is_the_whole_phrase() -> None:
    table = {
        "12:30": (12, 30),
        "о 12:30": (12, 30),
        "О 12:30": (12, 30),
        "Об 13:05": (13, 5),
        "в 09:05": (9, 5),
        "на 18.00.": (18, 0),
        "НА 18.00": (18, 0),
        "12:30.": (12, 30),
        "12:30?": (12, 30),
        "0:15": (0, 15),
        "00:00": (0, 0),
        "23:59": (23, 59),
        "12.30": (12, 30),
        "09.30": (9, 30),
        "01:00": (1, 0),
    }
    for text, expected in table.items():
        assert planning.clock_time(text) == expected, text


def test_seam1_clock_time_gives_none_for_every_other_phrase() -> None:
    for text in (
        "3:00",
        "9:05",
        "1:00",
        "11:59",
        "9.05",
        "12",
        "о дванадцятій",
        "12:30 і 13:00",
        "24:00",
        "12:60",
        "12:3",
        "завтра о 12:30",
        "12:30 завтра",
        "",
    ):
        assert planning.clock_time(text) is None, text


# ------------------------------------------------------------------ Seam 2: `try_answer_when`


def test_seam2_a_bare_hour_with_a_known_day_sets_the_time_without_the_model() -> None:
    for text, expected in (
        ("о 12:30", (utc(21, 11, 30), utc(21, 12, 30))),
        ("Об 13:05.", (utc(21, 12, 5), utc(21, 13, 5))),
        ("на 18.00.", (utc(21, 17), utc(21, 18))),
    ):
        w = answer_all()
        question = asked_about(w, task(REPORT, day=SATURDAY, duration_min=None), title=REPORT)
        calls = w.model_calls()
        reply = w.try_when(question.id, text, now=NOW)
        assert w.model_calls() == calls, (text, w.ai.calls)
        assert plan_of(reply)[REPORT] == expected, text


def test_seam2_other_phrases_and_a_bare_hour_without_a_day_go_to_one_parse_when_call() -> None:
    # «3:00» with a known day (Saturday): the model reads it as 15:00.
    w = answer_all()
    question = asked_about(w, task(REPORT, day=SATURDAY, duration_min=None), title=REPORT)
    reply = w.answer_at(question.id, answer(day=SATURDAY, start_local="2026-11-21T15:00"), "3:00")
    assert w.ai.when_types == ["parse_when"], w.ai.when_types
    assert "others" in w.ai.when_schemas[0].get("properties", {}), w.ai.when_schemas[0]
    assert plan_of(reply)[REPORT] == (utc(21, 14), utc(21, 15))
    # «12:30» and no day known: the model gives the day.
    w = answer_all()
    question = asked_about(w, task(REPORT, duration_min=None), title=REPORT)
    reply = w.answer_at(question.id, answer(day=SATURDAY, start_local="2026-11-21T12:30"), "12:30")
    assert w.ai.when_types == ["parse_when"], w.ai.when_types
    assert "others" in w.ai.when_schemas[0].get("properties", {}), w.ai.when_schemas[0]
    assert plan_of(reply)[REPORT] == (utc(21, 11, 30), utc(21, 12, 30))


def test_seam2_the_call_carries_the_schema_of_the_seam() -> None:
    w = answer_all()
    question = asked_about(w, task(LUZ, duration_min=None), task(REPORT, duration_min=None), title=LUZ)
    w.answer_at(question.id, answer(is_answer=False), "о третій")
    assert w.ai.when_types == ["parse_when"], w.ai.when_types
    schema = w.ai.when_schemas[0]
    properties = schema.get("properties", {})
    assert WHEN_ALL_FIELDS <= set(properties), schema
    assert WHEN_ALL_FIELDS <= set(schema.get("required", [])), schema
    others = properties["others"]
    assert is_array(others), others
    assert ROW_FIELDS <= set(others["items"].get("properties", {})), others
    assert ROW_FIELDS <= set(others["items"].get("required", [])), others


def test_seam2_the_prompt_names_every_task_without_a_time() -> None:
    w = answer_all()
    question = asked_about(
        w,
        task(LUZ, duration_min=None),
        task(REPORT, duration_min=None),
        task(CALL, start_local="2026-11-21T09:00", duration_min=None),
        task(BREAD, needs_time=False, duration_min=None),
        task(MAIL, day=SUNDAY, duration_min=None),
        title=LUZ,
    )
    w.answer_at(question.id, answer(is_answer=False), "о третій")
    assert w.ai.when_types == ["parse_when"], w.ai.when_types
    prompt = w.ai.when_prompts[0]
    for title in (LUZ, REPORT, MAIL):
        assert title in prompt, (title, prompt)
        assert w.task_id(title) in prompt, (title, w.task_id(title), prompt)


def test_seam2_others_with_ends_give_every_task_its_start_and_duration() -> None:
    w = answer_all()
    question = asked_about(
        w,
        task(LUZ, duration_min=None),
        task(REPORT, duration_min=None),
        task(MAIL, duration_min=None),
        title=LUZ,
    )
    reply = w.answer_at(
        question.id,
        answer(
            day=SATURDAY,
            start_local=SAT_TEN,
            end_local="2026-11-21T11:30",
            others=[
                row(
                    w.task_id(REPORT),
                    day=SATURDAY,
                    start_local="2026-11-21T12:00",
                    end_local="2026-11-21T12:45",
                ),
                row(
                    w.task_id(MAIL), day=SUNDAY, start_local="2026-11-22T09:00", end_local="2026-11-22T11:00"
                ),
            ],
        ),
        "у суботу з десятої до пів на дванадцяту, звіт з дванадцятої, пошту в неділю з дев'ятої",
    )
    assert plan_of(reply) == {
        LUZ: (utc(21, 9), utc(21, 10, 30)),
        REPORT: (utc(21, 11), utc(21, 11, 45)),
        MAIL: (utc(22, 8), utc(22, 10)),
    }
    assert [w.find(t)["duration_min"] for t in (LUZ, REPORT, MAIL)] == [90, 45, 120]


def test_seam2_an_end_not_after_the_start_or_on_another_day_leaves_the_duration() -> None:
    w = answer_all()
    question = asked_about(
        w,
        task(LUZ, duration_min=None),
        task(REPORT, duration_min=30),
        task(MAIL, duration_min=None),
        title=LUZ,
    )
    before = {t: w.find(t)["duration_min"] for t in (LUZ, REPORT, MAIL)}
    reply = w.answer_at(
        question.id,
        answer(
            day=SATURDAY,
            start_local=SAT_TEN,
            end_local="2026-11-21T09:00",
            others=[
                row(
                    w.task_id(REPORT),
                    day=SATURDAY,
                    start_local="2026-11-21T12:00",
                    end_local="2026-11-22T13:00",
                ),
                row(
                    w.task_id(MAIL), day=SUNDAY, start_local="2026-11-22T09:00", end_local="2026-11-22T09:00"
                ),
            ],
        ),
    )
    assert plan_of(reply) == {
        LUZ: (utc(21, 9), utc(21, 10)),
        REPORT: (utc(21, 11), utc(21, 11, 30)),
        MAIL: (utc(22, 8), utc(22, 9)),
    }
    assert {t: w.find(t)["duration_min"] for t in (LUZ, REPORT, MAIL)} == before


def test_seam2_rows_of_unknown_tasks_of_timed_tasks_and_of_the_asked_task_are_skipped() -> None:
    w = answer_all()
    question = asked_about(
        w,
        task(LUZ, duration_min=None),
        task(REPORT, start_local="2026-11-21T15:00", duration_min=None),
        task(MAIL, duration_min=None),
        title=LUZ,
    )
    ids = sorted(w.snapshot())
    reply = w.answer_at(
        question.id,
        answer(
            day=SATURDAY,
            start_local=SAT_TEN,
            others=[
                row(w.task_id(LUZ), day=SUNDAY, start_local="2026-11-22T08:00"),
                row(w.task_id(REPORT), day=SUNDAY, start_local="2026-11-22T10:00"),
                row("t99", day=SUNDAY, start_local="2026-11-22T11:00"),
                row(w.task_id(MAIL), day=SUNDAY, start_local="2026-11-22T12:00"),
            ],
        ),
    )
    assert plan_of(reply) == {
        LUZ: (utc(21, 9), utc(21, 10)),
        REPORT: (utc(21, 14), utc(21, 15)),
        MAIL: (utc(22, 11), utc(22, 12)),
    }
    assert sorted(w.snapshot()) == ids


def test_seam2_without_others_or_with_others_not_a_list_only_the_asked_task_is_answered() -> None:
    shapes: list[Callable[[AnswerAll], dict[str, Any]]] = [
        # The old form: no `others` (and no `end_local`, no `from_now`).
        lambda w: when(day=SATURDAY, start_local=SAT_TEN),
        lambda w: dict(answer(day=SATURDAY, start_local=SAT_TEN), others=None),
        lambda w: dict(answer(day=SATURDAY, start_local=SAT_TEN), others="звіт о дванадцятій"),
        lambda w: dict(
            answer(day=SATURDAY, start_local=SAT_TEN),
            others=row(w.task_id(REPORT), day=SATURDAY, start_local="2026-11-21T12:00"),
        ),
    ]
    for shape in shapes:
        w = answer_all()
        question = asked_about(w, task(LUZ, duration_min=None), task(REPORT, duration_min=None), title=LUZ)
        report = w.find(REPORT)
        reply = w.answer_at(question.id, shape(w))
        asking(reply, w, REPORT)
        assert reply is not None and ask_when(REPORT) in reply.text, reply
        assert w.find(REPORT) == report


def test_seam2_not_an_answer_gives_none_and_keeps_the_draft_whatever_others_say() -> None:
    w = answer_all()
    question = asked_about(w, task(LUZ, duration_min=None), task(REPORT, duration_min=None), title=LUZ)
    before = w.draft()
    reply = w.answer_at(
        question.id,
        answer(
            is_answer=False,
            day=SATURDAY,
            start_local=SAT_TEN,
            end_local="2026-11-21T11:00",
            others=[row(w.task_id(REPORT), day=SATURDAY, start_local="2026-11-21T12:00")],
        ),
        "які в мене задачі?",
    )
    assert reply is None
    assert w.draft() == before


def without_misses(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The tasks without the miss counter that when-exits keeps on the asked task."""
    return [{k: v for k, v in t.items() if k != "when_misses"} for t in tasks]


def test_seam2_an_answer_with_no_time_anywhere_asks_again_with_the_example() -> None:
    # Superseded by when-exits (`.engine/slices/when-exits.md`, Seam step 3): the first answer with no time is
    # the question with the example, under the same `Question("when", …)`; no task gets a time.
    for others in (
        [],
        [row("REPORT")],
        [row("t99", day=SATURDAY, start_local="2026-11-21T12:00")],
    ):
        w = answer_all()
        question = asked_about(w, task(LUZ, duration_min=None), task(REPORT, duration_min=None), title=LUZ)
        rows = [row(w.task_id(REPORT)) if r["task_id"] == "REPORT" else r for r in others]
        before = without_misses(w.tasks())
        reply = w.answer_at(question.id, answer(others=rows), "не знаю")
        assert when_question(reply, w) == question
        assert reply is not None and EXAMPLE in plain(reply.text), reply
        assert without_misses(w.tasks()) == before, others


def test_seam2_an_answer_that_times_only_another_task_keeps_it_and_asks_the_asked_again() -> None:
    w = answer_all()
    question = asked_about(w, task(LUZ, duration_min=None), task(REPORT, duration_min=None), title=LUZ)
    reply = w.answer_at(
        question.id,
        answer(
            others=[
                row(
                    w.task_id(REPORT),
                    day=SATURDAY,
                    start_local="2026-11-21T12:00",
                    end_local="2026-11-21T12:30",
                )
            ]
        ),
        "звіт у суботу з дванадцятої до пів на першу",
    )
    again = asking(reply, w, LUZ)
    assert reply is not None and ask_when(LUZ) in reply.text, reply
    done = w.answer_at(again.id, when(day=SATURDAY, start_local=SAT_TEN), "у суботу о десятій")
    assert plan_of(done) == {
        LUZ: (utc(21, 9), utc(21, 10)),
        REPORT: (utc(21, 11), utc(21, 11, 30)),
    }


def test_seam2_a_row_with_only_a_day_gives_that_task_its_day() -> None:
    w = answer_all()
    question = asked_about(w, task(LUZ, duration_min=None), task(REPORT, duration_min=None), title=LUZ)
    reply = w.answer_at(
        question.id,
        answer(day=SATURDAY, start_local=SAT_TEN, others=[row(w.task_id(REPORT), day=SUNDAY)]),
        "у суботу о десятій, а звіт у неділю",
    )
    asking(reply, w, REPORT)
    assert reply is not None and ask_hour(REPORT) in reply.text, reply
    assert w.find(REPORT)["constraints"]["day"] == SUNDAY


def test_seam2_from_now_or_the_current_minute_marks_the_task_and_it_starts_at_the_step() -> None:
    # 12:35:41 Berlin: the step after it is 12:45 Berlin = 11:45Z.
    cases: list[tuple[str, dict[str, Any] | None, int | None, tuple[datetime, datetime]]] = [
        # from_now and the current minute; no end, no duration: 60 minutes.
        (
            "від зараз",
            answer(day=TODAY, start_local="2026-11-20T12:35", from_now=True),
            None,
            (utc(20, 11, 45), utc(20, 12, 45)),
        ),
        # the current minute alone; a duration of 30 minutes said before.
        (
            "12:35 мені підходить",
            answer(day=TODAY, start_local="2026-11-20T12:35"),
            30,
            (utc(20, 11, 45), utc(20, 12, 15)),
        ),
        # from_now with a minute already gone.
        (
            "одразу",
            answer(day=TODAY, start_local="2026-11-20T12:30", from_now=True),
            None,
            (utc(20, 11, 45), utc(20, 12, 45)),
        ),
        # a bare hour equal to the current minute: no model.
        ("12:35", None, None, (utc(20, 11, 45), utc(20, 12, 45))),
    ]
    for text, model, duration, expected in cases:
        w = answer_all()
        question = asked_about(w, task(LUZ, day=TODAY, duration_min=duration), title=LUZ)
        calls = w.model_calls()
        reply = (
            w.answer_at(question.id, model, text)
            if model is not None
            else w.try_when(question.id, text, now=NOW)
        )
        if model is None:
            assert w.model_calls() == calls, w.ai.calls
        assert plan_of(reply) == {LUZ: expected}, text
    # A row of `others` from now: the asked task at 14:00, the other one at the step.
    w = answer_all()
    question = asked_about(
        w, task(LUZ, day=TODAY, duration_min=None), task(REPORT, day=TODAY, duration_min=None), title=LUZ
    )
    reply = w.answer_at(
        question.id,
        answer(
            day=TODAY,
            start_local="2026-11-20T14:00",
            others=[row(w.task_id(REPORT), day=TODAY, start_local="2026-11-20T12:35", from_now=True)],
        ),
        "звіт від зараз, а зустріч о другій",
    )
    assert plan_of(reply) == {
        REPORT: (utc(20, 11, 45), utc(20, 12, 45)),
        LUZ: (utc(20, 13), utc(20, 14)),
    }


def test_seam2_a_bare_hour_already_past_today_asks_again_and_writes_nothing() -> None:
    # Superseded by when-exits (`.engine/slices/when-exits.md`, Seam step 5): a past time today from
    # `_clock_answer` is «<HH:MM> сьогодні вже минула. На коли «<назва>»?» under `Question("when", …)`.
    at_twelve_thirty_seven = datetime(2026, 11, 20, 11, 37, 5, tzinfo=UTC)
    w = answer_all()
    question = asked_about(w, task(LUZ, day=TODAY, duration_min=None), title=LUZ, now=at_twelve_thirty_seven)
    calls = w.model_calls()
    reply = w.try_when(question.id, "12:30", now=at_twelve_thirty_seven)
    assert w.model_calls() == calls, w.ai.calls
    assert reply is not None and past_today("12:30", LUZ) in reply.text, reply
    assert when_question(reply, w) == question
    assert reply.choices == ["Скасувати"], reply
    assert w.calendar.created == [], w.calendar.created
    assert w.find(LUZ).get("start_local") is None, w.find(LUZ)


def test_seam2_a_bare_hour_to_a_stale_foreign_or_shown_draft_is_answered_as_before() -> None:
    w = answer_all()
    question = asked_about(w, task(LUZ, day=SATURDAY, duration_min=None), title=LUZ)
    before = w.draft()
    assert w.try_when(question.id, "12:30", now=NOW + timedelta(hours=25)) is None
    assert w.draft() == before
    foreign = w.try_when("another-plan", "12:30", now=NOW)
    assert foreign is not None and foreign.text == NOT_ACTUAL, foreign
    assert w.draft() == before
    s = answer_all()
    plan_id, _ = shown(s.add(task(LUZ, start_local=SAT_TEN, duration_min=None), text="додай задачу", now=NOW))
    not_asking = s.try_when(plan_id, "12:30", now=NOW)
    assert not_asking is not None and not_asking.text == NOT_ACTUAL, not_asking


def test_the_when_schema_of_the_move_stays_as_it_was() -> None:
    assert set(planning.WHEN_SCHEMA["properties"]) == {"is_answer", "day", "start_local"}
    assert set(planning.WHEN_SCHEMA["required"]) == {"is_answer", "day", "start_local"}


# ------------------------------------------------------------------ Seam 3: the owner's case


def _owners_plan(w: AnswerAll) -> Reply:
    """The owner's three tasks, her answer read as in the probe: the plan shown."""
    question = three_today(w)
    reply = w.answer_at(question.id, owners_answer(w), OWNERS_ANSWER)
    assert reply is not None, "expected the plan, got None"
    return reply


def test_seam3_the_owners_answer_places_all_three_and_yes_a_minute_later_writes_them() -> None:
    w = answer_all()
    reply = _owners_plan(w)
    expected = {
        LUZ: (utc(20, 11, 45), utc(20, 12, 15)),
        REPORT: (utc(20, 12), utc(20, 14)),
        MAIL: (utc(20, 14), utc(20, 17)),
    }
    assert plan_of(reply) == expected
    assert unplaced(reply) == []
    plan_id, fingerprint = shown(reply)
    done = w.confirm(plan_id, fingerprint, now=NOW + timedelta(seconds=60))
    assert done.plan is None, done
    assert written(w) == expected


def test_seam3_moving_the_first_task_by_voice_keeps_its_forty_minutes() -> None:
    # Moved to 16:00 today: 16:00–16:40 Berlin, not «Не вмістилось».
    w = answer_all()
    plan_id, _ = shown(_owners_plan(w))
    reply = w.edit(plan_id, "move", LUZ, start_local="2026-11-20T16:00:00", now=NOW)
    assert plan_of(reply) == {
        LUZ: (utc(20, 15), utc(20, 15, 40)),
        REPORT: (utc(20, 12), utc(20, 14)),
        MAIL: (utc(20, 14), utc(20, 17)),
    }
    assert LUZ not in unplaced(reply)
    # Moved to Saturday by the day alone: on Saturday, forty minutes.
    w = answer_all()
    plan_id, _ = shown(_owners_plan(w))
    start, end = plan_of(w.edit(plan_id, "move", LUZ, day=SATURDAY, now=NOW))[LUZ]
    assert local(start.isoformat()).date().isoformat() == SATURDAY, start
    assert end - start == timedelta(minutes=40), (start, end)
    # «Not before 16:00»: not before 16:00 Berlin = 15:00Z, forty minutes.
    w = answer_all()
    plan_id, _ = shown(_owners_plan(w))
    start, end = plan_of(w.edit(plan_id, "not_before", LUZ, not_before_local="16:00", now=NOW))[LUZ]
    assert start >= utc(20, 15), start
    assert end - start == timedelta(minutes=40), (start, end)


def test_seam3_from_now_until_twelve_forty_is_not_placed() -> None:
    # With the other tasks: «Не вмістилось», the other two placed as said.
    w = answer_all()
    question = three_today(w)
    reply = w.answer_at(
        question.id, owners_answer(w, first_end="2026-11-20T12:40"), "від зараз до 12:40 зустріч"
    )
    assert unplaced(reply) == [LUZ]
    assert plan_of(reply) == {REPORT: (utc(20, 12), utc(20, 14)), MAIL: (utc(20, 14), utc(20, 17))}
    # Alone: the named time is outside.
    w = answer_all()
    question = asked_about(w, task(LUZ, day=TODAY, duration_min=None), title=LUZ)
    alone = w.answer_at(
        question.id,
        answer(day=TODAY, start_local="2026-11-20T12:35", end_local="2026-11-20T12:40", from_now=True),
        "від зараз до 12:40",
    )
    assert alone is not None and NAMED_OUTSIDE in alone.text, alone


def test_seam3_an_edit_of_another_task_keeps_the_first_from_now_and_its_end() -> None:
    w = answer_all()
    plan_id, _ = shown(_owners_plan(w))
    reply = w.edit(plan_id, "remove", MAIL, now=NOW + timedelta(seconds=30))
    assert plan_of(reply) == {
        LUZ: (utc(20, 11, 45), utc(20, 12, 15)),
        REPORT: (utc(20, 12), utc(20, 14)),
    }


# ------------------------------------------------------------------ Seam 4: the model


def test_seam4_parse_when_runs_on_flash_with_low_thinking() -> None:
    assert DEFAULT_MODELS["parse_when"] == ModelChoice("gemini-3.8-flash", "low")


# ------------------------------------------------------------------ Invariants


def test_I1_an_answer_changes_only_the_untimed_tasks_it_answers() -> None:
    def scene(*, luz_day: str | None = None) -> tuple[AnswerAll, Question]:
        """Asked about LUZ; REPORT and MAIL (its day known) without a time too; CALL timed; BREAD untimed."""
        w = answer_all()
        question = asked_about(
            w,
            task(LUZ, day=luz_day, duration_min=None),
            task(REPORT, duration_min=None),
            task(CALL, start_local="2026-11-21T09:00", duration_min=None),
            task(BREAD, needs_time=False, duration_min=None),
            task(MAIL, day=SUNDAY, duration_min=None),
            title=LUZ,
        )
        return w, question

    def only(
        w: AnswerAll,
        question: Question,
        model: dict[str, Any] | None,
        text: str,
        *,
        must: tuple[str, ...] = (),
        may: tuple[str, ...] = (),
    ) -> Reply | None:
        """`try_answer_when` with the model reading `model` (None: as it was set): no task changes but those
        `must` and `may` name — and those `must` names did take the answer, so the rule is not held by an
        answer that was dropped whole."""
        before = w.snapshot()
        allowed = {w.task_id(title) for title in must + may}
        reply = (
            w.answer_at(question.id, model, text)
            if model is not None
            else w.try_when(question.id, text, now=NOW)
        )
        after = w.snapshot()
        assert set(after) == set(before), (text, sorted(before), sorted(after))
        for task_id, was in before.items():
            if task_id not in allowed:
                assert after[task_id] == was, (text, task_id, was, after[task_id])
        for title in must:
            assert after[w.task_id(title)] != before[w.task_id(title)], (text, title, "took no answer")
        return reply

    luz_at_ten: dict[str, Any] = answer(day=SATURDAY, start_local=SAT_TEN)
    answers: list[tuple[str, Callable[[AnswerAll], dict[str, Any]], tuple[str, ...], tuple[str, ...]]] = [
        ("empty others", lambda w: luz_at_ten, (LUZ,), ()),
        ("the old form", lambda w: when(day=SATURDAY, start_local=SAT_TEN), (LUZ,), ()),
        ("others a string", lambda w: dict(luz_at_ten, others="звіт о дванадцятій"), (LUZ,), ()),
        (
            "others a row, not a list",
            lambda w: dict(luz_at_ten, others=row(w.task_id(REPORT), day=SUNDAY)),
            (LUZ,),
            (),
        ),
        (
            "unknown task ids",
            lambda w: answer(
                day=SATURDAY,
                start_local=SAT_TEN,
                others=[row("t99", day=SUNDAY, start_local="2026-11-22T10:00"), row("", day=SUNDAY)],
            ),
            (LUZ,),
            (),
        ),
        (
            "a timed task and a task without time",
            lambda w: answer(
                day=SATURDAY,
                start_local=SAT_TEN,
                others=[
                    row(
                        w.task_id(CALL),
                        day=SUNDAY,
                        start_local="2026-11-22T10:00",
                        end_local="2026-11-22T11:00",
                    ),
                    row(w.task_id(BREAD), day=SATURDAY, start_local="2026-11-21T16:00", from_now=True),
                ],
            ),
            (LUZ,),
            (),
        ),
        (
            "repeats",
            lambda w: answer(
                day=SATURDAY,
                start_local=SAT_TEN,
                others=[
                    row(w.task_id(REPORT), day=SATURDAY, start_local="2026-11-21T12:00"),
                    row(w.task_id(REPORT), day=SUNDAY, start_local="2026-11-22T14:00"),
                    row(w.task_id(MAIL), day=SUNDAY, start_local="2026-11-22T09:00"),
                    row(w.task_id(MAIL), day=SUNDAY, start_local="2026-11-22T10:00"),
                ],
            ),
            # Which row of a repeat stands is Q1 of the hand-in: here they may change, need not.
            (LUZ,),
            (REPORT, MAIL),
        ),
        (
            "ends earlier, none, on another day",
            lambda w: answer(
                day=SATURDAY,
                start_local=SAT_TEN,
                end_local="2026-11-21T09:00",
                others=[
                    row(
                        w.task_id(REPORT),
                        day=SATURDAY,
                        start_local="2026-11-21T12:00",
                        end_local="2026-11-22T11:00",
                    ),
                    row(w.task_id(MAIL), day=SUNDAY, start_local="2026-11-22T09:00"),
                ],
            ),
            (LUZ, REPORT, MAIL),
            (),
        ),
        (
            "from now",
            lambda w: answer(
                day=TODAY,
                start_local="2026-11-20T12:35",
                end_local="2026-11-20T13:15",
                from_now=True,
                others=[
                    row(
                        w.task_id(REPORT),
                        day=TODAY,
                        start_local="2026-11-20T12:35",
                        end_local="2026-11-20T12:40",
                    ),
                    row(w.task_id(CALL), day=TODAY, start_local="2026-11-20T12:35", from_now=True),
                ],
            ),
            (LUZ, REPORT),
            (),
        ),
        (
            "a day for another task only",
            lambda w: answer(others=[row(w.task_id(REPORT), day=SUNDAY)]),
            (REPORT,),
            (LUZ,),
        ),
    ]
    for name, make, must, may in answers:
        w, question = scene()
        only(w, question, make(w), name, must=must, may=may)

    # A refused answer, then a lawful one, then an answer to the next question that names the task timed
    # by the first: it is no longer without a time.
    w, question = scene()
    only(
        w,
        question,
        answer(is_answer=False, day=SATURDAY, start_local=SAT_TEN, others=[row(w.task_id(CALL), day=SUNDAY)]),
        "які в мене задачі?",
    )
    reply = only(w, question, luz_at_ten, "у суботу о десятій", must=(LUZ,))
    following = asking(reply, w, REPORT)
    only(
        w,
        following,
        answer(
            day=SATURDAY,
            start_local="2026-11-21T12:00",
            others=[
                row(w.task_id(LUZ), day=SUNDAY, start_local="2026-11-22T08:00"),
                row(w.task_id(CALL), day=SUNDAY, start_local="2026-11-22T13:00"),
                row(w.task_id(MAIL), day=SUNDAY, start_local="2026-11-22T11:00"),
            ],
        ),
        "звіт у суботу о дванадцятій, пошту в неділю об одинадцятій",
        must=(REPORT, MAIL),
    )

    # Any bare hour: only the asked task, whatever the model would have said of the rest.
    for text in ("12:30", "Об 13:05."):
        w, question = scene(luz_day=SATURDAY)
        w.ai.when = answer(
            day=SATURDAY,
            start_local=SAT_TEN,
            others=[
                row(w.task_id(REPORT), day=SUNDAY, start_local="2026-11-22T10:00"),
                row(w.task_id(CALL), day=SUNDAY, start_local="2026-11-22T11:00"),
            ],
        )
        only(w, question, None, text, must=(LUZ,))

    # One task alone; rows of tasks that are not there add nothing.
    w = answer_all()
    question = asked_about(w, task(LUZ, duration_min=None), title=LUZ)
    only(
        w,
        question,
        answer(
            day=SATURDAY,
            start_local=SAT_TEN,
            others=[row("t2", day=SUNDAY, start_local="2026-11-22T10:00"), row("t3", day=SUNDAY)],
        ),
        "у суботу о десятій",
        must=(LUZ,),
    )


def test_I2_a_duration_from_the_end_is_whole_positive_minutes_within_the_day() -> None:
    # (start_local, end_local, from_now, duration expected — None: as before —, minutes from the start to the
    # end of its day)
    pairs: list[tuple[str, str | None, bool, int | None, int]] = [
        ("2026-11-21T10:00", "2026-11-21T11:30", False, 90, 840),
        ("2026-11-21T10:00", "2026-11-21T23:59", False, 839, 840),
        ("2026-11-21T23:58", "2026-11-21T23:59", False, 1, 2),
        ("2026-11-21T00:00", "2026-11-21T23:59", False, 1439, 1440),
        ("2026-11-20T12:35", "2026-11-20T13:15", True, 40, 685),
        ("2026-11-20T12:35", "2026-11-20T12:40", True, 5, 685),
        ("2026-11-21T22:00", "2026-11-22T01:00", False, None, 120),
        ("2026-11-21T10:00", "2026-11-21T09:00", False, None, 840),
        ("2026-11-21T10:00", "2026-11-21T10:00", False, None, 840),
        ("2026-11-21T10:00", None, False, None, 840),
    ]

    def holds(w: AnswerAll, title: str, was: Any, expected: int | None, most: int) -> None:
        duration = w.find(title)["duration_min"]
        if expected is None:
            assert duration == was, (title, was, duration)
            return
        assert isinstance(duration, int) and not isinstance(duration, bool), (title, duration)
        assert 0 < duration <= most, (title, duration, most)
        assert duration == expected, (title, duration, expected)

    for start, end, from_now, expected, most in pairs:
        # The asked task, at the top; the second task is asked next, so nothing is placed yet.
        w = answer_all()
        question = asked_about(w, task(LUZ, duration_min=None), task(REPORT, duration_min=None), title=LUZ)
        was = w.find(LUZ)["duration_min"]
        reply = w.answer_at(
            question.id,
            answer(day=start[:10], start_local=start, end_local=end, from_now=from_now),
            "відповідь",
        )
        asking(reply, w, REPORT)
        holds(w, LUZ, was, expected, most)
        # The same pair in a row of `others`.
        w = answer_all()
        question = asked_about(
            w,
            task(LUZ, duration_min=None),
            task(REPORT, duration_min=30),
            task(MAIL, duration_min=None),
            title=LUZ,
        )
        was = w.find(REPORT)["duration_min"]
        reply = w.answer_at(
            question.id,
            answer(
                day=SATURDAY,
                start_local=SAT_TEN,
                others=[
                    row(
                        w.task_id(REPORT), day=start[:10], start_local=start, end_local=end, from_now=from_now
                    )
                ],
            ),
        )
        asking(reply, w, MAIL)
        holds(w, REPORT, was, expected, most)

    # After a refused answer that named an end, the lawful one still holds the rule.
    w = answer_all()
    question = asked_about(w, task(LUZ, duration_min=None), task(REPORT, duration_min=None), title=LUZ)
    was = w.find(LUZ)["duration_min"]
    w.answer_at(
        question.id,
        answer(is_answer=False, day=SATURDAY, start_local=SAT_TEN, end_local="2026-11-21T09:00"),
        "які в мене задачі?",
    )
    holds(w, LUZ, was, None, 840)
    w.answer_at(question.id, answer(day=SATURDAY, start_local=SAT_TEN, end_local="2026-11-21T10:15"))
    holds(w, LUZ, was, 15, 840)
