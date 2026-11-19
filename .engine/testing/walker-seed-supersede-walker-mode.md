# Supersede package — walker-mode, changed by the sealed contract walker-seed

Seam walker-seed: «`walker.seeded(now, zone)`: «Лікар» — сьогодні (дата `now` у зоні) о 23:00–23:30 у зоні …;
«Перукар» — завтра о 15:00–16:00, як було; задачі — як були. Замінює «Лікар сьогодні о 10:00–11:00» контракту
walker-mode.»

- `tests/test_walker_mode.py::test_seam3_seeded_timezone_today_agenda_and_two_open_tasks`
- `tests/test_walker_mode_disputed.py::test_q1_seeded_today_is_the_day_of_now_in_the_zone_not_in_utc`
- `tests/test_walker_mode_disputed.py::test_q2_main_reseeds_the_walker_emulator_when_a_new_day_starts_in_the_zone`

Requested: rewrite the listed tests to the new contract («Лікар» 23:00–23:30 у зоні); `uv run pytest -q` green.
