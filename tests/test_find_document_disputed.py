"""Disputed contract tests of the slice find-document: each takes one reading of a line of the contract that
can be read two ways (the question's id is in the test's name). Sealed only after the slice planner answers.

Written by the slice tester from the sealed contract `.engine/slices/find-document.md`, without the code.
"""

from datetime import UTC, datetime, timedelta

from mamamemory.replies import Document, Reply
from tests.find_document_world import (
    DAY_7,
    DAY_15,
    FAR,
    WORK_CASE,
    Finds,
    SummaryFileAI,
    work_and_photo,
)
from tests.note_to_case_world import placed
from tests.photo_and_file_world import PDF, Uploads
from tests.show_document_world import SCHMIDT, question_of


def test_q1_memory_now_line_carries_the_day_and_the_local_time_of_the_entry() -> None:
    world = Finds()
    # 12 Nov 09:07Z is 12 Nov 10:07 in Berlin.
    world.put("w-1", "резюме для вакансії", "2026-11-12T09:07:00+00:00")
    text = world.render(datetime(2026, 11, 12, 12, 0, tzinfo=UTC))
    now_line = next(line.strip() for line in text.splitlines() if line.strip().startswith("Зараз:"))
    assert now_line.startswith("Зараз: резюме для вакансії ("), now_line
    assert "12 листопада" in now_line and "10:07" in now_line, now_line
    assert "09:07" not in now_line, now_line


def test_q2_add_file_makes_no_summary_once_its_clock_passed_the_deadline() -> None:
    world = Uploads(ai=SummaryFileAI())
    world.seed(SCHMIDT, "m0")
    world.ai.file_to(SCHMIDT)
    deadline = world.clock.at + timedelta(seconds=10)
    world.add("up-0", PDF, "application/pdf", deadline=deadline)
    assert world.material("up-0").summary == "Аналіз крові пані Шмідт, HbA1c"
    world.ai.calls.clear()
    world.ai.after["describe_case"] = lambda: setattr(world.clock, "at", deadline + timedelta(seconds=1))
    reply = world.add("up-1", PDF, "application/pdf", deadline=deadline)
    assert reply.text == placed(SCHMIDT)
    assert "summarize_document" not in world.ai.calls
    kept = world.material("up-1")
    assert kept.state == "placed" and kept.summary is None


def test_q3_a_document_found_without_a_case_is_titled_no_case() -> None:
    world = Finds()
    _, photo = work_and_photo(world)
    world.ai.numbers = [2]
    assert world.find("фото рецепта") == Reply(f"Без справи · {DAY_7}", documents=[photo])


def test_q4_a_document_chosen_from_a_list_outside_a_case_is_shown_as_title_and_date() -> None:
    world = Finds()
    cv, photo = work_and_photo(world)
    world.ai.numbers = [1, 2]
    question = question_of(world.find("документи"), "document_choose")
    assert world.press(question.id, "ph") == Reply(f"Без справи · {DAY_7}", documents=[photo])
    question = question_of(world.find("документи"), "document_choose")
    world.ai.choose = 1
    assert world.reply(question, "перший") == Reply(f"{WORK_CASE} · {DAY_15}", documents=[cv])
    question = question_of(world.catalogue(deadline=FAR), "document_choose")
    shown = Document(material_id="cv", kind="file", mime="application/pdf", title=WORK_CASE, date=DAY_15)
    assert world.press(question.id, "cv") == Reply(f"{WORK_CASE} · {DAY_15}", documents=[shown])
