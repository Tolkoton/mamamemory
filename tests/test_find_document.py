"""Contract tests of the slice find-document (Seams 0–4, the tools, the texts, I1): `cases.summarize`,
the summary of `cases.add_file`, `documents.stored_documents` / `ensure_summaries` / `find` / `catalogue`,
the lists they leave under `press` / `answer`, `memory.render` / `refresh` and the tool loop's system prompt.

Written by the slice tester from the sealed contract `.engine/slices/find-document.md`, without the code.
`recall/last` is written only by `documents.remember` or `find`, never by hand. Every expected text is written
by hand from the contract.
"""

from datetime import UTC, datetime, timedelta
from typing import cast

import pytest

from mamamemory import assistant, memory, tools
from mamamemory import cases as case_module
from mamamemory.cases import documents
from mamamemory.config import DEFAULT_MODELS, ModelChoice
from mamamemory.integrations.ai import AI, DeadlinePassed
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.replies import Card, Question, Reply
from mamamemory.tools import ToolContext
from tests.find_document_world import (
    CV_AT,
    CV_SUMMARY,
    CV_TEXT,
    DAY_7,
    DAY_15,
    FAR,
    FOUND_SEVERAL,
    NO_FILES,
    NOT_ACTUAL,
    PAST,
    PHOTO_AT,
    PHOTO_SUMMARY,
    STOPPED,
    WORK_CASE,
    WORK_DESCRIPTION,
    Finds,
    SpyStore,
    SummaryFailed,
    SummaryFileAI,
    not_found,
    work_and_photo,
)
from tests.note_to_case_world import listed_number, placed
from tests.photo_and_file_world import PDF, Uploads
from tests.show_document_world import HEX32, SCHMIDT, question_of
from tests.tools_all_world import Scene

WOLF = "пан Вольф"
SCHMIDT_LAB = "Аналіз крові пані Шмідт, ТТГ"
WOLF_LAB = "Аналіз крові пана Вольфа, глюкоза"
CV_LABEL = f"{WORK_CASE} · {CV_SUMMARY} · {DAY_15}"
PHOTO_LABEL = f"без справи · {PHOTO_SUMMARY} · {DAY_7}"
NOV_1 = datetime(2026, 11, 1, 8, 0, tzinfo=UTC)
NOV_2 = datetime(2026, 11, 2, 8, 0, tzinfo=UTC)
NOV_11 = datetime(2026, 11, 11, 8, 0, tzinfo=UTC)
NOV_12 = datetime(2026, 11, 12, 9, 7, tzinfo=UTC)


def ids(reply: Reply) -> list[str]:
    assert reply.documents is not None, reply
    return [d.material_id for d in reply.documents]


def lines(markdown: str) -> list[str]:
    return [line.strip() for line in markdown.splitlines() if line.strip()]


def two_labs(world: Finds) -> None:
    """«пані Шмідт» and «пан Вольф», each with blood analyses of 11 November that carry a summary."""
    world.put_case("c-s", SCHMIDT, "лікарка, щитовидка", created=NOV_1)
    world.put_case("c-w", WOLF, "сусід, діабет", created=NOV_2)
    world.put_file("lab-s", "c-s", summary=SCHMIDT_LAB, created=NOV_11)
    world.put_file("lab-w", "c-w", summary=WOLF_LAB, created=NOV_11)


def material(text: str) -> case_module.Material:
    """A PDF of a case, as `cases` reads it from the store."""
    return case_module.Material(
        material_id="m-1",
        kind="file",
        text=text,
        state="placed",
        case_id="c-1",
        pending_case=None,
        gs_uri="gs://test-bucket/acc-1/m-1",
        mime="application/pdf",
        created=NOV_11,
        in_description=False,
    )


# ------------------------------------------------------------------ models


def test_models_find_document_is_hydrogen_low_and_summarize_document_is_flash_lite() -> None:
    assert DEFAULT_MODELS["find_document"] == ModelChoice("gemini-4-hydrogen", "low")
    assert DEFAULT_MODELS["summarize_document"] == ModelChoice("gemini-3.5-flash-lite")


# ------------------------------------------------------------------ Seam 0: the summary


def test_seam0_summary_is_read_from_the_store_and_an_old_record_without_it_is_none() -> None:
    world = Finds()
    world.put_file("with", None, summary=PHOTO_SUMMARY)
    world.put_file("old", None)
    found = {m.material_id: m.summary for m in world.materials()}
    assert found == {"with": PHOTO_SUMMARY, "old": None}


def test_seam0_summarize_asks_summarize_document_with_the_mime_and_the_first_400_words() -> None:
    world = Finds()
    words = " ".join(f"w{n:03d}x" for n in range(1, 451))
    world.ai.default_summary = CV_SUMMARY
    got = case_module.summarize(material(words), ai=cast(AI, world.ai))
    assert got == CV_SUMMARY
    prompts = world.ai.summarize_prompts()
    assert len(prompts) == 1
    assert "application/pdf" in prompts[0]
    assert "w001x" in prompts[0] and "w400x" in prompts[0]
    assert "w401x" not in prompts[0] and "w450x" not in prompts[0]


def test_seam0_summarize_an_empty_answer_or_a_model_failure_is_none() -> None:
    world = Finds()
    world.ai.default_summary = ""
    assert case_module.summarize(material(CV_TEXT), ai=cast(AI, world.ai)) is None
    world.ai.default_summary = SummaryFailed("model down")
    assert case_module.summarize(material(CV_TEXT), ai=cast(AI, world.ai)) is None


def test_seam0_summarize_lets_deadline_passed_through() -> None:
    world = Finds()
    world.ai.default_summary = DeadlinePassed("no time left")
    with pytest.raises(DeadlinePassed):
        case_module.summarize(material(CV_TEXT), ai=cast(AI, world.ai))


def _uploads() -> Uploads:
    world = Uploads(ai=SummaryFileAI())
    world.seed(SCHMIDT, "m0")
    world.ai.file_to(SCHMIDT)
    return world


def test_seam0_add_file_keeps_the_summary_and_answers_as_before() -> None:
    world = _uploads()
    reply = world.add("up-1", PDF, "application/pdf", deadline=FAR)
    assert reply.text == placed(SCHMIDT)
    kept = world.material("up-1")
    assert kept.state == "placed"
    assert kept.summary == "Аналіз крові пані Шмідт, HbA1c"


def test_seam0_add_file_with_a_failing_summary_is_kept_and_placed_with_summary_none() -> None:
    world = _uploads()
    ai = world.ai
    assert isinstance(ai, SummaryFileAI)
    ai.summary = SummaryFailed("model down")
    reply = world.add("up-1", PDF, "application/pdf", deadline=FAR)
    assert "summarize_document" in ai.calls
    assert reply.text == placed(SCHMIDT)
    kept = world.material("up-1")
    assert kept.state == "placed" and kept.gs_uri is not None
    assert kept.summary is None
    ai.summary = ""
    world.add("up-2", PDF, "application/pdf", deadline=FAR)
    assert world.material("up-2").summary is None


def test_seam0_ensure_summaries_makes_and_keeps_only_the_missing_ones() -> None:
    world = Finds()
    world.put_file("has", None, summary=PHOTO_SUMMARY, text="рецепт окулярів")
    world.put_file("lacks", None, text="лист з банку про кредит")
    world.ai.summaries = {"лист з банку": "Лист банку про кредит", "рецепт окулярів": "НЕ ТРЕБА"}
    world.ensure(world.materials())
    assert world.ai.calls.count("summarize_document") == 1
    assert world.stored("lacks")["summary"] == "Лист банку про кредит"
    assert world.stored("has")["summary"] == PHOTO_SUMMARY


def test_seam0_ensure_summaries_stops_at_the_deadline() -> None:
    world = Finds()
    for n in range(3):
        world.put_file(f"f-{n}", None, text=f"документ номер {n}")
    world.ai.default_summary = "Якийсь документ"
    world.ensure(world.materials(), deadline=PAST)
    assert world.ai.calls.count("summarize_document") == 0
    assert all(m.summary is None for m in world.materials())
    world.ai.slow = 0.8
    world.ensure(world.materials(), deadline=datetime.now(UTC) + timedelta(seconds=0.4))
    assert world.ai.calls.count("summarize_document") == 1
    assert sorted(str(m.summary) for m in world.materials()) == ["None", "None", "Якийсь документ"]


def test_seam0_a_failed_summary_stays_none_and_the_next_ensure_tries_again() -> None:
    world = Finds()
    world.put_file("f-1", None, text="лист з банку")
    world.ai.default_summary = SummaryFailed("model down")
    world.ensure(world.materials())
    assert world.materials()[0].summary is None
    world.ai.default_summary = "Лист банку"
    world.ensure(world.materials())
    assert world.ai.calls.count("summarize_document") == 2
    assert world.materials()[0].summary == "Лист банку"


# ------------------------------------------------------------------ Seam 1: MEMORY.md


def _memory_world() -> Finds:
    world = Finds()
    world.put_case("c-work", WORK_CASE, WORK_DESCRIPTION, created=NOV_1)
    world.put_case("c-s", SCHMIDT, "лікарка, щитовидка", created=NOV_2)
    world.put_file("cv", "c-work", summary=CV_SUMMARY, kind="file", mime="application/pdf", created=CV_AT)
    world.put_file("lab", "c-s", created=PHOTO_AT)
    world.put_note("n-1", "c-s", "секретна нотатка про таблетки")
    world.put_file("ph", None, summary=PHOTO_SUMMARY, created=PHOTO_AT)
    return world


def test_seam1_memory_lists_cases_with_descriptions_their_files_and_the_files_without_a_case() -> None:
    world = _memory_world()
    got = lines(world.render(NOV_12))
    assert got[0] == "# MEMORY.md"
    assert "## Фокус" in got and "## Що де лежить" in got
    assert got.index("## Фокус") < got.index("## Що де лежить")
    work = got.index(f"- {WORK_CASE} — {WORK_DESCRIPTION}")
    assert got[work + 1] == f"· {CV_SUMMARY} — файл, {DAY_15}"
    schmidt = got.index(f"- {SCHMIDT} — лікарка, щитовидка")
    assert got[schmidt + 1] == f"· фото — фото, {DAY_7}"
    assert got.index("## Що де лежить") < work < schmidt
    loose = got.index("- Без справи")
    assert got[loose + 1] == f"· {PHOTO_SUMMARY} — фото, {DAY_7}"
    text = "\n".join(got)
    assert "секретна нотатка" not in text
    assert "Поки нічого не збережено." not in text


def test_seam1_memory_focus_is_the_newest_journal_entry_and_the_case_just_talked_about() -> None:
    world = _memory_world()
    world.put("w-1", "старий звіт для каси", "2026-11-10T08:00:00+00:00")
    world.put("w-2", "резюме для вакансії", "2026-11-12T08:00:00+00:00")
    documents.remember(world.session, world.store, "c-work")
    got = lines(world.render(NOV_12))
    focus = got[got.index("## Фокус") + 1 : got.index("## Що де лежить")]
    now_lines = [line for line in focus if line.startswith("Зараз:")]
    assert len(now_lines) == 1 and now_lines[0].startswith("Зараз: резюме для вакансії ("), focus
    assert f"Щойно говорили: справа «{WORK_CASE}»" in focus
    assert "старий звіт" not in "\n".join(got)


def test_seam1_memory_focus_without_journal_or_recall_has_neither_line() -> None:
    world = _memory_world()
    text = world.render(NOV_12)
    assert "## Фокус" in lines(text)
    assert "Зараз:" not in text and "Щойно говорили" not in text


def test_seam1_memory_with_nothing_stored_says_so_and_a_case_alone_is_listed() -> None:
    world = Finds()
    world.put_note("n-1", None, "нотатка без справи")
    got = lines(world.render(NOV_12))
    assert "- Поки нічого не збережено." in got
    assert "- Без справи" not in got
    world.put_case("c-s", SCHMIDT, "лікарка, щитовидка")
    got = lines(world.render(NOV_12))
    assert f"- {SCHMIDT} — лікарка, щитовидка" in got
    assert "- Поки нічого не збережено." not in got


def test_seam1_refresh_writes_memory_current_only_when_the_text_changed() -> None:
    world = _memory_world()
    first = world.refresh(NOV_12)
    assert first == world.render(NOV_12)
    path = memory.MEMORY_PATH
    assert path == "memory/current"
    kept = world.store.get(world.session.account_id, path)
    assert kept is not None and kept["markdown"] == first and "updated" in kept
    writes = world.store.writes.count((world.session.account_id, path))
    assert writes == 1
    assert world.refresh(NOV_12 + timedelta(minutes=5)) == first
    assert world.store.writes.count((world.session.account_id, path)) == 1
    assert world.store.get(world.session.account_id, path) == kept
    world.put_file("new-ph", None, summary="Фото квитанції за газ", created=NOV_11)
    second = world.refresh(NOV_12 + timedelta(minutes=10))
    assert second != first and "Фото квитанції за газ" in second
    assert world.store.writes.count((world.session.account_id, path)) == 2
    again = world.store.get(world.session.account_id, path)
    assert again is not None and again["markdown"] == second


def _scene(store: SpyStore) -> Scene:
    scene = Scene(store=store)
    scene.put_case("c-work", WORK_CASE, WORK_DESCRIPTION)
    scene.store.set(
        scene.session.account_id,
        f"{case_module.MATERIALS}/cv",
        {
            "kind": "file",
            "text": CV_TEXT,
            "state": "placed",
            "case_id": "c-work",
            "pending_case": None,
            "gs_uri": f"gs://test-bucket/{scene.session.account_id}/cv",
            "mime": "application/pdf",
            "created": CV_AT.isoformat(),
            "in_description": False,
            "asked": None,
            "summary": CV_SUMMARY,
        },
    )
    scene.flag_on()
    return scene


def test_seam1_the_tool_loop_system_carries_memory_md_under_the_flag() -> None:
    scene = _scene(SpyStore())
    scene.send("покажи мені моє резюме")
    assert len(scene.ai.loop_runs) == 1
    kept = scene.store.get(scene.session.account_id, "memory/current")
    assert kept is not None and CV_SUMMARY in kept["markdown"]
    base = assistant._tools_system(cast(GoogleWork, scene.calendar), NOV_12)
    assert scene.ai.loop_runs[0]["system"] == base + "\n\nПам'ять асистента:\n" + kept["markdown"]


def test_seam1_a_memory_read_failure_leaves_the_loop_without_memory() -> None:
    store = SpyStore()
    store.fail_reads = {"memory/current"}
    scene = _scene(store)
    scene.send("покажи мені моє резюме")
    assert len(scene.ai.loop_runs) == 1
    base = assistant._tools_system(cast(GoogleWork, scene.calendar), NOV_12)
    assert scene.ai.loop_runs[0]["system"] == base
    store.fail_reads = set()
    scene.send("покажи мені моє резюме", "msg-8")
    assert len(scene.ai.loop_runs) == 2
    kept = scene.store.get(scene.session.account_id, "memory/current")
    assert kept is not None
    assert scene.ai.loop_runs[1]["system"] == base + "\n\nПам'ять асистента:\n" + kept["markdown"]


# ------------------------------------------------------------------ Seam 2: the model chooses


def test_seam2_stored_documents_are_the_accounts_files_with_an_original_except_new_oldest_first() -> None:
    world = Finds()
    world.put_case("c-work", WORK_CASE)
    world.put_file("late", "c-work", created=CV_AT)
    world.put_file("early", None, created=PHOTO_AT)
    world.put_file("mid", "c-work", created=NOV_11)
    world.put_file("unread", None, state="new", created=NOV_2)
    world.put_file("bare", None, gs_uri=False, created=NOV_2)
    world.put_note("n-1", "c-work")
    world.other().put_file("foreign", None, created=NOV_1)
    got = documents.stored_documents(world.session, world.store)
    assert [m.material_id for m in got] == ["early", "mid", "late"]


def test_seam2_without_files_find_is_no_files_without_the_model() -> None:
    world = Finds()
    world.put_case("c-work", WORK_CASE)
    world.put_note("n-1", "c-work", "резюме треба оновити")
    world.put_file("unread", None, state="new")
    world.put_file("bare", None, gs_uri=False)
    world.other().put_file("foreign", None)
    world.ai.numbers = [1]
    assert world.find("моє резюме") == Reply(NO_FILES)
    assert "find_document" not in world.ai.calls


def test_seam2_the_model_sees_the_numbered_index_with_the_case_and_its_description_and_what() -> None:
    world = Finds()
    work_and_photo(world)
    words = " ".join(f"v{n:02d}y" for n in range(1, 41))
    world.put_file("raw", "c-work", kind="file", mime="application/pdf", created=NOV_11, text=words)
    world.ai.default_summary = ""
    world.ai.numbers = []
    world.find("моє резюме")
    prompts = world.ai.find_prompts()
    assert len(prompts) == 1
    prompt = prompts[0]
    for part in (WORK_CASE, WORK_DESCRIPTION, "моє резюме", "v01y", "v30y"):
        assert part in prompt, part
    assert "v31y" not in prompt
    numbers = {listed_number(prompt, CV_SUMMARY), listed_number(prompt, PHOTO_SUMMARY)}
    numbers.add(listed_number(prompt, "v01y"))
    assert None not in numbers and len(numbers) == 3


def test_seam2_one_number_shows_that_document_with_its_case_or_without_case() -> None:
    world = Finds()
    cv, photo = work_and_photo(world)
    world.ai.numbers = [1]
    assert world.find("моє резюме") == Reply(f"{WORK_CASE} · {DAY_15}", documents=[cv])
    world.ai.numbers = [2]
    reply = world.find("фото рецепта")
    assert reply.text == f"Без справи · {DAY_7}"
    assert reply.documents is not None and len(reply.documents) == 1
    got = reply.documents[0]
    assert (got.material_id, got.kind, got.mime, got.date) == ("ph", "photo", "image/jpeg", DAY_7)
    assert reply.question is None and reply.choices is None


def test_seam2_two_numbers_are_a_list_labelled_with_the_case_and_kept_as_current() -> None:
    world = Finds()
    work_and_photo(world)
    world.ai.numbers = [1, 2]
    reply = world.find("документи")
    assert reply.text == FOUND_SEVERAL
    question = question_of(reply, "document_choose")
    assert reply.choices == [CV_LABEL, PHOTO_LABEL]
    assert ids(reply) == ["cv", "ph"]
    current = world.current()
    assert current is not None
    assert current["id"] == question.id and HEX32.fullmatch(current["id"])
    assert current["case_id"] is None
    assert current["material_ids"] == ["cv", "ph"]
    assert current["repeats"] == 0


def test_seam2_numbers_outside_the_index_or_not_whole_are_not_found() -> None:
    for numbers in ([], [0], [3], [-1], ["1"], [2.5]):
        world = Finds()
        work_and_photo(world)
        world.ai.numbers = numbers
        assert world.find("рецепт від лікаря") == Reply(not_found("рецепт від лікаря")), numbers


def test_seam2_a_repeated_number_is_one_document() -> None:
    world = Finds()
    cv, _ = work_and_photo(world)
    world.ai.numbers = [1, 1]
    assert world.find("моє резюме") == Reply(f"{WORK_CASE} · {DAY_15}", documents=[cv])


def test_seam2_a_document_found_in_a_case_is_remembered_for_the_nameless_show() -> None:
    world = Finds()
    cv, _ = work_and_photo(world)
    world.ai.numbers = [1]
    world.find("моє резюме")
    assert world.show(None) == Reply(f"{WORK_CASE} · {DAY_15}", documents=[cv])


def test_seam2_with_a_focus_case_only_its_files_are_candidates() -> None:
    world = Finds()
    two_labs(world)
    documents.remember(world.session, world.store, "c-s")
    world.ai.find_pick = [SCHMIDT_LAB, WOLF_LAB]
    reply = world.find("аналізи")
    assert ids(reply) == ["lab-s"]
    prompts = world.ai.find_prompts()
    assert len(prompts) == 1
    assert SCHMIDT_LAB in prompts[0] and WOLF_LAB not in prompts[0]


def test_seam2_nothing_in_the_focus_case_is_searched_again_among_all_files() -> None:
    world = Finds()
    two_labs(world)
    documents.remember(world.session, world.store, "c-s")
    world.ai.find_pick = [WOLF_LAB]
    reply = world.find("аналізи пана Вольфа")
    assert ids(reply) == ["lab-w"]
    prompts = world.ai.find_prompts()
    assert len(prompts) == 2
    assert WOLF_LAB not in prompts[0]
    assert WOLF_LAB in prompts[1] and SCHMIDT_LAB in prompts[1]


def test_seam2_a_passed_deadline_raises_deadline_passed_without_the_find_call() -> None:
    world = Finds()
    work_and_photo(world)
    world.ai.numbers = [1]
    with pytest.raises(DeadlinePassed):
        world.find("моє резюме", deadline=PAST)
    assert "find_document" not in world.ai.calls


def test_seam2_find_makes_the_missing_summaries_first_and_keeps_them() -> None:
    world = Finds()
    world.put_case("c-work", WORK_CASE, WORK_DESCRIPTION)
    world.put_file("cv", "c-work", kind="file", mime="application/pdf", created=CV_AT, text=CV_TEXT)
    world.ai.summaries = {"Myron Leskiv": CV_SUMMARY}
    world.ai.find_pick = [CV_SUMMARY]
    reply = world.find("моє резюме")
    assert ids(reply) == ["cv"]
    assert world.stored("cv")["summary"] == CV_SUMMARY
    assert world.ai.calls.index("summarize_document") < world.ai.calls.index("find_document")


def test_seam2_equal_labels_of_the_found_list_get_numbers() -> None:
    world = Finds()
    world.put_file("a", None, summary=PHOTO_SUMMARY, created=PHOTO_AT)
    world.put_file("b", None, summary=PHOTO_SUMMARY, created=PHOTO_AT + timedelta(hours=1))
    world.ai.numbers = [1, 2]
    reply = world.find("рецепт")
    assert reply.choices == [f"{PHOTO_LABEL} (1)", f"{PHOTO_LABEL} (2)"]


def test_seam2_the_list_of_one_case_is_labelled_with_the_summary_or_the_kind() -> None:
    world = Finds()
    world.put_case("c-s", SCHMIDT)
    world.put_file("p-1", "c-s", summary=SCHMIDT_LAB, created=NOV_11)
    world.put_file("p-2", "c-s", created=NOV_11 + timedelta(hours=1))
    world.ai.pick(SCHMIDT)
    reply = world.show(SCHMIDT)
    assert reply.choices == [f"{SCHMIDT_LAB} · 11 листопада", "фото · 11 листопада"]


# ------------------------------------------------------------------ Seam 3: a list outside a case


def _found_list(world: Finds) -> tuple[Reply, Question]:
    work_and_photo(world)
    world.ai.numbers = [1, 2]
    reply = world.find("документи")
    return reply, question_of(reply, "document_choose")


def test_seam3_a_press_under_the_found_list_shows_that_document() -> None:
    world = Finds()
    _, question = _found_list(world)
    reply = world.press(question.id, "ph")
    assert ids(reply) == ["ph"]
    assert world.press(question.id, "cv") == Reply(NOT_ACTUAL)


def test_seam3_a_document_of_a_case_chosen_from_the_found_list_is_remembered() -> None:
    world = Finds()
    _, question = _found_list(world)
    assert ids(world.press(question.id, "cv")) == ["cv"]
    shown = world.show(None)
    assert shown.text == f"{WORK_CASE} · {DAY_15}" and ids(shown) == ["cv"]


def test_seam3_repeat_under_the_found_list_twice_then_fine() -> None:
    world = Finds()
    first, question = _found_list(world)
    calls = list(world.ai.calls)
    for _ in range(2):
        again = world.reply(question, "повтори")
        assert again is not None
        assert (again.text, again.question, again.choices, again.documents) == (
            first.text,
            first.question,
            first.choices,
            first.documents,
        )
    assert world.ai.calls == calls
    assert world.reply(question, "повтори") == Reply(STOPPED)
    assert world.press(question.id, "cv") == Reply(NOT_ACTUAL)


def test_seam3_the_word_second_under_the_found_list_shows_the_second() -> None:
    world = Finds()
    _, question = _found_list(world)
    world.ai.choose = 2
    reply = world.reply(question, "другий")
    assert reply is not None and ids(reply) == ["ph"]


# ------------------------------------------------------------------ Seam 4: «Справи й файли»


def test_seam4_with_no_cases_and_no_files_the_catalogue_is_no_files() -> None:
    world = Finds()
    world.put_note("n-1", None, "нотатка")
    world.other().put_case("c-x", "чужа справа")
    assert world.catalogue() == Reply(NO_FILES)


def _catalogue_world() -> Finds:
    world = Finds()
    work_and_photo(world)
    world.put_case("c-s", SCHMIDT, "лікарка, щитовидка", created=datetime(2026, 11, 3, tzinfo=UTC))
    world.put_note("n-1", "c-s", "ТТГ 4,9")
    return world


def test_seam4_the_card_has_a_section_per_case_its_files_notes_only_and_no_case() -> None:
    world = _catalogue_world()
    world.put_case("c-a", "Автомобіль", "страховка", created=datetime(2026, 10, 1, tzinfo=UTC))
    world.put_file("car", "c-a", created=NOV_11)
    reply = world.catalogue()
    question = question_of(reply, "document_choose")
    card = reply.card
    assert isinstance(card, Card) and card.title == "Справи й файли"
    got = [(s.heading, [(i.text, i.material_id) for i in s.items]) for s in card.sections]
    assert got == [
        ("Автомобіль", [("фото · 11 листопада", "car")]),
        (WORK_CASE, [(f"{CV_SUMMARY} · {DAY_15}", "cv")]),
        (SCHMIDT, [("лише записи", None)]),
        ("Без справи", [(f"{PHOTO_SUMMARY} · {DAY_7}", "ph")]),
    ]
    current = world.current()
    assert current is not None
    assert current["id"] == question.id and current["case_id"] is None and current["repeats"] == 0
    assert sorted(current["material_ids"]) == ["car", "cv", "ph"]
    assert sorted(ids(reply)) == ["car", "cv", "ph"]
    for part in ("Автомобіль", WORK_CASE, SCHMIDT, CV_SUMMARY, PHOTO_SUMMARY):
        assert part in reply.text, part


def test_seam4_without_files_outside_a_case_there_is_no_no_case_section() -> None:
    world = Finds()
    world.put_case("c-work", WORK_CASE, WORK_DESCRIPTION)
    world.put_file("cv", "c-work", summary=CV_SUMMARY, kind="file", mime="application/pdf", created=CV_AT)
    world.put_note("loose", None, "нотатка без справи")
    card = world.catalogue().card
    assert card is not None
    assert [s.heading for s in card.sections] == [WORK_CASE]


def test_seam4_pressing_a_row_shows_its_document() -> None:
    world = _catalogue_world()
    question = question_of(world.catalogue(), "document_choose")
    assert ids(world.press(question.id, "ph")) == ["ph"]
    question = question_of(world.catalogue(), "document_choose")
    assert ids(world.press(question.id, "cv")) == ["cv"]


def test_seam4_the_catalogue_makes_missing_summaries_first() -> None:
    world = Finds()
    world.put_file("ph", None, created=PHOTO_AT, text="Rp. окуляри -2,5")
    world.ai.summaries = {"окуляри": PHOTO_SUMMARY}
    card = world.catalogue().card
    assert card is not None
    assert [(i.text, i.material_id) for i in card.sections[0].items] == [(f"{PHOTO_SUMMARY} · {DAY_7}", "ph")]
    assert world.stored("ph")["summary"] == PHOTO_SUMMARY


# ------------------------------------------------------------------ texts


def test_open_failed_on_the_server_names_the_file_list() -> None:
    assert documents.OPEN_FAILED == (
        "Не вдалося відкрити документ. Спробуйте ще раз чи спитайте «які в мене файли?»."
    )


# ------------------------------------------------------------------ the tools


def _context(world: Finds, text: str) -> ToolContext:
    return ToolContext(
        session=world.session,
        text=text,
        now=NOV_12,
        deadline=FAR,
        store=world.store,
        calendar=cast(GoogleWork, world.calendar),
        ai=cast(AI, world.ai),
        config=world.config,
    )


def test_tools_document_find_and_documents_list_close_the_list_with_their_schemas_and_examples() -> None:
    assert tools.TOOLS[-1].name == "cannot_do"
    assert tools.TOOLS[-3:-1] == [tools.document_find, tools.documents_list]
    find = tools.document_find
    assert find.name == "document_find"
    assert find.parameters_json_schema["properties"] == {"what": {"type": "string"}}
    assert find.parameters_json_schema["required"] == ["what"]
    for example in ("покажи моє резюме", "відкрий аналізи від 13-го", "де мій договір?"):
        assert example in find.description, example
    listing = tools.documents_list
    assert listing.name == "documents_list"
    assert not listing.parameters_json_schema.get("properties")
    for example in ("які в мене справи?", "які є папки і файли?"):
        assert example in listing.description, example
    assert "document_find" in tools.case_show_material.description


def test_tools_document_find_runs_find() -> None:
    world = Finds()
    cv, _ = work_and_photo(world)
    world.ai.numbers = [1]
    result = tools.document_find.run(_context(world, "покажи мені моє резюме"), {"what": "моє резюме"})
    assert result.reply == Reply(f"{WORK_CASE} · {DAY_15}", documents=[cv])
    find_prompts = world.ai.find_prompts()
    assert len(find_prompts) == 1 and "моє резюме" in find_prompts[0]


def test_tools_documents_list_runs_the_catalogue() -> None:
    world = Finds()
    work_and_photo(world)
    result = tools.documents_list.run(_context(world, "які в нас є папки і файли?"), {})
    assert result.reply is not None and result.reply.card is not None
    assert result.reply.card.title == "Справи й файли"
    assert [s.heading for s in result.reply.card.sections] == [WORK_CASE, "Без справи"]


# ------------------------------------------------------------------ I1


def _two_accounts() -> tuple[Finds, Finds]:
    """Mama's «Робота» with the CV, a photo without a case, an unread file, a file without its original and a
    note; the other account's cases (one with mama's case id) and files in and out of a case."""
    world = Finds()
    world.put_case("c-work", WORK_CASE, WORK_DESCRIPTION, created=NOV_1)
    world.put_file("cv", "c-work", summary=CV_SUMMARY, kind="file", mime="application/pdf", created=CV_AT)
    world.put_file("ph", None, summary=PHOTO_SUMMARY, created=PHOTO_AT)
    world.put_file("unread", None, summary="Непрочитаний файл", state="new", created=NOV_2)
    world.put_file("bare", "c-work", summary="Файл без оригіналу", gs_uri=False, created=NOV_2)
    world.put_note("n-1", "c-work", "нотатка про резюме")
    other = world.other()
    other.put_case("c-work", "Чужа робота", "чужий опис", created=NOV_1)
    other.put_case("c-x", "Чужа справа", "ще чужий опис", created=NOV_2)
    other.put_file("x-1", "c-work", summary="Чуже резюме", created=NOV_2)
    other.put_file("x-2", None, summary="Чуже фото", created=NOV_2)
    other.put_file("cv2", None, summary="Чужий файл з подібним id", created=NOV_2)
    return world, other


FOREIGN = ("Чуж", "чужий опис", "Непрочитаний", "без оригіналу", "нотатка про резюме")


def test_I1_find_catalogue_their_lists_and_memory_show_only_the_sessions_files_with_an_original() -> None:
    own = {"cv", "ph"}

    # find: answers of the model inside and outside the index, repeats, zero, negatives
    for numbers in ([1, 2, 3, 4, 5, 6, 7, 8, 9], [9], [0, 1], [-1, 2], [2, 2, 1], [3, 4]):
        world, _ = _two_accounts()
        world.ai.numbers = numbers
        reply = world.find("документ")
        assert set(ids(reply) if reply.documents else []) <= own, numbers
        shown = reply.text + " ".join(reply.choices or [])
        for prompt in [shown, *world.ai.find_prompts()]:
            for foreign in FOREIGN:
                assert foreign not in prompt, (numbers, foreign)

    # presses under the found list: foreign, unread, no original, a note, unknown — refused; then own works
    for material_id in ("x-1", "x-2", "cv2", "unread", "bare", "n-1", "nope"):
        world, _ = _two_accounts()
        world.ai.numbers = [1, 2, 3, 4, 5]
        question = question_of(world.find("документ"), "document_choose")
        assert world.press(question.id, material_id) == Reply(NOT_ACTUAL), material_id
        assert ids(world.press(question.id, "ph")) == ["ph"], material_id

    # words and repeats under the found list
    world, _ = _two_accounts()
    world.ai.numbers = [1, 2, 3, 4, 5]
    question = question_of(world.find("документ"), "document_choose")
    again = world.reply(question, "повтори")
    assert again is not None and set(ids(again)) == own
    for number in (1, 2, 0, 3, 9):
        world, _ = _two_accounts()
        world.ai.numbers = [1, 2]
        question = question_of(world.find("документ"), "document_choose")
        world.ai.choose = number
        chosen = world.reply(question, "оцей")
        if number in (1, 2):
            assert chosen is not None and ids(chosen) == [["cv", "ph"][number - 1]], number
        else:
            assert chosen is None, number

    # the catalogue and its rows
    world, _ = _two_accounts()
    reply = world.catalogue()
    assert reply.card is not None
    rows = [i.material_id for s in reply.card.sections for i in s.items if i.material_id is not None]
    assert set(rows) == own and set(ids(reply)) == own
    assert [s.heading for s in reply.card.sections] == [WORK_CASE, "Без справи"]
    for foreign in FOREIGN:
        assert foreign not in reply.text, foreign
    for material_id in ("x-1", "x-2", "cv2", "unread", "bare", "n-1"):
        question = question_of(world.catalogue(), "document_choose")
        assert world.press(question.id, material_id) == Reply(NOT_ACTUAL), material_id

    # MEMORY.md of each account
    world, other = _two_accounts()
    text = world.render(NOV_12)
    for foreign in FOREIGN:
        assert foreign not in text, foreign
    assert CV_SUMMARY in text and PHOTO_SUMMARY in text
    other_text = other.render(NOV_12)
    for mine in (CV_SUMMARY, PHOTO_SUMMARY, WORK_DESCRIPTION, "Непрочитаний", "без оригіналу"):
        assert mine not in other_text, mine
