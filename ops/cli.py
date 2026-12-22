"""Пульт: команда `mm` — читає профіль `deploy/dev.toml`, ставить його `[env]` у змінні середовища й кличе продукт.

Джерело: docs/architecture.md — 2.13 «Пульт», 2.1 «Основа» («Справжній запуск»), розділ 8, картка 01.
Секретів `mm about` не читає й не друкує.
"""

import argparse
import os
import sys
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from mamamemory.base import config

PROFILE = Path(__file__).resolve().parent.parent / "deploy" / "dev.toml"


def _profile() -> dict[str, Any]:
    with PROFILE.open("rb") as file:
        return tomllib.load(file)


def _apply_env(profile: Mapping[str, Any]) -> None:
    for name, value in profile.get("env", {}).items():
        os.environ[name] = str(value)


def _about(_: argparse.Namespace) -> int:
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
    return code


def main() -> None:
    parser = argparse.ArgumentParser(prog="mm", description="Пульт «Маминої пам'яті»: dev-профіль deploy/dev.toml")
    commands = parser.add_subparsers(dest="command", required=True)
    about = commands.add_parser("about", help="чинні назви (база, бакет, регіон, моделі, голос) і чотири відмови")
    about.set_defaults(run=_about)
    args = parser.parse_args()
    _apply_env(_profile())
    sys.exit(args.run(args))
