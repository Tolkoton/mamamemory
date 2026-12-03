# Supersede: read-aloud's sealed test, by the new sealed contract basics-1127

- Test: `tests/test_read_aloud_speaker.py::test_say_asks_for_kore_gemini_tts_in_uk_ua_as_ogg_opus` (seal of slice
  read-aloud) asserts `request.voice.name == "Kore"`.
- The new contract's line, word for word (`.engine/slices/basics-1127.md`, «Seam C»): «`tts.VOICE = "Charon"`; the
  docstring says Charon.»
- Why: the owner chose a male voice on 2026-11-27 («мама хоче чоловічий голос», then «Голос та Харона.»); J-1 v3 AC-12
  (approved «J-1 так, Б, 30»). Everything else the test asserts (uk-UA, gemini-2.5-flash-tts, OGG Opus) is unchanged.
- Today, with the code of basics-1127: this one test fails on `'Charon' == 'Kore'`; the rest of the suite is green.
