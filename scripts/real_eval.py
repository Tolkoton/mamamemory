"""Справжній eval (задача 501): `mamamemory.real_eval.main` над цим репозиторієм, справжнім клієнтом Vertex
(межа `call_timeout_s` на виклик, як `main._genai_client`) і `git`. Оператор (Сонько):

    nohup sh -c 'GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu \
        uv run python scripts/real_eval.py; echo "exit $?"' > evals/local/real-eval.log 2>&1 &

`ONLY=<id>,…` — лише ці розмови; `JUDGE_MODEL` — інший суддя; `DATASET` — інший файл набору.
"""

import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from google import genai
from google.genai import types

from mamamemory import real_eval
from mamamemory.config import Config

REPO = Path(__file__).resolve().parents[1]


def _client(config: Config, timeout_s: float) -> Any:
    """Як `main._genai_client`: межа на виклик (мс) — `call_timeout_s` сервера, у судді своя."""
    return genai.Client(
        vertexai=True,
        project=config.gcp_project,
        location=config.vertex_location,
        http_options=types.HttpOptions(timeout=int(timeout_s * 1000)),
    )


def _connect(app: Any) -> TestClient:
    """Застосунок у процесі за адресою https (cookie сесії — `secure`)."""
    return TestClient(app, base_url="https://testserver")


def _git(root: Path) -> tuple[str, bool]:
    """Коміт дерева і чи є незакомічені зміни під `src/`."""
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()
    status = subprocess.run(
        ["git", "status", "--porcelain", "--", "src"], cwd=root, check=True, capture_output=True, text=True
    ).stdout
    return commit, bool(status.strip())


if __name__ == "__main__":
    sys.exit(real_eval.main(REPO, os.environ, _client, _connect, _git, lambda: datetime.now(UTC), print))
