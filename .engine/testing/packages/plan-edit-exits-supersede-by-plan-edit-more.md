# Supersede package: plan-edit-exits by plan-edit-more

Contract lines (.engine/slices/plan-edit-more.md, Seam):
- п. 4: «відповідь на «ні» (і на третій промах, `GIVE_UP_TEXT`) несе `Question("plan", plan_id, fingerprint)` пропозиції
  (`fingerprint` — показаної), `state="ideal"` … і без `plan` … S1 повертав її без питання».
- «`ANSWER_SCHEMA`: `op` — і `rename`, `merge`, `split`; нові поля `title`, `numbers`, `titles`; усі в `required`, як решта.
  `EDIT_KINDS` — і ці три.»
- Exit criterion: «запечатані тести, яким відповідь на «ні» з питанням змінює точний вигляд (`Reply(DECLINED_TEXT)` без
  `question`) — supersede».

1. tests/test_plan_edit_exits.py::test_seam1_no_under_the_proposal_calls_neither_route_nor_parse_edit — asserts the
   reply to «ні» has `question is None`; it now carries the proposal's plan question (no `plan`, `state="ideal"`). What
   stays: neither `route` nor `parse_edit` is called, nothing is written, the text is «Добре, нічого не записую.».
2. tests/test_plan_edit_exits.py::test_no_words_decline_without_the_model — same: every refusal word gives the reply to
   «ні», now with the plan question; no model call, nothing written — stays.
3. tests/test_plan_edit_exits.py::test_ac6_third_unclear_gives_up_without_a_question — the third miss (`GIVE_UP_TEXT`)
   now carries the plan question and `state="ideal"` (the page puts a new pair under the proposal); the text and «no
   fourth question of edit» stay.
4. tests/test_plan_edit_exits.py::test_answer_schema_replaces_the_edit_schema — pins the exact op enum / fields of
   `ANSWER_SCHEMA`; it now also has `rename`, `merge`, `split` and `title`, `numbers`, `titles` (all required). The S1
   ops and fields stay.
