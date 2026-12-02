"""Форми відповіді асистента (S3): `ReplyTo`, `Question`, `PlanView`, `Card`, `Reply`.

Не робить: жодної логіки — лише значення, які `planning` і `assistant` повертають, а `http` віддає як JSON.
"""

from dataclasses import dataclass, field
from typing import Any, Literal

QuestionKind = Literal[
    "duration",
    "plan",
    "limits",
    "priorities",
    "case",
    "clarify",
    "when",
    "action",
    "document_choose",
    "document_case",
    "which_task",
]


CANNOT_TEXT = "Не зрозуміла. Скажіть «що ти вмієш?» — розкажу."
"""Загальна відповідь, коли зрозуміти не вдалося (assistant; rename-core NO_SUBJECT — та сама)."""
CANNOT_DO_TEXT = "Цього я ще не вмію. Можу перенести, змінити назву, позначити виконаною чи видалити."
"""Зміна, якої застосунок не вміє (J-2 S17, AC-57; cannot-do): інструмент `cannot_do` і маршрут `edit`."""


@dataclass(frozen=True)
class Question:
    kind: QuestionKind
    id: str
    fingerprint: str | None
    expires_in_s: int | None = None
    """Скільки секунд питання живе від показу (вужче питання зміни назви, rename-narrow-name); інші —
    `None`."""


ReplyTo = Question
"""`reply_to` повідомлення — те саме питання, на яке мама відповідає."""

ReplyState = Literal["no-match", "empty", "error", "ideal"]
"""Вид стану відповіді (e2e-seam-2), коли сервер знає його краще за сторінку: не знайдено, порожньо, збій."""


@dataclass(frozen=True)
class PlanView:
    plan_id: str
    title: str
    start: str
    end: str
    fingerprint: str
    items: list[dict[str, str]] = field(default_factory=list)
    """Кожна поставлена задача на час: task_id, title, start, end (F2)."""
    untimed: list[dict[str, str]] = field(default_factory=list)
    unplaced: list[dict[str, str]] = field(default_factory=list)


@dataclass(frozen=True)
class CardItem:
    time: str | None
    text: str
    note: str | None = None
    material_id: str | None = None
    """Рядок файла в «Справи й файли» (find-document) — натискається."""
    task_id: str | None = None
    """Рядок «Задачі в списку» (row-press): `id` задачі в Google Tasks — кнопки «Зроблено» і «Видалити»."""
    row_id: str | None = None
    """Рядок картки дня й тижня (redraw-all): `id` задачі чи події — для перемальовування, без кнопок."""


@dataclass(frozen=True)
class CardSection:
    heading: str | None
    items: list[CardItem]


@dataclass(frozen=True)
class Card:
    """Відповідь розкладу чи задач карткою (agenda-card): заголовок, розділи, рядки з часом."""

    title: str
    sections: list[CardSection]
    source: dict[str, str] | None = None
    """Звідки картка (row-press): `{"kind": "tasks"}` — «Задачі в списку»; redraw-all: `{"kind": "agenda",
    "start", "end", "title"}` — картка дня й тижня. Сторінка перемальовує на місці."""


@dataclass(frozen=True)
class Document:
    """Документ справи для показу в розмові (F6 S6): `kind` — `photo` чи `file`, `title` — назва справи,
    `date` — «13 листопада»."""

    material_id: str
    kind: str
    mime: str
    title: str
    date: str


@dataclass(frozen=True)
class Reply:
    text: str
    question: Question | None = None
    plan: PlanView | None = None
    choices: list[str] | None = None
    """Фрази двох варіантів під питанням `clarify` — для двох кнопок (clarify)."""
    card: Card | None = None
    documents: list[Document] | None = None
    """Документи справи (show-document): один — показ; кілька — під питанням `document_choose`."""
    redraw: list[dict[str, Any]] | None = None
    """Свіжі показані картки після зміни (row-press): `{card_id, card, text}` чи `{card_id, failed}`."""
    stale_row: bool = False
    """Рядок картки застарів (row-press): задачі немає чи її виконано деінде — перемалювати; не в JSON."""
    state: ReplyState | None = field(default=None, compare=False)
    """Вид стану для `data-state` екрана (e2e-seam-2); підпис показу, не зміст — тому поза рівністю."""
