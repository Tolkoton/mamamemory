# name-by-time — behaviours (builder's list, point (a) «NOT A RISK»: the builder writes the contract tests)

Sealed contract: `.engine/slices/name-by-time.md` (sha256 97319562a4cd…). One test (or one parametrised test) per
behaviour, in `tests/test_name_by_time.py`; invariants as `test_I<n>_…` on example inputs from their «Domain».
NOW — Wednesday 2 December 2026, 9:30 Berlin (`tests/rename_core_world.py`). Card fixtures are built with the real
`schedule.agenda_card(source, now=<when shown>, …)` and recorded by `recent._agenda_card` (contract: «Фікстури
карток — справжнім …»).

## resolve_by_time / _shown_card (pure; through `tools._rename` and the HTTP app where a seam names it)
- B0 (AC-54) «На сьогодні» shown today, one row at 16:00, «допиши до таски на 16:00 …» → «Змінити назву «…» на «…»?»
  with no «(…)» and buttons «так», «ні»; after «так» one write, S1's report «Змінила назву: «…».», the card redrawn
  and no new card.
- B1 (Seam 1, AC-63) week card shown Monday, «Standup» 16:00 Mon/Wed/Fri, today Wednesday → «Змінити назву лише
  цього разу (сьогодні, 16:00): «Standup» на «Standup, нотатки»?», no choice.
- B2 (Seam 2, AC-59; the repeat of the choice keeps both labels) week card shown Monday, read Tuesday, 16:00 Mon and Wed → «Котру: «Standup», понеділок, чи
  «Standup», середа?», buttons «Standup, понеділок», «Standup, середа»; press «Standup, середа» via
  `/api/action/answer` → question with «(середа, 16:00)».
- B3 (Seam 3, I2) week card shown Mon 28 Dec 2026, row under «Пʼятниця, 1 січня» → date 2027-01-01.
- B4 (Seam 4, Q7) «у середу о 16:00» (`day`) → Wednesday's row even when today is among the days; also with `day`
  the Wednesday of another week (2026-12-09) → this card's Wednesday row (the weekday counts, not the date).
- B5 (Seam 5, AC-56) no card in the exchanges, a card of the wrong form, or a last-week card (Q6) → «Не бачу вище плану з 16:00. …»; card with
  nothing at 15:00 → «У плані вище о 15:00 нічого немає. …»; no question, nothing written.
- B6 (Seam 6) one day, two rows at the time → «Котру: «A» чи «B»?», labels «A», «B»; same names → «Котру: першу чи
  другу?», labels «першу», «другу».
- B7 (Seam 7) «На завтра», one row at 16:00 → question with «(четвер, 16:00)»; no «завтра» in the text.
- B8 (Seam 8) three rows at the time (days or one day) → `CANNOT_TEXT`, nothing written.
- B9 (Seam 9) «видали …» / «перенеси …» with a time under a card → nothing written in Google (the loop answers as today).
- B10 (Seam 10, Q3) yesterday's «На сьогодні» (today not Monday), one row at 16:00 → question with «(вівторок, 16:00)».
- B11 (Seam 11) choice `rows` with equal names, she says «другу» → question about the second row.
- B12 (Seam 12, marked: replaced by the Deferred «зв'язати запис з перемальовуванням») week card shown Monday, read
  Tuesday **after a real redraw** of the card (the HTTP redraw path, `app._redraw`) → «допиши до таски на 16:00 …»
  still offers «понеділок» from the stored card.
- B13 (Seam 13, 13b) week card shown last Wednesday → NO_PLAN; Monday + Sunday's «На сьогодні» → NO_PLAN; last
  week's card with «Задачі без часу» → NO_PLAN, not EMPTY_AT.
- B14 (Seam 14) row `09:00`, `at_time` «9:00» and «09:00» → the same row; texts «з 9:00», «о 9:00».
- B15 (Seam 15) 16:00 Mon and Wed, «у четвер о 16:00» → «У четвер о 16:00 нічого немає. Котру: …, понеділок, чи …,
  середа?»; «у понеділок о 16:00» after Monday passed → Monday's row.
- B15b row at 16:00 without `row_id` → `CANNOT_TEXT`; Wed 16:00 without `row_id` + Mon 16:00 with one, «у середу»
  → `CANNOT_TEXT`; no day, today's without `row_id` + Wed with one → question about Wednesday.
- B15c «На сьогодні» on Tuesday, one row at 16:00, «у середу о 16:00» → «У середу о 16:00 нічого немає. Змінити
  назву (сьогодні, 16:00): …?».
- B15d «На сьогодні», two rows at 16:00, «у середу» → «У середу о 16:00 нічого немає. Котру: …?»; after the pick —
  question with «(сьогодні, 16:00)».
- B15e the repeat of B15c's question (перепитує) — without «У середу …».
- B15f three rows at 16:00 on different days, «у неділю о 16:00» → `CANNOT_TEXT` without «У неділю …».
- B16 (Seam 16, I4) older week card and newer «На сьогодні» in three exchanges → rows of «На сьогодні»; the card
  four exchanges back → NO_PLAN.
- B17 (Seam 17) the row's event is cancelled (`get_event` 200, `status: cancelled` → `Event.cancelled`) →
  `CANNOT_TEXT`, nothing written; cancelled between the question and «так» → «Вже немає «<назва>».», nothing
  written; `GoogleWork.get_event` still returns the cancelled event; a two-row choice where one event is gone or
  cancelled → `CANNOT_TEXT`, nothing written.
- B18 the report after «так» names the day: «Змінила назву (середа): «…».», recurring «Змінила назву (середа, лише
  цього разу): «…».»; no day label (today's card) — S1's report unchanged.
- B19 the `rename` description carries the Q4 sentence verbatim.

## Invariants
- I1 the name changes only in the row of the named time (the named day's row when it has one; otherwise the chosen
  or confirmed row) and only after «так» — `writes == []` before «так» in every case above, one write after.
- I2 the date of a week row is its section heading's date (month and year boundary; an event that started before
  the card's window stands under the first section and gets that section's date).
- I3 EMPTY_AT only when the card has no row at that time (day filter giving zero, `row_id` filter giving zero,
  «9:00» vs «09:00» — never EMPTY_AT).
- I4 rows come only from the newest agenda card among the last three exchanges.
- I5 a named day with no row at that time, rows at that time elsewhere → the reply starts «У <день> о <час> нічого
  немає.» and the rename question names the row's day.

## Exit evidence
- Eval: cases `week-day`, `week-no-day`, `week-day-empty`, `week-two-days-not-today`, `next-week-two-days` added to
  `evals/rename.jsonl` by `scripts/build_rename_eval.py`; the full `scripts/eval_run.py` run on the slice's commit:
  each `k == runs == 3`, `regressions == []` against `evals/local/results/20261129T061836Z-c4ccbcc.json`.
- Smoke: `scripts/smoke_name_by_time.py` on the walker tag (Sonko): two events next Tuesday and Thursday at a free hour,
  «що в мене наступного тижня?», «допиши до таски на <година> тест», «Котру: …?» with two buttons, press, the
  question with the exact «(<день тижня>, <година>)», «так», a fresh read — only the chosen day renamed; clean-up;
  `SMOKE PASSED`.

## Superseded (not edited by the builder)
- rename-core sealed tests listed in the contract's «Exit criterion» → `testing.py request rename-core --tester
  supersede --by name-by-time --package .engine/slices/name-by-time-supersede.md`.
- builder's own `tests/test_rename_core.py::test_seam6_*` rewritten by the builder to this contract:
  `test_seam6_a_time_without_one_row_of_todays_card_answers_cannot_text_and_writes_nothing` → «tomorrow»: question
  «(четвер, 16:00)»; «week» (a week card recorded at NOW with one 16:00 row today): question «(сьогодні, 16:00)»;
  «no-row»: EMPTY_AT «о 16:00»; «two-rows»: choice «Котру: «…» чи «…»?»; «yesterday»: question «(вівторок, 16:00)»;
  «no-exchange», «no-card»: NO_PLAN «з 16:00»; nothing written in all seven.
  `test_seam6_the_turn_ends_on_rename_no_other_tool_runs` → NO_PLAN text, the turn ends with the rename tool's result.
