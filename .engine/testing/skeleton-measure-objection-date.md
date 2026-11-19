# Objection package — skeleton-measure, sealed tests that fail on the calendar date

Both tests sign in at the fixed `NOW` (2026-11-09 09:07Z) and then send the voice request with the clock moved to the
wall clock (`datetime.now(UTC)`, helper `voice` in F1App: «`speech` holds its deadline against the wall clock»). Since
2026-11-16 the wall clock is more than `session_max_age_s` (7 days) after the sign-in, so the session is expired and the
voice request answers 401. The code did not change (the failure appears with no change to `http`, `access`, `speech`);
the tests are date bombs.

- `tests/test_f1_skeleton_integration.py::test_S2_to_S3_recognised_text_goes_as_request_two_with_its_reply_to`
- `tests/test_f1_skeleton_integration.py::test_AC2_voice_shows_the_recognised_text_and_sending_it_again_plans`

Contract line: the F1 acceptance criteria (voice → recognised text → plan) say nothing about a week-old session; the
session must be valid at the voice request. Requested: keep the behaviour, make the tests independent of today's date
(e.g. sign in at the wall clock too, or keep the planning clock and give `speech` its own deadline clock).
