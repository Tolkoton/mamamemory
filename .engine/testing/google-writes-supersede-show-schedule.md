# Supersede package — show-schedule, changed by the sealed contract google-writes (F6 S2)

Seam google-writes: «`AgendaItem` дістає поля `id: str = ""` і `end: datetime | None = None` (кінець у UTC; на весь
день — `None`); `list_agenda` їх заповнює. … Запечатані тести, що порівнюють `AgendaItem` цілком,
`tests/test_show_schedule_agenda.py::test_list_agenda_timed_event_starts_in_utc_on_its_day_in_calendar_zone` і
`…::test_seam2_list_agenda_all_day_event_has_no_start_and_its_date` — supersede tester (очікування дістають `id` /
`end`).»

- `tests/test_show_schedule_agenda.py::test_list_agenda_timed_event_starts_in_utc_on_its_day_in_calendar_zone`
- `tests/test_show_schedule_agenda.py::test_seam2_list_agenda_all_day_event_has_no_start_and_its_date`

Requested: rewrite each listed test to the new contract; `uv run pytest -q` green.
