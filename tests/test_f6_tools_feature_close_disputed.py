"""Disputed integration test of the feature f6-tools: it depends on the question Q1 to the feature artifact
and is sealed after the planner's answer.

Written by the slice tester (mode block) from `.engine/architecture/feature/f6-tools.md` and journey J-1, with
the world of `tests/f6_close_world.py`, without the code.

Q1: J-1#AC-5 says the person sees «людськими словами, що сталося і що зробити»; the state S5 of J-1 shows
«Не вдалося прочитати…, спробуйте ще раз.» «(і коли календар не відповів, а задачі прочитано)». Reading taken:
when the calendar does not answer, the words name what failed — they begin with «Не вдалося прочитати» and end
with «спробуйте ще раз.» — not a bare «Не вдалося, спробуйте ще раз.».
"""

from datetime import date

from tests.f6_close_world import CloseApp, LiveGoogle, event, task

DOCTOR_TUE = event("e-1", "Лікар", "2036-11-11T14:00:00+01:00", "2036-11-11T15:00:00+01:00")


def test_q1_a_calendar_that_does_not_answer_is_named_as_not_read_and_ask_again() -> None:
    google = LiveGoogle([task("t-1", "Оплатити світло", date(2036, 11, 12))], [DOCTOR_TUE])
    google.down.add("events")
    app = CloseApp(google)
    app.model.answers["route"] = {"intent": "schedule"}
    app.model.plan("calendar_list", {"period": "week"})
    reply = app.message("що в мене на цей тиждень?", "m-1")

    assert reply["text"].startswith("Не вдалося прочитати"), reply
    assert reply["text"].endswith("спробуйте ще раз."), reply
    assert reply.get("card") is None and reply.get("question") is None, reply
