"""Проби справжніх сервісів: `mm store probe` питає dev-базу Firestore, а з `--file` — dev-бакет, і друкує
їхні відповіді (П2).

Джерело: docs/architecture.md — 2.2 «Сховище» («Справжній запуск»), 2.13 «Пульт», 6.2, 9.2 П2, розділ 8 рядки 02
і 04; docs/essence.md E-60.
Пише лише під `accounts/probe-МІТКА/` і об'єктами `probe-МІТКА/…`; змісту людей не читає й не друкує, змісту
файла не друкує (лише довжина, sha256, тип). Видалення — лише тут, клієнтом зі `store`: у продукті видалення немає.
"""

import hashlib
import mimetypes
import secrets
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mamamemory.base import config
from mamamemory.store import files
from mamamemory.store.account import ROOT, Account, account_ids, firestore_client

PROBE_PREFIX = "probe-"
PROBE_PATH = "probe/check"


def store_probe() -> int:
    """Запис, читання, зміна транзакцією, видалення й читання після видалення під `accounts/probe-МІТКА/`."""
    settings = config.load()
    client = firestore_client(settings.gcp_project, settings.firestore_database)
    label = secrets.token_hex(4)
    account = Account(PROBE_PREFIX + label)
    print(f"база: {settings.firestore_database}")
    print(f"мітка: {label}")
    print(f"шлях: {account.path(PROBE_PATH)}")

    data: dict[str, Any] = {"label": label, "n": 1, "at": datetime.now(UTC).isoformat()}
    written_at = account.set(PROBE_PATH, data)
    print(f"set: записано, час запису Firestore {written_at.isoformat()}")

    read = account.get(PROBE_PATH)
    print(f"get: {read}")
    ok = read == data

    def bump(current: dict[str, Any] | None) -> dict[str, Any] | None:
        if current is None:
            return None
        return {**current, "n": current["n"] + 1}

    changed = account.change(PROBE_PATH, bump)
    print(f"change (транзакція): записано {changed}")
    after_change = account.get(PROBE_PATH)
    print(f"get після change: {after_change}")
    ok = ok and changed is not None and changed["n"] == 2 and after_change == changed

    deleted = client.document(account.path(PROBE_PATH)).delete()
    print(f"delete: час видалення Firestore {deleted}")

    after_delete = account.get(PROBE_PATH)
    print(f"get після delete: {after_delete}")
    ok = ok and after_delete is None

    print("проба: усе відповіло як очікувано" if ok else "проба: відповідь не та, що очікувано")
    return 0 if ok else 1


def _refusal(sub: str, material_id: str) -> str | None:
    """Текст відмови `open_own`; None — файл відкрився (а мав не відкритися)."""
    try:
        files.open_own(sub, material_id)
    except FileNotFoundError as error:
        return f"{type(error).__name__}: {error}"
    return None


def file_probe(path: Path, keep: bool) -> int:
    """`put` справжнього файла під `probe-МІТКА/`, `open_own` зі звіркою байтів і типу, дві відмови
    (той самий id під чужим акаунтом і неіснуючий id під своїм), прибирання (без `--keep`)."""
    settings = config.load()
    data = path.read_bytes()
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    label = secrets.token_hex(4)
    sub = PROBE_PREFIX + label
    material_id = "m-" + secrets.token_hex(8)
    print(f"бакет: {settings.files_bucket}")
    print(f"мітка: {label}")
    print(f"файл: {path.name}, байтів {len(data)}, sha256 {hashlib.sha256(data).hexdigest()}, тип {mime}")

    gs_uri = files.put(sub, material_id, data, mime)
    print(f"put: {gs_uri}")
    blob = files.storage_client().bucket(settings.files_bucket).get_blob(files.object_name(sub, material_id))
    print(
        f"Cloud Storage: об'єкт є — {blob is not None}, size {blob.size if blob else None}, "
        f"contentType {blob.content_type if blob else None}, generation {blob.generation if blob else None}"
    )

    read, read_type = files.open_own(sub, material_id)
    same = read == data and read_type == mime
    print(f"open_own: байтів {len(read)}, sha256 {hashlib.sha256(read).hexdigest()}, тип {read_type}")
    print(f"open_own: байти й тип збігаються — {'так' if same else 'ні'}")

    foreign = _refusal(sub + "-x", material_id)
    missing = _refusal(sub, "m-" + secrets.token_hex(8))
    print(f"open_own той самий id під {sub}-x: {foreign or 'ВІДКРИВСЯ'}")
    print(f"open_own неіснуючий id під {sub}: {missing or 'ВІДКРИВСЯ'}")
    refusals_same = foreign is not None and foreign == missing
    print(f"відмови однакові: {'так' if refusals_same else 'ні'}")

    if keep:
        print(f"лишено: id {material_id}, gs_uri {gs_uri}")
        removed = True
    else:
        bucket = files.storage_client().bucket(settings.files_bucket)
        bucket.blob(files.object_name(sub, material_id)).delete(timeout=settings.call_timeout_s)
        removed = bucket.get_blob(files.object_name(sub, material_id)) is None
        print(f"delete: об'єкт прибрано — {'так' if removed else 'ні'}")

    ok = blob is not None and same and refusals_same and removed
    print("проба: усе відповіло як очікувано" if ok else "проба: відповідь не та, що очікувано")
    return 0 if ok else 1


def store_probe_clean() -> int:
    """Видаляє все під `accounts/probe-*` у dev-базі й друкує, скільки."""
    settings = config.load()
    client = firestore_client(settings.gcp_project, settings.firestore_database)
    probes = [sub for sub in account_ids(client) if sub.startswith(PROBE_PREFIX)]
    documents = sum(client.recursive_delete(client.collection(ROOT).document(sub)) for sub in probes)
    print(f"база: {settings.firestore_database}")
    print(f"прибрано: акаунтів-проб {len(probes)}, документів {documents}")
    return 0
