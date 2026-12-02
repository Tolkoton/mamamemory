# Supersede package: rename-core sealed tests changed by name-by-time

From: the builder of name-by-time (f11 S2). The contract is `.engine/slices/name-by-time.md`, which is sealed. The run is
`uv run pytest -q tests/test_rename_core_contract.py tests/test_rename_core_contract_disputed.py`: 6 fail on the
name-by-time code, and all 6 are listed below. The builder did not edit any of them.

## 1. `tests/test_rename_core_contract.py::test_seam6_any_card_but_todays_with_one_row_is_no_subject`
The contract names this test in «Exit criterion», lines 244–249: «випадки «tomorrow card», «week card» (→ питання з
днем), «no row at the time» (→ EMPTY_AT), «two rows at the time» (→ вибір `rows`), «yesterday's today card», «today
card whose start is yesterday in Berlin» (… → питання з «(вівторок, 16:00)», Q3), «no card at all», «no card, a
title given too» (→ NO_PLAN), «another day asked» (→ «У четвер о 16:00 нічого немає. Змінити назву (сьогодні,
16:00) …?»); «the one row has no row_id» лишається `CANNOT_TEXT`».
Why: S2 moves every case except the one with no `row_id` from NO_SUBJECT to the answer that line gives for it.

## 2. `::test_seam6_a_card_of_the_wrong_form_in_the_exchanges_is_no_subject`
Contract line 249: «(→ NO_PLAN)». The `_shown_card` seam does not count a card of the wrong form as a card, so the
text is NO_PLAN «з 16:00», not CANNOT_TEXT.

## 3. `::test_seam6_http_tomorrow_card_answers_exactly_cannot_text_without_question_or_write`
Contract line 250: «(→ питання з днем)». Seam 7 says «На завтра», one row at 16:00, gives the question with
«(четвер, 16:00)». Nothing is written before «так».

## 4. `::test_seam6_the_loop_ends_on_no_subject_and_runs_no_tool_after_rename`
Contract lines 251–252: «(без картки → NO_PLAN, хід так само закінчується)». Note the test gives a **tomorrow card**
(`exchange(TOMORROW_SOURCE, …)`). Under S2 that card produces a question. To keep the purpose of the test (the loop
ends on the rename tool's own answer, no tool after it, one model call) the rewrite should use no card → NO_PLAN, as
that line says.

## 5. `::test_by_time_the_newest_card_of_the_last_three_exchanges_is_read` (not listed in «Exit criterion»)
Its first block («today, then tomorrow: the newest is tomorrow's») expects CANNOT_TEXT. The contract still keeps the
rule this test checks, the newest card of the last three exchanges (Seam `_shown_card`; I4 «rows come only from the
newest agenda card among the last three exchanges»). What changes is the answer once that card is read. The
contract's line for a tomorrow card, Seam 7, is «На завтра», one row at 16:00 → question with «(четвер, 16:00)».
So under S2 the first block's answer becomes «Змінити назву (четвер, 16:00): «Басейн» на «Басейн, килимок»?».
Its last block (the card four exchanges back) also changes: CANNOT_TEXT becomes NO_PLAN «з 16:00» (B16: «the card
four exchanges back → NO_PLAN»).
The other blocks are unchanged.

## 6. `tests/test_rename_core_contract_disputed.py::test_q1_two_rows_at_the_time_one_without_row_id_is_no_subject` (not listed)
The test has today's card with two rows at 16:00: «Йога» with a `row_id` and «Нагадування» without one. Under
rename-core Q1 that was NO_SUBJECT.
The name-by-time contract, line 62, says: «з них лише рядки з `row_id`; рядки є, а жоден не має `row_id` →
`NotFound(CANNOT_TEXT)`». Only the case where **no** row has a `row_id` stays CANNOT_TEXT. Here one row has one, so
it is the only candidate and the answer is «Змінити назву «Йога» на «Йога, килимок»?» (Seam 15b: «без дня,
сьогоднішній без `row_id` і середа з ним → питання про середу»).
Nothing is written before «так».
