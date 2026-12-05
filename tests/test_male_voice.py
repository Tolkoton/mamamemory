"""Feedback 003 (.engine/feedback/003-male-voice.md): 🔊 read in a female voice (Kore).

The owner asked for a male one. Fixed in basics-1127 (ba8f75c): every 🔊 goes through `/api/speak` →
`tts.VOICE`, now Charon, and the answer names the voice (`X-Voice`). The states are those the record
answers «так» — every state whose voice column is «лише на 🔊»; they share the one route, so each is
checked on it."""

import pytest

from mamamemory.integrations import tts
from tests.read_aloud_world import THREE, FakeSpeaker, SpeakApp

STATES = [
    "J-1 S3", "J-1 S4", "J-1 S5", "J-1 S6", "J-1 S12",
    "J-2 S3", "J-2 S4", "J-2 S5", "J-2 S6", "J-2 S7", "J-2 S8", "J-2 S9", "J-2 S10", "J-2 S13", "J-2 S14",
    "J-2 S15", "J-2 S16", "J-2 S17", "J-2 S18",
    "J-3 S3", "J-3 S5", "J-3 S6", "J-3 S7", "J-3 S8", "J-3 S9", "J-3 S11", "J-3 S12", "J-3 S13", "J-3 S14",
    "J-5 S3", "J-5 S4", "J-5 S5", "J-5 S6", "J-5 S7", "J-5 S8", "J-5 S9", "J-5 S10", "J-5 S13",
    "J-6 S3", "J-6 S4", "J-6 S5", "J-6 S7", "J-6 S8", "J-6 S9", "J-6 S10", "J-6 S11",
]


@pytest.mark.parametrize("state", STATES)
def test_the_speak_button_reads_in_the_male_voice(state: str) -> None:
    assert tts.VOICE == "Charon", state
    resp = SpeakApp(FakeSpeaker()).speak({"text": THREE, "part": 0})
    assert resp.status_code == 200, (state, resp.text)
    assert resp.headers["x-voice"] == "Charon", state
