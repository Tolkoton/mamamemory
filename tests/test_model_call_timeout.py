"""Виклик моделі не висить: клієнт Gemini має межу `CALL_TIMEOUT_S` на кожен HTTP-виклик
(2026-11-16, «нескінченне
«Розпізнаю…»»: два запити розпізнавання висіли, доки власник не перезавантажив сторінку)."""

import importlib
import sys
from typing import Any

import pytest
from google import genai

from tests.test_entrypoint import environ


def test_the_gemini_client_has_the_call_timeout_in_milliseconds(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in environ(CALL_TIMEOUT_S="15").items():
        monkeypatch.setenv(name, value)
    sys.modules.pop("mamamemory.main", None)
    main = importlib.import_module("mamamemory.main")
    built: list[dict[str, Any]] = []

    def client(**kwargs: Any) -> object:
        built.append(kwargs)
        return object()

    monkeypatch.setattr(genai, "Client", client)
    main._genai_client(main.config)
    assert len(built) == 1
    options = built[0].get("http_options")
    assert options is not None and options.timeout == 15_000, built
    sys.modules.pop("mamamemory.main", None)
