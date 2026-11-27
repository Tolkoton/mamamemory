"""Contract tests of the slice row-press in `integrations.google_work`: `get_task` on the answers of one GET
(Seam 2), the encoded id in its URL (Seam 4), `complete_task` / `delete_task` with `due` and their answers,
and `changes` — one entry per successful write.

Written by the slice tester from the sealed contract `.engine/slices/row-press.md`, without the code. A real
`AuthorizedSession` carries the calls over the stand-in transport of `tests.test_google_writes`.
"""

from datetime import UTC, date, datetime
from typing import Any

from mamamemory.integrations.google_work import TaskItem
from tests.row_press_world import new
from tests.test_google_writes import GONE_404, GONE_410, TASKS_PATH, answer, event, google
from tests.test_one_task_google_work import body_of, path


def one(status: int, body: dict[str, Any] | None = None) -> tuple[Any, Any]:
    work, transport = google(answer(status, body))
    return work, transport


def get_task(work: Any, task_id: str) -> Any:
    return new(work, "get_task")(task_id)


# ------------------------------------------------------------------ Seam 2: the answers of GET


def test_seam2_get_task_404_and_410_are_gone() -> None:
    for gone in (GONE_404, GONE_410):
        work, transport = one(*gone)
        assert get_task(work, "tk-7") == "gone", gone[0]
        assert [r.method for r in transport.sent] == ["GET"]
        assert path(transport.sent[0]) == f"{TASKS_PATH}/tk-7"


def test_seam2_get_task_deleted_true_is_gone() -> None:
    work, _ = one(
        200, {"kind": "tasks#task", "id": "tk-7", "title": "Лікар", "status": "needsAction", "deleted": True}
    )
    assert get_task(work, "tk-7") == "gone"


def test_seam2_get_task_status_completed_is_completed() -> None:
    work, _ = one(200, {"kind": "tasks#task", "id": "tk-7", "title": "Лікар", "status": "completed"})
    assert get_task(work, "tk-7") == "completed"


def test_seam2_get_task_needs_action_is_the_task_with_its_due() -> None:
    work, _ = one(
        200,
        {
            "kind": "tasks#task",
            "id": "tk-7",
            "title": "Лікар",
            "status": "needsAction",
            "due": "2026-11-24T00:00:00.000Z",
        },
    )
    assert get_task(work, "tk-7") == TaskItem("tk-7", "Лікар", date(2026, 11, 24))
    work, _ = one(200, {"kind": "tasks#task", "id": "tk-8", "title": "Купити мило", "status": "needsAction"})
    assert get_task(work, "tk-8") == TaskItem("tk-8", "Купити мило", None)


# ------------------------------------------------------------------ Seam 4: the id in the URL


def test_seam4_get_task_encodes_slash_and_question_mark_in_the_path() -> None:
    work, transport = one(*GONE_404)
    assert get_task(work, "a/b?c") == "gone"
    assert len(transport.sent) == 1
    sent = transport.sent[0]
    assert sent.path_url.split("?")[0] == f"{TASKS_PATH}/a%2Fb%3Fc", sent.path_url
    assert "?" not in str(sent.path_url), "the ? of the id became a query"


def test_seam4_get_task_takes_the_task_only_when_the_answer_has_the_asked_id() -> None:
    work, _ = one(200, {"kind": "tasks#task", "id": "tk-other", "title": "Лікар", "status": "needsAction"})
    assert not isinstance(get_task(work, "tk-7"), TaskItem)


# ------------------------------------------------------------------ complete_task, delete_task


def test_complete_task_is_true_on_success_and_false_on_404() -> None:
    work, transport = one(200, {"kind": "tasks#task", "id": "tk-7", "title": "Лікар", "status": "completed"})
    assert work.complete_task("tk-7") is True
    assert [r.method for r in transport.sent] == ["PATCH"]
    assert body_of(transport.sent[0]) == {"status": "completed"}
    work, _ = one(*GONE_404)
    assert work.complete_task("tk-gone") is False


def test_complete_and_delete_task_take_due_by_name() -> None:
    work, transport = one(200, {"kind": "tasks#task", "id": "tk-7", "title": "Лікар", "status": "completed"})
    assert new(work, "complete_task")("tk-7", due="2026-11-01") is True
    assert path(transport.sent[0]) == f"{TASKS_PATH}/tk-7"
    work, transport = one(204)
    assert new(work, "delete_task")("tk-7", due="") is True
    assert [r.method for r in transport.sent] == ["DELETE"]


# ------------------------------------------------------------------ changes


def test_changes_starts_empty() -> None:
    work, _ = one(204)
    assert new(work, "changes") == []


def test_changes_delete_and_complete_carry_the_due_of_the_occurrence() -> None:
    work, _ = one(204)
    new(work, "delete_task")("tk-1", due="2026-11-01")
    new(work, "delete_task")("tk-2", due="")
    assert new(work, "changes") == [
        ("delete_task", "tk-1", {"due": "2026-11-01"}),
        ("delete_task", "tk-2", {"due": ""}),
    ]
    work, _ = one(200, {"kind": "tasks#task", "id": "tk-3", "title": "Лікар", "status": "completed"})
    new(work, "complete_task")("tk-3", due="2026-11-24")
    work.complete_task("tk-3")
    assert new(work, "changes") == [
        ("complete_task", "tk-3", {"due": "2026-11-24"}),
        ("complete_task", "tk-3", {"due": ""}),
    ]


def test_changes_a_write_answered_404_is_not_recorded() -> None:
    work, _ = one(*GONE_404)
    new(work, "delete_task")("tk-gone", due="2026-11-01")
    new(work, "complete_task")("tk-gone", due="")
    work.patch_task("tk-gone", title="Лікар")
    assert new(work, "changes") == []


def test_changes_patch_task_carries_the_new_title_or_the_new_due() -> None:
    work, _ = one(200, {"kind": "tasks#task", "id": "tk-1", "title": "Лікар Шмідт", "status": "needsAction"})
    assert work.patch_task("tk-1", title="Лікар Шмідт") is True
    assert work.patch_task("tk-1", due=date(2026, 12, 5)) is True
    assert new(work, "changes") == [
        ("patch_task", "tk-1", {"title": "Лікар Шмідт"}),
        ("patch_task", "tk-1", {"due": "2026-12-05"}),
    ]


def test_changes_insert_task_and_the_event_writes_carry_no_fields() -> None:
    work, _ = one(
        200, {"kind": "tasks#task", "id": "tk-new", "title": "купити насіння", "status": "needsAction"}
    )
    assert work.insert_task("купити насіння") == "tk-new"
    assert new(work, "changes") == [("insert_task", "tk-new", {})]

    work, _ = one(204)
    assert work.delete_event("ev-1") is True
    assert new(work, "changes") == [("delete_event", "ev-1", {})]

    start = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
    end = datetime(2026, 11, 20, 10, 0, tzinfo=UTC)
    moved = event(
        "ev-2", "Лікар", {"dateTime": "2026-11-20T10:00:00+01:00"}, {"dateTime": "2026-11-20T11:00:00+01:00"}
    )
    work, _ = one(200, moved)
    assert work.move_event("ev-2", start, end) is True
    assert new(work, "changes") == [("move_event", "ev-2", {})]
