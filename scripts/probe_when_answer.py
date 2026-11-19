"""Probe, real model: what does `parse_when` answer when a new request comes under a pending «Коли «X»?»?

The owner, 2026-11-19 13:35: under yesterday's «Коли «Fitter завдання Finanzamt Umsatzsteuermittel»?
Скажіть день і годину.» the phrase «Додай на 24 грудня …» got the same question back. `try_answer_when`
re-asks when the model says `is_answer: true` and names no day and no hour. This prints the model's JSON
for the owner's phrase and a few neighbours, RUNS times each, on the models `load_config` gives the server.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python scripts/probe_when_answer.py
"""

import json
import os
import sys
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from google import genai

from mamamemory import planning
from mamamemory.config import EU_TTS_ENDPOINT, FIRESTORE_DATABASE, Config, load_config
from mamamemory.integrations.ai import AI

RUNS = int(os.environ.get("RUNS", "5"))
TASK = {"title": "Fitter завдання Finanzamt Umsatzsteuermittel", "constraints": {}}
OWNER = (
    "Додай на 24 грудня к- 4 грудня, 24 грудня, карту привітати Раймунда, Петера, Кока, Маркуса. "
    "Е-е, українців з GDG Гетьмана і Лучницю."
)
PHRASES = [
    OWNER,
    "Додай задачу купити хліб на п'ятницю",
    "видали задачу купити ліки",
    "у четвер о десятій",
    "не знаю",
]


def _config() -> Config:
    """`load_config` over the server's regions, secrets stubbed: the models as on the server."""
    return load_config(
        {
            "GCP_PROJECT": os.environ["GCP_PROJECT"],
            "VERTEX_LOCATION": os.environ.get("VERTEX_LOCATION", "eu"),
            "FIRESTORE_DATABASE": FIRESTORE_DATABASE, "TTS_ENDPOINT": EU_TTS_ENDPOINT,
            "REGION": "europe-west3",
            "OAUTH_CLIENT_ID": "-", "OAUTH_CLIENT_SECRET": "-", "SESSION_KEY": "-", "SESSION_MAX_AGE_S": "1",
            "LOGIN_MAX_AGE_S": "1", "BASE_URL": "-", "REQUEST_TIMEOUT_S": "60", "CALL_TIMEOUT_S": "15",
        }
    )  # fmt: skip


def main() -> int:
    config = _config()
    client = genai.Client(vertexai=True, project=config.gcp_project, location=config.vertex_location)
    ai = AI(lambda: client, config)
    now = datetime(2026, 11, 19, 12, 35, tzinfo=UTC)
    zone = ZoneInfo("Europe/Berlin")
    print(f"parse_when model: {config.models['parse_when'].model}")
    for phrase in PHRASES:
        for run in range(1, RUNS + 1):
            answer = ai.generate_json(
                "parse_when", planning._when_prompt(phrase, TASK, now, zone), planning.WHEN_SCHEMA
            )
            print(f"#{run} «{phrase[:40]}…» -> {json.dumps(answer, ensure_ascii=False)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
