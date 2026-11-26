# Supersede package — walker-mode, changed by the sealed contract e2e-seam-2

Seam e2e-seam-2 (walker): «`walker.seeded` — як був …; нова `walker.journey_data(memory: MemoryGoogle) -> MemoryGoogle`
додає подію «Перукар» на післязавтра 10:00–11:00 і задачу «Finanzamt Umsatzsteuer, Miete» з терміном першого числа
наступного місяця й позначкою щомісячного повтору; `main._walker_google` засіває
`walker.journey_data(walker.seeded(started))` (і на новому дні Берліна теж, `main.py:57-61`)». Decision Q7 of the
contract names these three tests: they build the walker calendar through `main` and assert the exact set of open
tasks, which now also holds «Finanzamt Umsatzsteuer, Miete».

- `tests/test_walker_mode.py::test_seam4_with_token_the_walker_calendar_does_not_ask_for_google_credentials`
- `tests/test_walker_mode.py::test_seam4_with_token_one_emulator_per_process_for_the_walker`
- `tests/test_walker_mode_disputed.py::test_q2_main_reseeds_the_walker_emulator_when_a_new_day_starts_in_the_zone`

Requested: rewrite the listed tests to the new contract (the walker calendar through `main` holds the seeded tasks
plus «Finanzamt Umsatzsteuer, Miete»; what each test is about — no Google credentials asked, one emulator per process,
a reseed on a new day in the zone — stays); `uv run pytest -q` green. The tests that call `walker.seeded()` directly
are not changed by this contract and stay as they are.
