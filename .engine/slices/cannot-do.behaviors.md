# cannot-do — behaviours (builder's list, point (a) «NOT A RISK»: the builder writes the contract tests)

Sealed contract: `.engine/slices/cannot-do.md` (sha256 ef15cdc93558…). Tests in `tests/test_cannot_do.py`, one test
(or one parametrised test) per behaviour; the invariant as `test_I1_…`. NOW — Wednesday 2 December 2026, 9:30
Berlin (`tests/rename_core_world.py`). The harness's `ScriptAI.generate_json` gets a queue per `task_type` and a
count of calls per `task_type`; an empty queue answers `{"intent": "other"}` as today. `RenameWork` gains
`delete_event`, recorded in `google.writes` (as `tests/rename_contract_world.py:244-249`), so a stray «так» on an
event delete question is visible (critic B1.1).

## Behaviours
- B1 (Seam 4, first RED) `tools.TOOLS[-1].name == "cannot_do"`; its description equals the Seam's text verbatim;
  its schema has the property `what` (string) and no `required`. `replies.CANNOT_DO_TEXT` equals the J-2 S17 text.
- B2 (Seam 1, AC-57) HTTP: event «Лікар» in Google, «що в мене сьогодні?» shown, «зроби лікаря повторюваним
  щотижня» with the loop calling `cannot_do` `{"what": "повтор щотижня"}` → `text == CANNOT_DO_TEXT`,
  `state == "no-match"`, no `question`, no `choices`; `google.writes == []`; `actions/current` empty;
  `len(ai.contexts) == 2` (one loop call per turn: turn 1 is scripted `calendar_list` `{"period": "today"}`, its
  card goes into `shown` for turn 2; the contract's «== 1» is the one loop call of the S17 turn) and no `route` call.
- B3 (Seam 1, without a card) the same phrase with no exchange before it → the same reply; nothing written.
- B4 (Seam 2) «зміни лікаря, щоб повторювався», the loop calls no tool, route `{"intent": "edit"}`, no `reply_to`
  → `text == CANNOT_DO_TEXT`, `state == "no-match"`; one route call; nothing written.
- B5 (Seam 2 boundary) route `{"intent": "something_else"}` → `text == CANNOT_TEXT` (unchanged).
- B6 (Seam 2 boundary) a shown plan draft `p-1` live, «зміни лікаря на 11» with `reply_to` `{kind: "plan", id:
  "p-1"}`, the draft stored with `store.set(SUB, planning.DRAFT_PATH, {plan_id "p-1", state plan.SHOWN, one task})`,
  `parse_edit` scripted `{"kind": "unclear"}` → `text == planning.NOT_UNDERSTOOD_EDIT` exactly; zero route calls; the loop not run.
- B7 (Seam 3) S1's «Змінити назву «Лікар» на «Лікар, аналізи»?» live; «зроби його повторюваним щотижня» with
  `reply_to` that question, the loop calls `cannot_do` → `CANNOT_DO_TEXT`; nothing written; a later «так» to the old
  question writes nothing.

## Invariant
- I1 — `test_I1_…`, parametrised over these rows (source × card × question before); every row: reply `text ==
  CANNOT_DO_TEXT`, no Google write in that turn, `actions/current` empty after it, and «так» to the earlier question
  (when there was one) → `actions.NOT_ACTUAL`, `state != "error"`, `google.writes == []`:
  1. tool, no card, no question;  2. tool, day card, no question;  3. tool, day card, live rename question
  («Змінити назву «Лікар» на «Лікар, аналізи»?»);  4. tool, day card, live event delete question («Лікар» via
  `calendar_delete`);  5. route `edit`, no card, no question;  6. route `edit`, day card, no question;  7. route
  `edit`, day card, live rename question;  8. route `edit`, day card, live event delete question.
  Route rows use «зміни лікаря, щоб повторювався» (no pronoun of `recent.POINTERS`, so `unclear_reference` does not
  answer first); tool rows «зроби лікаря повторюваним щотижня».

## Exit evidence
- Eval: `scripts/build_cannot_do_eval.py` → `evals/cannot-do.jsonl` (21 cases from `poc/spike_cannot_do.py`
  `CASES`); the full `scripts/eval_run.py`; each `cannot-do-*` `k == runs == 3`; `regressions == []` against the
  three named bases (the contract's Exit criterion), computed from the three files with a short
  `python3` snippet whose command and output go into the report.
- Smoke: `scripts/smoke_cannot_do.py` on the walker tag (Sonko).

## Self-added after the full eval
- B8 (self-added, 2026-12-02) `rename`'s description ends with «Whatever X is — «нотатки», a word, a note — «додай до
  <item> X» and «допиши X» add X to the title: this tool, never cannot_do.» Observed: the full eval
  `evals/local/results/20261202T204919Z-bad490f-dirty.json` — `rename-add-to` («додай до Prep Codecentric нотатки»,
  S1's case) 0/3, all `cannot_do` `{"what": "нотатки"}` (the model read «нотатки» as a description). Not visible at
  Step 3: the planning spike had no «додай до … <word>» phrase. With the sentence:
  `.engine/artifacts/spikes/cannot-do-loop-add-to-fix-2026-12-02.txt`, 23 phrases × 3 = 69/69 (two new cases
  `add-to`, `add-to-text` → `rename`; «зміни опис лікаря: …» still `cannot_do`); eval cases `cannot-do-add-to`,
  `cannot-do-add-to-text`. It crosses the contract's «Does NOT do: … other tool descriptions» — logged as a
  deviation in `.engine/overseer/escalations.md` (2026-12-02, «cannot-do: one sentence in rename») and ADR-0010
  (`docs/adr/0010-rename-claims-add-to-not-cannot-do.md`).
