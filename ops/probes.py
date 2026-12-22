"""Проби справжніх сервісів: `mm store probe` питає dev-базу Firestore і друкує її відповіді (П2).

Джерело: docs/architecture.md — 2.2 «Сховище» («Справжній запуск»), 2.13 «Пульт», 6.2, 9.2 П2, розділ 8 рядок 02.
Пише лише під `accounts/probe-МІТКА/`; змісту людей не читає й не друкує. Видалення — лише тут, клієнтом зі `store`:
у продукті видалення немає.
"""

import secrets
from datetime import UTC, datetime
from typing import Any

from mamamemory.base import config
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


def store_probe_clean() -> int:
    """Видаляє все під `accounts/probe-*` у dev-базі й друкує, скільки."""
    settings = config.load()
    client = firestore_client(settings.gcp_project, settings.firestore_database)
    probes = [sub for sub in account_ids(client) if sub.startswith(PROBE_PREFIX)]
    documents = sum(client.recursive_delete(client.collection(ROOT).document(sub)) for sub in probes)
    print(f"база: {settings.firestore_database}")
    print(f"прибрано: акаунтів-проб {len(probes)}, документів {documents}")
    return 0
