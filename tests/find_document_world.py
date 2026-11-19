"""Test helpers of the slice find-document: a model fake that answers `summarize_document` and `find_document`
as told and records their prompts; a store that records its writes and can fail its reads; a world around
`cases.documents.find` / `catalogue` / `ensure_summaries` and `memory` over the show-document world.

Written by the slice tester from the sealed contract `.engine/slices/find-document.md`, without the code.
Materials are put into the store as documents of F3 (`materials/{id}`), with the field `summary` when a test
gives one. The calendar is in Europe/Berlin (UTC+1 in November). Every expected text is written by hand.
"""

import copy
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, cast

from mamamemory import cases as case_module
from mamamemory import memory
from mamamemory.cases import documents
from mamamemory.integrations.ai import AI
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.replies import Document, Reply
from tests.case_questions_world import BrokenStore
from tests.note_to_case_world import listed_number
from tests.photo_and_file_world import FileAI
from tests.show_document_world import BUCKET, DocAI, Docs, material_data
from tests.test_one_task_planning import make_session

SUMMARIZE = "summarize_document"
FIND = "find_document"
FAR = datetime(2036, 1, 1, tzinfo=UTC)
PAST = datetime(2000, 1, 1, tzinfo=UTC)
ZONE = "Europe/Berlin"

WORK_CASE = "Робота"
WORK_DESCRIPTION = "пошук роботи, резюме і листи"
CV_SUMMARY = "Резюме Мирона Леськіва, інженера ШІ"
CV_TEXT = "Myron Leskiv, PhD Senior AI Engineer with ten years of experience"
PHOTO_SUMMARY = "Фото рецепта на окуляри"
# 15 Nov 10:00Z is 15 Nov 11:00 in Berlin; 7 Nov 09:00Z is 7 Nov 10:00 in Berlin.
CV_AT = datetime(2026, 11, 15, 10, 0, tzinfo=UTC)
PHOTO_AT = datetime(2026, 11, 7, 9, 0, tzinfo=UTC)
DAY_15 = "15 листопада"
DAY_7 = "7 листопада"
NO_FILES = "Поки немає жодного файла. Додайте фото чи PDF кнопкою ＋."
FOUND_SEVERAL = "Знайшла кілька. Який показати?"
NOT_ACTUAL = "Питання вже не діє."
STOPPED = "Добре."


def not_found(what: str) -> str:
    return f"Не знайшла документа «{what}». Скажіть інакше чи спитайте «які в мене файли?»."


class SummaryFailed(Exception):
    """What the fake raises from `summarize_document` when told to."""


class FindAI(DocAI):
    """The show-document fake that also answers:
    - `summarize_document`: `{"summary": …}` — the value of the first key of `summaries` found in the
      prompt, else `default_summary`; a value that is an exception is raised; `slow` seconds pass first;
    - `find_document`: `{"numbers": …}` — `numbers` as it is when set, else the number standing in front of
      each text of `find_pick` in the prompt (the texts not found are left out)."""

    def __init__(self) -> None:
        super().__init__()
        self.summaries: dict[str, object] = {}
        self.default_summary: object = ""
        self.slow = 0.0
        self.numbers: object = None
        self.find_pick: list[str] = []

    def _answer(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        if task_type == SUMMARIZE:
            self.calls.append(task_type)
            if self.slow:
                time.sleep(self.slow)
            value = next((v for k, v in self.summaries.items() if k in prompt), self.default_summary)
            if isinstance(value, BaseException):
                raise value
            return {"summary": value}
        if task_type == FIND:
            self.calls.append(task_type)
            if self.numbers is not None:
                return {"numbers": copy.deepcopy(self.numbers)}
            found = [listed_number(prompt, text) for text in self.find_pick]
            return {"numbers": [n for n in found if n is not None]}
        return super()._answer(task_type, prompt, schema)

    def find_prompts(self) -> list[str]:
        return self.prompts.get(FIND, [])

    def summarize_prompts(self) -> list[str]:
        return self.prompts.get(SUMMARIZE, [])


class SpyStore(BrokenStore):
    """The store of the show-document world; records every `set` as `(account, path)`; `fail_reads` makes
    every `get` of these paths and every `list` of these collections raise."""

    def __init__(self) -> None:
        super().__init__()
        self.writes: list[tuple[str, str]] = []
        self.fail_reads: set[str] = set()

    def set(self, account_id: str, path: str, data: dict[str, Any]) -> None:
        self.writes.append((account_id, path))
        super().set(account_id, path, data)

    def get(self, account_id: str, path: str) -> dict[str, Any] | None:
        if path in self.fail_reads:
            raise RuntimeError(f"read failed: {path}")
        return super().get(account_id, path)

    def list(self, account_id: str, collection: str) -> list[tuple[str, dict[str, Any]]]:
        if collection in self.fail_reads:
            raise RuntimeError(f"list failed: {collection}")
        return super().list(account_id, collection)


@dataclass
class Finds(Docs):
    ai: FindAI = field(default_factory=FindAI)
    store: SpyStore = field(default_factory=SpyStore)

    def other(self, account_id: str = "acc-2") -> "Finds":
        return Finds(
            ai=self.ai,
            store=self.store,
            config=self.config,
            session=make_session(account_id),
            clock=self.clock,
            calendar=self.calendar,
        )

    def put_file(
        self,
        material_id: str,
        case_id: str | None,
        *,
        summary: str | None = None,
        kind: str = "photo",
        mime: str = "image/jpeg",
        created: datetime = PHOTO_AT,
        text: str = "",
        state: str | None = None,
        gs_uri: bool = True,
        account_id: str | None = None,
    ) -> None:
        """A photo or file as `cases.add_file` keeps it, with `summary` when given (else no such field)."""
        account = account_id or self.session.account_id
        uri = f"gs://{BUCKET}/{account}/{material_id}" if gs_uri else None
        data = material_data(
            kind, text or f"текст {material_id}", case_id, mime=mime, gs_uri=uri, created=created
        )
        if state is not None:
            data["state"] = state
        if summary is not None:
            data["summary"] = summary
        self.store.set(account, f"{case_module.MATERIALS}/{material_id}", data)

    def stored(self, material_id: str, account_id: str | None = None) -> dict[str, Any]:
        data = self.store.get(account_id or self.session.account_id, f"{case_module.MATERIALS}/{material_id}")
        assert data is not None, material_id
        return data

    def find(self, what: str, deadline: datetime = FAR) -> Reply:
        return documents.find(
            self.session,
            what,
            store=self.store,
            ai=cast(AI, self.ai),
            calendar=cast(GoogleWork, self.calendar),
            deadline=deadline,
        )

    def catalogue(self, deadline: datetime = FAR) -> Reply:
        return documents.catalogue(
            self.session,
            store=self.store,
            ai=cast(AI, self.ai),
            calendar=cast(GoogleWork, self.calendar),
            deadline=deadline,
        )

    def ensure(self, materials: list[case_module.Material], deadline: datetime = FAR) -> object:
        return documents.ensure_summaries(
            self.session, materials, store=self.store, ai=cast(AI, self.ai), deadline=deadline
        )

    def materials(self) -> list[case_module.Material]:
        return case_module.materials_catalogue(self.session, self.store)

    def render(self, now: datetime) -> str:
        return memory.render(self.session, store=self.store, now=now, zone=ZONE)

    def refresh(self, now: datetime) -> str:
        return memory.refresh(self.session, store=self.store, now=now, zone=ZONE)

    def current(self) -> dict[str, Any] | None:
        return self.store.get(self.session.account_id, documents.CURRENT)


def work_and_photo(world: Finds) -> tuple[Document, Document]:
    """Seam 2's account: «Робота» with its description and the CV (a PDF of 15 November with its summary),
    and a photo without a case of 7 November with its summary. Returns the two documents as `find` shows
    them alone."""
    world.put_case("c-work", WORK_CASE, WORK_DESCRIPTION)
    world.put_file(
        "cv", "c-work", summary=CV_SUMMARY, kind="file", mime="application/pdf", created=CV_AT, text=CV_TEXT
    )
    world.put_file("ph", None, summary=PHOTO_SUMMARY, created=PHOTO_AT, text="Rp. окуляри -2,5")
    cv = Document(material_id="cv", kind="file", mime="application/pdf", title=WORK_CASE, date=DAY_15)
    photo = Document(material_id="ph", kind="photo", mime="image/jpeg", title="Без справи", date=DAY_7)
    return cv, photo


class SummaryFileAI(FileAI):
    """The photo-and-file fake that answers `summarize_document` with `{"summary": self.summary}`, or raises
    it when it is an exception."""

    def __init__(self) -> None:
        super().__init__()
        self.summary: object = "Аналіз крові пані Шмідт, HbA1c"

    def _answer(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        if task_type == SUMMARIZE:
            self.calls.append(task_type)
            if isinstance(self.summary, BaseException):
                raise self.summary
            return {"summary": self.summary}
        return super()._answer(task_type, prompt, schema)
