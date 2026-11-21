"""Прогін датасету eval на моделях сервера (F8 S3, eval-run): `mamamemory.eval_run.main` над цим репозиторієм,
справжнім клієнтом Vertex (межа `call_timeout_s` на виклик, як `main._genai_client`) і `git`.

Оператор запускає перед викладкою, що змінює модель, підказку чи схему розбору (`docs/infra.md`):

    nohup sh -c 'GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu \
        uv run python scripts/eval_run.py; echo "exit $?"' > evals/local/eval-run.log 2>&1 &
"""

import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from google import genai
from google.genai import types

from mamamemory import eval_run
from mamamemory.config import Config

REPO = Path(__file__).resolve().parents[1]


def _client(config: Config) -> Any:
    """Як `main._genai_client`: межа `call_timeout_s` на виклик (мс)."""
    return genai.Client(
        vertexai=True,
        project=config.gcp_project,
        location=config.vertex_location,
        http_options=types.HttpOptions(timeout=config.call_timeout_s * 1000),
    )


def _git(root: Path) -> tuple[str, bool]:
    """Коміт дерева і чи є незакомічені зміни під `src/` чи `evals/` (`evals/local/` — поза git)."""
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True, text=True
    ).stdout.strip()
    status = subprocess.run(
        ["git", "status", "--porcelain", "--", "src", "evals"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return commit, bool(status.strip())


if __name__ == "__main__":
    sys.exit(eval_run.main(REPO, os.environ, _client, _git, lambda: datetime.now(UTC), print))
