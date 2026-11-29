"""Builder's pins of redraw-all: two functions move, their behaviour stays.

- `http._overlaid` (row-press) moves to `schedule.overlaid`: the redrawn «Задачі в списку» still drops the
  task this request closed, keeps the next repeating one, and shows the new title — pinned through
  `http._redraw`, which both the old and the new code have.
- `schedule._schedule_card` (agenda-card) folds into `schedule.agenda_card`: the card of `show` keeps its
  title, sections, times and texts — pinned through `show`, read field by field (the slice adds `source` and
  `row_id`).
Both tests pass on the code before the change and after it.
"""

from datetime import date
from typing import Any

from mamamemory.http import app
from mamamemory.integrations.google_work import TaskItem
from mamamemory.replies import Reply
from tests.agenda_card_world import CardCalendar, all_day, dated, show, timed, utc
from tests.row_press_world import Google, Work, config, work

SHOWN = [{"card_id": "c1", "source": {"kind": "tasks"}}]


def _shape(card: Any) -> list[Any]:
    return [card.title] + [
        (section.heading, [(item.time, item.text, item.note) for item in section.items])
        for section in card.sections
    ]


def test_the_redrawn_tasks_card_overlays_the_request_s_own_writes() -> None:
    google = Google(
        reread=[
            TaskItem("t1", "оплатити світло"),
            TaskItem("t2", "забрати посилку"),
            TaskItem("t3", "полити квіти", date(2026, 11, 12)),
        ]
    )
    view = Work(google)
    view.changes = [
        ("delete_task", "t1", {"due": ""}),
        ("patch_task", "t2", {"title": "забрати дві посилки"}),
        ("complete_task", "t3", {"due": "2026-11-05"}),
    ]
    redraw = app._redraw(Reply("Видалила."), SHOWN, work(view), config())
    assert redraw is not None and len(redraw) == 1
    texts = [item["text"] for section in redraw[0]["card"]["sections"] for item in section["items"]]
    assert texts == ["забрати дві посилки", "полити квіти"]


def test_the_card_of_show_keeps_its_rows() -> None:
    calendar = CardCalendar(
        all_day("Відпустка", utc(2026, 11, 8, 23), utc(2026, 11, 9, 23), date(2026, 11, 9)),
        timed("Лікар", utc(2026, 11, 9, 13), utc(2026, 11, 9, 14), date(2026, 11, 9)),
        tasks=(dated("t1", "оплатити світло", date(2026, 11, 9)), TaskItem("t2", "без дати")),
    )
    reply = show("які плани на сьогодні?", calendar)
    assert reply.card is not None
    assert _shape(reply.card) == [
        "На сьогодні",
        (None, [("весь день", "Відпустка", None), ("14:00", "Лікар", None)]),
        ("Задачі без часу", [(None, "оплатити світло", None)]),
    ]
