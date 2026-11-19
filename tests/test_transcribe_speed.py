"""Розпізнавання з низьким рівнем роздумів (2026-11-16): без рівня Flash думає довго — 3–33 с на тих самих
записах, з `low` — 1,3–2,0 с і той самий текст (`~/sonko/done/2026-11-16-mamamemory-transcribe-timing.md`)."""

from mamamemory.config import DEFAULT_MODELS, ModelChoice


def test_transcribe_is_flash_with_low_thinking() -> None:
    assert DEFAULT_MODELS["transcribe"] == ModelChoice("gemini-3.8-flash", "low")
