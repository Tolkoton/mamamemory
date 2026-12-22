"""Дані одного акаунта у Firestore: усі шляхи — від `accounts/{sub}/`, і нічого поза ним.

Джерело: docs/architecture.md — 2.2 «Сховище», «Спільні домовленості» (напрям залежностей, налаштування, час),
3.1 (таблиця маминих даних, «Терпимість до старих документів», «Ідентифікатори»), 3.4, 3.5; docs/essence.md
урок 45 (явні credentials), E-02; docs/adr/0001, 0004; «мають бути мультитенант там зразу» [власник, 2026-11-06];
старий код (гілка `backup/before-rewrite-2026-12-17`): `integrations/store.py` — `document_path`,
`FirestoreStore.transact`; `cases/__init__.py` — `_material_from`, `_case_from`, `_save_material`, `_save_case`;
`cases/worklog.py` — `_entry`.

Не робить: запитів через кілька акаунтів (крім переліку id для Пульта), видалення, нових полів у старих
колекціях (правило сумісності 3.4).
"""

import functools
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import google.auth
from google.cloud import firestore

from mamamemory.base import config

ROOT = "accounts"
CASES = "cases"
MATERIALS = "materials"
WORK = "work"

Decide = Callable[[dict[str, Any] | None], dict[str, Any] | None]
"""`decide(current) -> новий вміст документа`, або None — нічого не писати."""


class BadForm(ValueError):
    """Документ без обов'язкового поля; у тексті — шлях і назва поля, без змісту."""


@functools.cache
def firestore_client(project: str, database: str) -> firestore.Client:
    """Єдине місце, де створюється клієнт Firestore: завжди з названою базою і явними credentials (урок 45)."""
    if database in ("", "(default)"):
        # у проєкті є база `(default)` у us-central1: клієнт без назви мовчки писав би у США (2.1)
        raise config.ConfigRefused(f"база Firestore без назви: {database!r}")
    credentials, _ = google.auth.default()
    return firestore.Client(project=project, database=database, credentials=credentials)


def _client() -> firestore.Client:
    settings = config.load()
    return firestore_client(settings.gcp_project, settings.firestore_database)


def _check_segment(segment: str, what: str) -> None:
    if segment in ("", ".", "..") or "/" in segment:
        raise ValueError(f"неприйнятний {what}: {segment!r}")


class Account:
    """Дані одного акаунта: шлях лише `accounts/{sub}/{path}`, де `path` веде до документа."""

    def __init__(self, sub: str) -> None:
        _check_segment(sub, "акаунт")
        self.sub = sub

    def path(self, path: str) -> str:
        """Повний шлях документа під акаунтом; шлях не до документа чи з неприйнятним сегментом — ValueError."""
        segments = path.split("/")
        if len(segments) % 2 != 0:
            raise ValueError(f"шлях має вести до документа (парна кількість сегментів): {path!r}")
        for segment in segments:
            _check_segment(segment, "сегмент шляху")
        return "/".join([ROOT, self.sub, *segments])

    def list(self, collection: str) -> list[tuple[str, dict[str, Any]]]:
        """Документи однієї колекції під акаунтом: `[(id, вміст)]`; шлях `collection` веде до колекції
        (непарна кількість сегментів), вкладених колекцій не читає."""
        segments = collection.split("/")
        if len(segments) % 2 != 1:
            raise ValueError(f"шлях має вести до колекції (непарна кількість сегментів): {collection!r}")
        for segment in segments:
            _check_segment(segment, "сегмент шляху")
        full = "/".join([ROOT, self.sub, *segments])
        return [(snapshot.id, snapshot.to_dict() or {}) for snapshot in _client().collection(full).stream()]

    def get(self, path: str) -> dict[str, Any] | None:
        snapshot = _client().document(self.path(path)).get()
        if not snapshot.exists:
            return None
        return snapshot.to_dict() or {}

    def set(self, path: str, data: dict[str, Any]) -> datetime:
        """Пише документ цілком; повертає час запису, який назвав Firestore."""
        result = _client().document(self.path(path)).set(data)
        written: datetime = result.update_time
        return written

    def change(self, path: str, decide: Decide) -> dict[str, Any] | None:
        """Читання й запис одного документа однією транзакцією; повертає записане або None."""
        client = _client()
        reference = client.document(self.path(path))

        @firestore.transactional
        def run(transaction: firestore.Transaction) -> dict[str, Any] | None:
            snapshot = reference.get(transaction=transaction)
            written = decide((snapshot.to_dict() or {}) if snapshot.exists else None)
            if written is not None:
                transaction.set(reference, written)
            return written

        result: dict[str, Any] | None = run(client.transaction())
        return result


def account_ids(client: firestore.Client) -> list[str]:
    """Id усіх акаунтів — лише для Пульта. Самих документів `accounts/{sub}` може не бути, є лише вкладені
    колекції, тому — `list_documents()`, а не запит."""
    return [reference.id for reference in client.collection(ROOT).list_documents()]


# ------------------------------------------------------------------ старі форми (3.1)


@dataclass(frozen=True)
class Case:
    case_id: str
    name: str
    description: str
    created: datetime
    stale: bool


@dataclass(frozen=True)
class Material:
    material_id: str
    kind: str
    text: str
    state: str
    case_id: str | None
    pending_case: str | None
    gs_uri: str | None
    mime: str | None
    created: datetime
    in_description: bool
    asked: str | None
    summary: str | None


@dataclass(frozen=True)
class WorkEntry:
    entry_id: str
    text: str
    at: datetime


def read_case(case_id: str, data: dict[str, Any]) -> Case:
    where = f"{CASES}/{case_id}"
    _require(where, data, ("name", "created"))
    return Case(
        case_id=case_id,
        name=data["name"],
        description=data.get("description") or "",
        created=_moment(where, data["created"]),
        stale=bool(data.get("stale")),
    )


def read_material(material_id: str, data: dict[str, Any]) -> Material:
    where = f"{MATERIALS}/{material_id}"
    _require(where, data, ("kind", "text", "state", "created"))
    return Material(
        material_id=material_id,
        kind=data["kind"],
        text=data["text"],
        state=data["state"],
        case_id=data.get("case_id"),
        pending_case=data.get("pending_case"),
        gs_uri=data.get("gs_uri"),
        mime=data.get("mime"),
        created=_moment(where, data["created"]),
        in_description=bool(data.get("in_description")),
        asked=data.get("asked") or ("create" if data["state"] == "pending" else None),
        summary=data.get("summary"),
    )


def read_work(entry_id: str, data: dict[str, Any]) -> WorkEntry | None:
    """Запис «працюю над»; без чинного `at` (немає, не час, без поясу) — None: такий запис пропускається."""
    value = data.get("at")
    if isinstance(value, datetime):
        at = value
    else:
        try:
            at = datetime.fromisoformat(str(value))
        except ValueError:
            return None
    if at.tzinfo is None:
        return None
    return WorkEntry(entry_id=entry_id, text=str(data.get("text", "")), at=at)


def write_case(account: Account, case: Case) -> datetime:
    """Пише папку рівно полями таблиці 3.1; `created` — ISO 8601 UTC."""
    data = {
        "name": case.name,
        "description": case.description,
        "created": _iso(case.created),
        "stale": case.stale,
    }
    return account.set(f"{CASES}/{case.case_id}", data)


def write_material(account: Account, material: Material) -> datetime:
    """Пише матеріал рівно полями таблиці 3.1; `created` — ISO 8601 UTC."""
    data = {
        "kind": material.kind,
        "text": material.text,
        "state": material.state,
        "case_id": material.case_id,
        "pending_case": material.pending_case,
        "gs_uri": material.gs_uri,
        "mime": material.mime,
        "created": _iso(material.created),
        "in_description": material.in_description,
        "asked": material.asked,
        "summary": material.summary,
    }
    return account.set(f"{MATERIALS}/{material.material_id}", data)


def _require(where: str, data: dict[str, Any], fields: tuple[str, ...]) -> None:
    missing = [field for field in fields if data.get(field) is None]
    if missing:
        raise BadForm(f"{where}: немає {', '.join(missing)}")


def _moment(where: str, value: Any) -> datetime:
    if isinstance(value, datetime):
        moment = value
    else:
        try:
            moment = datetime.fromisoformat(str(value))
        except ValueError:
            raise BadForm(f"{where}: created не час ISO 8601") from None
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat()
