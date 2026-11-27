# /// script
# requires-python = ">=3.12"
# dependencies = ["google-cloud-texttospeech>=2.29"]
# ///
"""Spike (owner feedback 003, 2026-11-27 «мама хоче чоловічий голос»): the same Ukrainian card text in four
male Gemini-TTS voices on `eu`, so the owner's mother can choose by ear. Writes one MP3 per voice to
poc/out/male-voices/<voice>.mp3 (MP3 plays on any phone; the app itself keeps OGG Opus) and the seconds,
bytes and errors to .engine/artifacts/spikes/male-voice-samples-2026-11-27.json.

    GOOGLE_CLOUD_PROJECT=pocket-lawyer-431614 uv run poc/spike_male_voices.py
"""

import json
import time
from pathlib import Path
from typing import Any

import google.cloud.texttospeech as texttospeech
from google.api_core.client_options import ClientOptions

ROOT = Path(__file__).resolve().parents[1]
VOICES = ("Charon", "Iapetus", "Algieba", "Achird")
TEXT = (
    "На сьогодні: о десятій — пацієнт Вольф, о п'ятнадцятій — аптека. "
    "Задачі без часу: оплатити світло, подзвонити нотаріусу щодо договору."
)
OUT = ROOT / "poc/out/male-voices"
REPORT = ROOT / ".engine/artifacts/spikes/male-voice-samples-2026-11-27.json"


def main() -> None:
    client = texttospeech.TextToSpeechClient(
        client_options=ClientOptions(api_endpoint="eu-texttospeech.googleapis.com")
    )
    OUT.mkdir(parents=True, exist_ok=True)
    results: dict[str, Any] = {}
    for name in VOICES:
        started = time.monotonic()
        try:
            response = client.synthesize_speech(
                input=texttospeech.SynthesisInput(text=TEXT),
                voice=texttospeech.VoiceSelectionParams(
                    language_code="uk-UA", name=name, model_name="gemini-2.5-flash-tts"
                ),
                audio_config=texttospeech.AudioConfig(audio_encoding=texttospeech.AudioEncoding.MP3),
                timeout=30,
            )
            (OUT / f"{name}.mp3").write_bytes(response.audio_content)
            results[name] = {
                "seconds": round(time.monotonic() - started, 2),
                "audio_bytes": len(response.audio_content),
                "file": f"poc/out/male-voices/{name}.mp3",
            }
        except Exception as exc:
            results[name] = {
                "seconds": round(time.monotonic() - started, 2),
                "error": f"{type(exc).__name__}: {str(exc)[:200]}",
            }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps({"text": TEXT, "voices": results}, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
