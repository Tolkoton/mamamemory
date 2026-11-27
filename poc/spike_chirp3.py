"""Spike (owner 2026-11-27 «Подивись, чи є спеціальні speech-to-text моделі. І якщо є, то постав, а якщо ні,
то лишай на лов.»): Cloud Speech-to-Text Chirp 3 on `eu` against the deployed transcription (`speech`,
gemini-3.8-flash `low`) on the 10 PoC 2 recordings — key words heard (PoC 2 scoring) and seconds per call.
Chirp 3 three ways: `uk-UA`, `uk-UA` + `de-DE`, `auto`. Writes
.engine/artifacts/spikes/chirp3-vs-gemini-2026-11-27.json.

    GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu \
        uv run --with google-cloud-speech python poc/spike_chirp3.py
"""

import importlib.util
import json
import os
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

from google import genai
from google.api_core.client_options import ClientOptions
from google.cloud.speech_v2 import SpeechClient
from google.cloud.speech_v2.types import cloud_speech

from mamamemory.config import DEFAULT_MODELS
from mamamemory.integrations.ai import speech

ROOT = Path(__file__).resolve().parents[1]
FILES = sorted((ROOT / "poc/out/poc2-audio").glob("*.ogg"))
CHIRP = {"chirp_3 uk-UA": ["uk-UA"], "chirp_3 uk-UA+de-DE": ["uk-UA", "de-DE"], "chirp_3 auto": ["auto"]}
REPORT = ROOT / ".engine/artifacts/spikes/chirp3-vs-gemini-2026-11-27.json"


def _load(path: Path) -> ModuleType:
    """A sibling script as a module (PoC 2 sentences and scoring, the timing script's `_config`)."""
    spec = importlib.util.spec_from_file_location(path.stem, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _chirp(client: SpeechClient, project: str, languages: list[str], audio: bytes) -> str:
    config = cloud_speech.RecognitionConfig(
        auto_decoding_config=cloud_speech.AutoDetectDecodingConfig(),
        language_codes=languages,
        model="chirp_3",
        features=cloud_speech.RecognitionFeatures(enable_automatic_punctuation=True),
    )
    request = cloud_speech.RecognizeRequest(
        recognizer=f"projects/{project}/locations/eu/recognizers/_", config=config, content=audio
    )
    response = client.recognize(request=request, timeout=60)
    return " ".join(r.alternatives[0].transcript for r in response.results if r.alternatives).strip()


def _row(poc2: ModuleType, label: str, path: Path, call: Callable[[bytes], str]) -> dict[str, Any]:
    keys = poc2.SENTENCES[int(path.stem) - 1][1]
    row: dict[str, Any] = {"variant": label, "file": path.name}
    started = time.monotonic()
    try:
        text = call(path.read_bytes())
    except Exception as exc:
        return row | {
            "seconds": round(time.monotonic() - started, 2),
            "error": f"{type(exc).__name__}: {exc}"[:240],
        }
    found = poc2.key_words_found(text, keys)
    missed = [k for k in keys if k not in found]
    return row | {"seconds": round(time.monotonic() - started, 2), "text": text, "keys": len(keys),
                  "found": len(found), "missed": missed}  # fmt: skip


def _totals(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    totals: dict[str, dict[str, Any]] = {}
    for row in rows:
        total = totals.setdefault(row["variant"], {"found": 0, "keys": 0, "errors": 0, "seconds": []})
        if "error" in row:
            total["errors"] += 1
            continue
        total["found"] += row["found"]
        total["keys"] += row["keys"]
        total["seconds"].append(row["seconds"])
    for total in totals.values():
        seconds = sorted(total.pop("seconds"))
        total["mean_s"] = round(sum(seconds) / len(seconds), 2) if seconds else None
        total["max_s"] = seconds[-1] if seconds else None
    return totals


def main() -> int:
    poc2 = _load(ROOT / "poc/poc2_voice.py")
    deployed = _load(ROOT / "scripts/time_transcribe.py")._config(DEFAULT_MODELS["transcribe"])
    project = os.environ["GCP_PROJECT"]
    gemini = genai.Client(vertexai=True, project=project, location=os.environ.get("VERTEX_LOCATION", "eu"))
    chirp = SpeechClient(client_options=ClientOptions(api_endpoint="eu-speech.googleapis.com"))

    def heard(audio: bytes) -> str:
        deadline = datetime.now(UTC) + timedelta(seconds=60)
        return speech(audio, "audio/ogg", language="uk", deadline=deadline, client=gemini, config=deployed)

    def chirped(languages: list[str]) -> Callable[[bytes], str]:
        return lambda audio: _chirp(chirp, project, languages, audio)

    rows: list[dict[str, Any]] = []
    for path in FILES:
        rows.append(_row(poc2, "gemini-3.8-flash low", path, heard))
        for label, languages in CHIRP.items():
            rows.append(_row(poc2, label, path, chirped(languages)))
    totals = _totals(rows)
    REPORT.write_text(json.dumps({"totals": totals, "rows": rows}, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(totals, ensure_ascii=False, indent=2))
    for row in rows:
        result = row.get("error") or f"{row['found']}/{row['keys']} {row['text'][:100]}"
        print(row["variant"], row["file"], row["seconds"], result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
