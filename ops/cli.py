"""Пульт: команда `mm` — читає профіль `deploy/dev.toml`, ставить його `[env]` і секрети `[secrets]` у змінні
середовища й кличе продукт.

Джерело: docs/architecture.md — 2.13 «Пульт», 2.1 «Основа» («Справжній запуск»), «Спільні домовленості»
(«Налаштування», «Вивід `mm`»), 6.2, 9.2 П2, розділ 8, картки 01 і 02.
Значень секретів `mm` не друкує ніде; `mm about` без `--ready` секретів не читає.
"""

import argparse
import functools
import os
import sys
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import google.auth
from google.api_core import exceptions as api_exceptions
from google.auth import exceptions as auth_exceptions
from google.cloud import firestore_admin_v1, secretmanager

from mamamemory.base import config
from mamamemory.store import files
from ops import probes

PROFILE = Path(__file__).resolve().parent.parent / "deploy" / "dev.toml"
DATABASE_LOCATION = "europe-west3"
"""Де має бути база: «Firestore (названа база, Native, `europe-west3`)» (2.2)."""

_SERVICE_ERRORS = (api_exceptions.GoogleAPICallError, auth_exceptions.GoogleAuthError)


def _profile() -> dict[str, Any]:
    with PROFILE.open("rb") as file:
        return tomllib.load(file)


def _apply_env(profile: Mapping[str, Any]) -> None:
    for name, value in profile.get("env", {}).items():
        os.environ[name] = str(value)


def _reason(error: Exception) -> str:
    if isinstance(error, api_exceptions.GoogleAPICallError):
        return f"{type(error).__name__} ({error.code}): {error.message}"
    return f"{type(error).__name__}: {error}"


@functools.cache
def _secret_client() -> secretmanager.SecretManagerServiceClient:
    credentials, _ = google.auth.default()
    return secretmanager.SecretManagerServiceClient(credentials=credentials)


def _read_secret(name: str) -> tuple[bytes | None, str | None]:
    """(значення, None) або (None, причина з відповіді Secret Manager)."""
    path = f"projects/{os.environ['GCP_PROJECT']}/secrets/{name}/versions/latest"
    try:
        response = _secret_client().access_secret_version(name=path)
    except _SERVICE_ERRORS as error:
        return None, _reason(error)
    return response.payload.data, None


def _apply_secrets(profile: Mapping[str, Any]) -> dict[str, str | None]:
    """Ставить секрети `[secrets]` у змінні середовища байт у байт, без `strip`; повертає назва секрету → причина
    (None — прочитано). Не прочитано — змінної немає, і `config.secret()` відмовить сам."""
    reasons: dict[str, str | None] = {}
    for variable, name in profile.get("secrets", {}).items():
        value, reason = _read_secret(name)
        if value is not None:
            try:
                os.environ[variable] = os.fsdecode(value)
            except ValueError:
                reason = "значення не ставиться у змінну середовища"
        if reason is not None:
            os.environ.pop(variable, None)
            print(f"секрет {variable} ({name}) не прочитано: {reason}", file=sys.stderr)
        reasons[name] = reason
    return reasons


def _about(args: argparse.Namespace) -> int:
    try:
        settings = config.load()
    except config.ConfigRefused as refused:
        print(f"налаштування не прийнято: {refused}")
        return 1
    print(f"база: {settings.firestore_database}")
    print(f"бакет: {settings.files_bucket}")
    print(f"регіон: {settings.region}")
    print(f"VERTEX_LOCATION: {settings.vertex_location}")
    print(f"TTS_ENDPOINT: {settings.tts_endpoint}")
    print(f"модель розмови: {settings.model_talk}")
    print(f"модель слуху: {settings.model_hear}")
    print(f"модель читання: {settings.model_read}")
    print(f"голос: {settings.voice}")

    variants = (
        ("продукційна база", {"FIRESTORE_DATABASE": "mamamemory"}),
        ("продукційний бакет", {"FILES_BUCKET": "pocket-lawyer-431614-mamamemory-files"}),
        ("неєвропейський регіон", {"REGION": "us-central1"}),
        ("порожня назва бази", {"FIRESTORE_DATABASE": ""}),
    )
    code = 0
    for label, change in variants:
        environ = {**os.environ, **change}
        try:
            config.load(environ)
        except config.ConfigRefused as refused:
            print(f"відмова: {label} — {refused}")
        else:
            print(f"НЕ відмовила: {label}")
            code = 1
    if args.ready and not _ready(settings, args.secrets, args.profile):
        code = 1
    return code


def _ready(settings: config.Settings, secrets: Mapping[str, str | None], profile: Mapping[str, Any]) -> bool:
    """Чи справжні dev-ресурси відповідають: база (назва й `locationId` із самого Firestore), бакет, секрети."""
    database_ok = _database_ready(settings)
    bucket_ok = _bucket_ready(settings)
    reasons = dict(secrets)
    account_secret = profile.get("ops", {}).get("account_secret")
    if account_secret:
        _, reasons[account_secret] = _read_secret(account_secret)
    else:
        print("секрет акаунта: у профілі немає [ops] account_secret")
    for name, reason in reasons.items():
        print(f"секрет {name}: {'читається' if reason is None else 'не читається — ' + reason}")
    secrets_ok = bool(account_secret) and all(reason is None for reason in reasons.values())
    return database_ok and bucket_ok and secrets_ok


def _database_ready(settings: config.Settings) -> bool:
    name = f"projects/{settings.gcp_project}/databases/{settings.firestore_database}"
    try:
        credentials, _ = google.auth.default()
        database = firestore_admin_v1.FirestoreAdminClient(credentials=credentials).get_database(name=name)
    except api_exceptions.NotFound:
        print(f"Firestore: бази {settings.firestore_database} немає")
        return False
    except _SERVICE_ERRORS as error:
        print(f"Firestore: базу не прочитано — {_reason(error)}")
        return False
    short = database.name.rsplit("/", 1)[-1]
    print(f"Firestore: база {short}, locationId {database.location_id}, тип {database.type_.name}")
    if short != settings.firestore_database or database.location_id != DATABASE_LOCATION:
        print(f"Firestore: база не та або не в {DATABASE_LOCATION}")
        return False
    return True


def _bucket_ready(settings: config.Settings) -> bool:
    try:
        location = files.bucket_location()
    except _SERVICE_ERRORS as error:
        print(f"Cloud Storage: бакет {settings.files_bucket} не прочитано — {_reason(error)}")
        return False
    if location is None:
        print(f"Cloud Storage: бакета {settings.files_bucket} немає")
        return False
    print(f"Cloud Storage: бакет {settings.files_bucket}, location {location}")
    return True


def _store_probe(args: argparse.Namespace) -> int:
    return probes.store_probe_clean() if args.clean else probes.store_probe()


def main() -> None:
    parser = argparse.ArgumentParser(prog="mm", description="Пульт «Маминої пам'яті»: dev-профіль deploy/dev.toml")
    commands = parser.add_subparsers(dest="command", required=True)
    about = commands.add_parser("about", help="чинні назви (база, бакет, регіон, моделі, голос) і чотири відмови")
    about.add_argument(
        "--ready", action="store_true", help="ще й чи справжні dev-база, бакет і секрети відповідають (без значень)"
    )
    about.set_defaults(run=_about)
    store = commands.add_parser("store", help="Сховище: проби справжнього Firestore")
    store_commands = store.add_subparsers(dest="store_command", required=True)
    probe = store_commands.add_parser(
        "probe", help="запис, читання, транзакція й видалення під accounts/probe-МІТКА/ у dev-базі"
    )
    probe.add_argument("--clean", action="store_true", help="видалити все під accounts/probe-* і сказати, скільки")
    probe.set_defaults(run=_store_probe)
    args = parser.parse_args()
    profile = _profile()
    _apply_env(profile)
    args.profile = profile
    args.secrets = {}
    if not (args.command == "about" and not args.ready):
        args.secrets = _apply_secrets(profile)
    sys.exit(args.run(args))
