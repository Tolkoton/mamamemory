"""Time the transcription of the PoC 2 recordings: `speech` as deployed (transcribe = gemini-3.8-flash `low`)
and the same model with other thinking levels — `medium` is the owner's 2026-11-27
«ТТС перестав на 3.8 Medium». Prints seconds per call and the heard text.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python scripts/time_transcribe.py
"""

import os
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from google import genai

from mamamemory.config import DEFAULT_MODELS, Config, ModelChoice
from mamamemory.integrations.ai import speech

FILES = sorted(Path("poc/out/poc2-audio").glob("*.ogg"))
VARIANTS = {
    "as deployed": DEFAULT_MODELS["transcribe"],
    "thinking minimal": ModelChoice(DEFAULT_MODELS["transcribe"].model, "minimal"),
    "thinking medium": ModelChoice(DEFAULT_MODELS["transcribe"].model, "medium"),
}


def _config(choice: ModelChoice) -> Config:
    return Config(
        gcp_project=os.environ["GCP_PROJECT"], firestore_database="mamamemory", vertex_location="eu",
        tts_endpoint="eu-texttospeech.googleapis.com", region="europe-west3", oauth_client_id="-",
        oauth_client_secret="-", session_key="-", session_max_age_s=1, login_max_age_s=1, base_url="-",
        request_timeout_s=60, call_timeout_s=15, models={**DEFAULT_MODELS, "transcribe": choice},
    )  # fmt: skip


def main() -> int:
    client = genai.Client(
        vertexai=True, project=os.environ["GCP_PROJECT"], location=os.environ.get("VERTEX_LOCATION", "eu")
    )
    for label, choice in VARIANTS.items():
        for path in FILES:
            started = time.monotonic()
            try:
                text = speech(
                    path.read_bytes(),
                    "audio/ogg",
                    language="uk",
                    deadline=datetime.now(UTC) + timedelta(seconds=60),
                    client=client,
                    config=_config(choice),
                )
            except Exception as exc:
                text = f"ERROR {type(exc).__name__}: {exc}"[:200]
            print(f"{label:17} {path.name} {time.monotonic() - started:5.1f}s  {text[:80]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
