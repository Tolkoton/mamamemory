"""Журнал: один JSON-рядок у stdout на подію; Cloud Logging забирає його сам.

Джерело: docs/architecture.md — «Спільні домовленості» («Журнал»), 2.1 «Основа». Тексту фраз, назв, токенів і
адрес у журнал не передають.
"""

import json
import sys
from typing import Any


def event(name: str, **fields: Any) -> None:
    record = {"event": name, **{key: value for key, value in fields.items() if key != "event"}}
    sys.stdout.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
    sys.stdout.flush()
