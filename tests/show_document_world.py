"""Test helpers of the slice show-document: a model fake whose `classify_case` names a case of the catalogue
(the case-recall fake) and whose `choose_option` answers `{"number": …}` as told; a world around
`cases.documents` over the case-recall world; a fake `Files` that also reads; a fake Cloud Storage client that
reads; an app around `GET /api/files/{id}` and `POST /api/document/answer`.

Written by the slice tester from the sealed contract `.engine/slices/show-document.md`, without the code.
Cases and materials are put into the store as documents of F3 (`cases/{id}`, `materials/{id}`). The calendar
is in Europe/Berlin (UTC+1 in November) unless a test says otherwise. Every expected text is written by hand.
"""

import copy
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, cast

from fastapi.testclient import TestClient
from google.oauth2.credentials import Credentials

from mamamemory import access, tools
from mamamemory import cases as case_module
from mamamemory.access import Session
from mamamemory.cases import documents
from mamamemory.config import SCOPES, Config
from mamamemory.http.app import create_app
from mamamemory.integrations.ai import AI
from mamamemory.integrations.files import Files
from mamamemory.integrations.google_auth import GoogleAuth, Tokens
from mamamemory.integrations.google_work import GoogleWork
from mamamemory.replies import Document, Question, Reply
from mamamemory.tools import ToolContext, ToolResult
from tests.case_questions_world import BrokenStore
from tests.case_recall_world import CaseRecall, CaseRecallAI
from tests.test_one_task_http import MAMA, SUB, FakeGoogle
from tests.test_one_task_http import Clock as AppClock
from tests.test_one_task_planning import make_config, make_session
from tests.work_recall_world import NOW, ZoneCalendar

BUCKET = "test-bucket"
SCHMIDT = "пані Шмідт"
KOVAL = "пан Коваль"
CASE_QUESTION = "Документ якої справи? Скажіть ім'я чи назву."
STOPPED = "Добре."
NOT_ACTUAL = "Питання вже не діє."
NOT_FOUND = "Не знайшла такої справи. Скажіть ім'я чи назву інакше."
FAILED_TEXT = "Не вдалося, спробуйте ще раз."
CHOOSE = "choose_option"
HEX32 = re.compile(r"[0-9a-f]{32}")
JPEG = b"\xff\xd8\xff\xe0-a-photo-of-a-form-"
PDF = b"%PDF-1.4\n-a-letter-\n%%EOF"
SUB_2 = "1000000000000000002"
NOT_FOUND_BODY = {"detail": "Not Found"}


def utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


# 10 Nov 23:30Z is 11 Nov 00:30 in Berlin; the others are 11 Nov in both zones.
T1 = utc(2026, 11, 10, 23, 30)
T2 = utc(2026, 11, 11, 8, 0)
T3 = utc(2026, 11, 11, 15, 0)
DAY_11 = "11 листопада"


def no_documents(name: str) -> str:
    return f"У справі «{name}» немає документів, лише записи."


def list_text(name: str) -> str:
    return f"Документи справи «{name}». Який показати?"


def shown(name: str, doc: Document) -> Reply:
    """The reply of one document: «<назва> · <дата>» and the document."""
    return Reply(f"{name} · {doc.date}", documents=[doc])


class DocAI(CaseRecallAI):
    """The case-recall fake; `choose_option` with a `number` schema answers `{"number": self.choose}`."""

    def __init__(self) -> None:
        super().__init__()
        self.choose: object = None

    def _answer(self, task_type: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        properties = schema.get("properties") if isinstance(schema, dict) else None
        if task_type == CHOOSE and isinstance(properties, dict) and "number" in properties:
            self.calls.append(task_type)
            return {"number": copy.deepcopy(self.choose)}
        return super()._answer(task_type, prompt, schema)

    def choose_prompts(self) -> list[str]:
        return self.prompts.get(CHOOSE, [])


def material_data(
    kind: str,
    text: str,
    case_id: str | None,
    *,
    mime: str | None,
    gs_uri: str | None,
    created: datetime,
) -> dict[str, Any]:
    return {
        "kind": kind,
        "text": text,
        "state": "placed" if case_id is not None else "unplaced",
        "case_id": case_id,
        "pending_case": None,
        "gs_uri": gs_uri,
        "mime": mime,
        "created": created.isoformat(),
        "in_description": False,
        "asked": None,
    }


@dataclass
class Docs(CaseRecall):
    ai: DocAI = field(default_factory=DocAI)

    def other(self, account_id: str = "acc-2") -> "Docs":
        """A second account over the same store, model and calendar."""
        return Docs(
            ai=self.ai,
            store=self.store,
            config=self.config,
            session=make_session(account_id),
            clock=self.clock,
            calendar=self.calendar,
        )

    def put_doc(
        self,
        material_id: str,
        case_id: str | None,
        *,
        kind: str = "photo",
        mime: str = "image/jpeg",
        created: datetime = T1,
        text: str = "",
        gs_uri: str | None | bool = True,
        account_id: str | None = None,
    ) -> None:
        """A photo or file material as `cases.add_file` keeps it: with `gs_uri` of its object."""
        account = account_id or self.session.account_id
        uri = f"gs://{BUCKET}/{account}/{material_id}" if gs_uri is True else (gs_uri or None)
        data = material_data(
            kind, text or f"текст {material_id}", case_id, mime=mime, gs_uri=uri, created=created
        )
        self.store.set(account, f"{case_module.MATERIALS}/{material_id}", data)

    def put_note(
        self, material_id: str, case_id: str | None, text: str = "нотатка", created: datetime = T1
    ) -> None:
        data = material_data("note", text, case_id, mime=None, gs_uri=None, created=created)
        self.store.set(self.session.account_id, f"{case_module.MATERIALS}/{material_id}", data)

    def move(self, material_id: str, case_id: str) -> None:
        path = f"{case_module.MATERIALS}/{material_id}"
        data = self.store.get(self.session.account_id, path)
        assert data is not None
        self.store.set(self.session.account_id, path, {**data, "case_id": case_id})

    def drop_uri(self, material_id: str) -> None:
        path = f"{case_module.MATERIALS}/{material_id}"
        data = self.store.get(self.session.account_id, path)
        assert data is not None
        self.store.set(self.session.account_id, path, {**data, "gs_uri": None})

    def drop_case(self, case_id: str) -> None:
        self.store.delete(self.session.account_id, f"{case_module.CASES}/{case_id}")

    def show(self, case_name: str | None) -> Reply:
        return documents.show(
            self.session,
            case_name,
            store=self.store,
            ai=cast(AI, self.ai),
            calendar=cast(GoogleWork, self.calendar),
        )

    def reply(self, reply_to: Question, text: str) -> Reply | None:
        return documents.answer(
            self.session,
            reply_to,
            text,
            store=self.store,
            ai=cast(AI, self.ai),
            calendar=cast(GoogleWork, self.calendar),
        )

    def press(self, question_id: str, material_id: str) -> Reply:
        return documents.press(
            self.session, question_id, material_id, store=self.store, calendar=cast(GoogleWork, self.calendar)
        )

    def tool(self, args: dict[str, Any], text: str = "покажи мені сам документ") -> ToolResult:
        context = ToolContext(
            session=self.session,
            text=text,
            now=NOW,
            deadline=utc(2030, 1, 1),
            store=self.store,
            calendar=cast(GoogleWork, self.calendar),
            ai=cast(AI, self.ai),
            config=self.config,
        )
        return tools.case_show_material.run(context, args)

    def recall_case(self, name: str | None, question: str = "що ми знаємо про цю справу?") -> Reply:
        """The real `recall.recall`, the model naming `name` (None: no case)."""
        if name is None:
            self.ai.pick_value(None)
        else:
            self.ai.pick(name)
        return self.recall(question)


def doc(
    material_id: str, name: str, *, kind: str = "photo", mime: str = "image/jpeg", date: str = DAY_11
) -> Document:
    return Document(material_id=material_id, kind=kind, mime=mime, title=name, date=date)


def schmidt_three(world: Docs) -> list[Document]:
    """«пані Шмідт» with two photos and a PDF of 11 November (stored out of order) and a note; «пан Коваль»
    with one photo. Returns the documents of «пані Шмідт», the oldest first."""
    world.put_case("c-1", SCHMIDT)
    world.put_case("c-2", KOVAL)
    world.put_doc("f-1", "c-1", kind="file", mime="application/pdf", created=T3, text="лист банку")
    world.put_doc("p-2", "c-1", created=T2, mime="image/png", text="рецепт аптеки")
    world.put_doc("p-1", "c-1", created=T1, text="аналіз крові")
    world.put_note("n-1", "c-1", "аналізи здати натщесерце")
    world.put_doc("k-1", "c-2", created=T2, text="договір оренди")
    return [
        doc("p-1", SCHMIDT),
        doc("p-2", SCHMIDT, mime="image/png"),
        doc("f-1", SCHMIDT, kind="file", mime="application/pdf"),
    ]


THREE_LABELS = ["фото · 11 листопада (1)", "фото · 11 листопада (2)", "файл · 11 листопада"]


def question_of(reply: Reply, kind: str) -> Question:
    question = reply.question
    assert question is not None, reply
    assert question.kind == kind, reply
    assert HEX32.fullmatch(question.id), question.id
    assert question.fingerprint is None, question
    return question


# ------------------------------------------------------------------ files and storage fakes


class FilesBroken(Exception):
    """What the fake `Files` raises from `get` when told to; its text must not reach the log."""


SECRET = "SECRET-storage-detail-7f3a"


class ReadingFiles:
    """A fake `Files`: `get` answers the bytes put under `(account_id, material_id)`, records every call."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        self.gets: list[tuple[str, str]] = []
        self.broken = False

    def put(self, account_id: str, material_id: str, data: bytes, mime: str) -> str:
        self.objects[(account_id, material_id)] = data
        return f"gs://{BUCKET}/{account_id}/{material_id}"

    def get(self, account_id: str, material_id: str) -> bytes:
        self.gets.append((account_id, material_id))
        if self.broken:
            raise FilesBroken(SECRET)
        return self.objects[(account_id, material_id)]


class ReadBlob:
    def __init__(self, storage: "ReadStorage", bucket: str, name: str) -> None:
        self.storage, self.bucket_name, self.name = storage, bucket, name

    def download_as_bytes(self, *args: Any, **kwargs: Any) -> bytes:
        self.storage.reads.append((self.bucket_name, self.name))
        return self.storage.objects[(self.bucket_name, self.name)]

    def download_as_string(self, *args: Any, **kwargs: Any) -> bytes:
        return self.download_as_bytes(*args, **kwargs)


class ReadBucket:
    def __init__(self, storage: "ReadStorage", name: str) -> None:
        self.storage, self.name = storage, name

    def blob(self, name: str, *args: Any, **kwargs: Any) -> ReadBlob:
        return ReadBlob(self.storage, self.name, name)

    def get_blob(self, name: str, *args: Any, **kwargs: Any) -> ReadBlob:
        return ReadBlob(self.storage, self.name, name)


class ReadStorage:
    """Stands in for `google.cloud.storage.Client`: `bucket(name)` → `blob(name)` → `download_as_bytes()`."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        self.reads: list[tuple[str, str]] = []

    def bucket(self, name: str, *args: Any, **kwargs: Any) -> ReadBucket:
        return ReadBucket(self, name)

    def get_bucket(self, name: str, *args: Any, **kwargs: Any) -> ReadBucket:
        return ReadBucket(self, name)


def make_files(storage: ReadStorage) -> Files:
    return Files(lambda: storage, BUCKET, call_timeout_s=10)


# ------------------------------------------------------------------ the app


class DocApp:
    """The app at `NOW`, two accounts (`SUB` mama, `SUB_2`), a fake `Files` (or none), a Berlin calendar."""

    def __init__(self, *, with_files: bool = True) -> None:
        self.config: Config = make_config()
        self.store = BrokenStore()
        for sub in (SUB, SUB_2):
            self.store.set(
                sub,
                access.TOKENS_PATH,
                access.tokens_document(
                    Tokens(
                        access_token="at-1", refresh_token="rt-1", id_token="idt-1", scopes=frozenset(SCOPES)
                    ),
                    NOW,
                ),
            )
        self.files = ReadingFiles()
        self.calendar = ZoneCalendar()
        self.ai = DocAI()
        app = create_app(
            self.config,
            self.store,
            cast(GoogleAuth, FakeGoogle()),
            AppClock(NOW),
            ai=cast(AI, self.ai),
            calendar=lambda session, started: cast(GoogleWork, self.calendar),
            files=cast(Files, self.files) if with_files else None,
        )
        self.app = app
        self.client = self.signed_in(SUB, MAMA)
        self.client_b = self.signed_in(SUB_2, "second@example.com")
        self.signed_out = TestClient(
            app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        self.world = Docs(
            ai=self.ai,
            store=self.store,
            config=self.config,
            session=self.session_of(SUB),
            calendar=self.calendar,
        )

    def signed_in(self, sub: str, email: str, at: datetime = NOW) -> TestClient:
        client = TestClient(
            self.app, base_url="https://testserver", follow_redirects=False, raise_server_exceptions=False
        )
        client.cookies.set(
            "mm_session", access.session_cookie_value(sub, email, at, key=self.config.session_key)
        )
        return client

    @staticmethod
    def session_of(sub: str) -> Session:
        return Session(account_id=sub, google_credentials=lambda: Credentials("at-test"))

    def put_file(
        self,
        sub: str,
        material_id: str,
        data: bytes,
        mime: str,
        case_id: str | None = "c-1",
        *,
        with_uri: bool = True,
        kind: str = "photo",
    ) -> None:
        """A material of `sub` with its object in the fake `Files`."""
        uri = self.files.put(sub, material_id, data, mime) if with_uri else None
        record = material_data(kind, f"текст {material_id}", case_id, mime=mime, gs_uri=uri, created=T1)
        self.store.set(sub, f"{case_module.MATERIALS}/{material_id}", record)

    def put_note(self, sub: str, material_id: str) -> None:
        record = material_data("note", "нотатка", "c-1", mime=None, gs_uri=None, created=T1)
        self.store.set(sub, f"{case_module.MATERIALS}/{material_id}", record)
