"""Вивантаження трас для датасету eval (F8 S4, trace-candidates): `mamamemory.trace_export.main` над цим
репозиторієм, справжнім `gcloud logging read` сховища `mamamemory-turns` і годинником (`docs/infra.md`):

    DAYS=7 [DRAFT=<message_id>,…] uv run python scripts/export_turns.py
"""

import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mamamemory import trace_export

REPO = Path(__file__).resolve().parents[1]


def _gcloud(filter: str, form: str) -> str:
    """Вивід `gcloud logging read`; код ≠ 0 — виняток."""
    done = subprocess.run(trace_export.gcloud_args(filter, form), capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"gcloud повернув код {done.returncode}: {done.stderr.strip()}")
    return done.stdout


def _turns(filter: str) -> list[dict[str, Any]]:
    """`jsonPayload` кожного запису."""
    return [entry["jsonPayload"] for entry in json.loads(_gcloud(filter, "json") or "[]")]


def _ids(filter: str) -> list[str]:
    """`jsonPayload.account` кожного запису, рядок на запис."""
    return [
        line.strip() for line in _gcloud(filter, "value(jsonPayload.account)").splitlines() if line.strip()
    ]


if __name__ == "__main__":
    sys.exit(trace_export.main(REPO, os.environ, _turns, _ids, lambda: datetime.now(UTC), print))
