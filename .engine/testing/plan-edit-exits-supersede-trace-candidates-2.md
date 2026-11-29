# Supersede package — trace-candidates, changed by the sealed contract plan-edit-exits (second package)

Exit criterion plan-edit-exits (`.engine/slices/plan-edit-exits.md`): «Eval: випадки з фразами траси 2026-11-27 (зокрема
чотири нерозпізнані правки траси 005 і кілька справді незрозумілих фраз — `unclear`) і спайку в `evals/` (новий вид
`plan_answer` чи наявний `when`) — прогін перед викладкою (Сонько)». The builder chose the new kind `plan_answer`:
`dataset.KINDS` and `eval_run.KINDS` are now `("route", "loop", "when", "plan_answer")`, the seed
`evals/plan-answer.jsonl` (22 cases, `scripts/build_plan_answer_seed.py`) replays through `eval_run._plan_answer`
(the same `parse_edit`, prompt and `ANSWER_SCHEMA` as `planning.answer_plan`) and is judged by `eval_run.right`
(`_plan_answer_right`: kind, op?, fields?, `applied` — the tasks after the edit).

- `tests/test_f8_eval_integration.py::test_s2_to_s3_every_seed_case_replays_with_its_input_and_is_judged_by_its_expect`
  (asserts the set of seed kinds is exactly `{"loop", "route", "when"}`)

Requested: rewrite the listed test to the new set of kinds — every seed case of every kind, `plan_answer` included,
replays with its input and is judged by its expect; what the test is about stays; `uv run pytest -q` green.
