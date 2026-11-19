# Slice walker-seed — the walker's «today» event is still ahead during the day — planning artifact

## Goal
Тестова подія «Лікар» у емуляторі walker-а — сьогодні о 23:00–23:30 (у зоні), а не о 10:00. Smoke сервісу
`mamamemory-walker` (`~/sonko/done/2026-11-18-mamamemory-walker-service.md`): об 11:35 за Берліном «що в мене на
сьогодні?» → «На сьогодні в календарі нічого немає.», бо розклад показує лише події, що ще попереду (від «зараз» до
опівночі), а 10:00 уже минула. Walker ходить удень — подія о 23:00 попереду для будь-якого денного прогону. Вимірний
сигнал: тести; на сервісі walker-а «що в мене на сьогодні?» → «Лікар» 23:00.

## Premise verified
- `planning.schedule.show` для «сьогодні» бере вікно від локального «зараз» до опівночі — smoke сервісу walker-а
  (відповідь «нічого немає» об 11:35) і код (`schedule.period` / вікно).
- Емулятор засівається раз на день у зоні (walker-mode `main`) — код.

## Out of scope (deliberately)
- Прогони walker-а після 23:00 (подія вже минула) — trigger нижче.
- Інші зміни емулятора й тестового входу.

## Seam (contract)
- `walker.seeded(now, zone)`: «Лікар» — сьогодні (дата `now` у зоні) о 23:00–23:30 у зоні (півгодини: кінець до
  опівночі, з запасом); «Перукар» — завтра о
  15:00–16:00, як було; задачі — як були. Замінює «Лікар сьогодні о 10:00–11:00» контракту walker-mode.
- Does NOT do: інших змін.

## Decisions (with WHY)
- Q1: Фіксовано 23:00, не «зараз + 1 год». Чому: емулятор засівається раз на день — подія відносно першого запиту
  дня минула б під час пізніших прогонів того ж дня; 23:00 попереду весь робочий день, і число передбачуване для
  тестів і калібрування. Rejected: відносний час від засіву — найсильніше за: працює й увечері; але старіє протягом
  дня й робить тести залежними від часу засіву.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: засів** — `GoogleWork` над `seeded(now)` о 09:07Z (10:07 Берлін) і о 10:35Z (11:35 Берлін): `list_agenda`
  від `now` до кінця дня в зоні показує «Лікар» 23:00 Берлін (22:00Z), кінець 23:30; «Перукар» — завтра 15:00 Берлін;
  `now` о 23:30Z (00:30 Берлін наступного дня) — «Лікар» того, наступного дня о 23:00.

## Invariants (rules that hold for every input in the stated domain)
None — одне значення часу засіву.

## Exit criterion
- `pytest` зелений: Seam 1; запечатані — зелені (supersede walker-mode: `tests/test_walker_mode.py::test_seam3_seeded_timezone_today_agenda_and_two_open_tasks`,
  `tests/test_walker_mode_disputed.py::test_q1_seeded_today_is_the_day_of_now_in_the_zone_not_in_utc`,
  `tests/test_walker_mode_disputed.py::test_q2_main_reseeds_the_walker_emulator_when_a_new_day_starts_in_the_zone`).
- Smoke (Сонько): перевикласти ревізію `clean` сервісу `mamamemory-walker` з поточного дерева; з cookie walker-а
  «що в мене на сьогодні?» → відповідь з «Лікар» і «23:00»; перед чотирма калібрувальними ревізіями —
  `git apply --check .engine/calibration/*.patch`; далі ревізії, як у картці 761 (б).

## Deferred to later slices
- Прогони після 23:00 / скидання стану між прогонами — trigger: калібрування (760) потребує вечірніх прогонів.

## Open items requiring human decision (if any)
- (немає)

## Critic notes (non-blocking)
- Раунд 1 (cold-reader): PASS. Нотатки внесено: чому півгодини; supersede за назвами тестів; `git apply --check`.
  Лишено: «лікар о 23:00» може здатися дивним walker-у — перше, що перевірити, якщо на `clean` будуть хибні знахідки.
