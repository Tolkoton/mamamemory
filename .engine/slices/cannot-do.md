# Slice cannot-do — planning artifact

f11-rename S4 (driven mode, `.engine/architecture/feature/f11-rename.md` line 106), depends on S1 rename-core
(built `6320656`, deployed `mamamemory-00075`). Frame from the feature artifact, ratified by the owner 2026-12-02
«1 так, 2 так, 3 так.».

## Goal
Mum asks for a change to a task or an event that the app cannot make: make it repeat, a reminder, a colour, guests,
a description, a place. Today she hears «Не зрозуміла. Скажіть «що ти вмієш?» — розкажу.». After this slice she
hears «Цього я ще не вмію. Можу перенести, змінити назву, позначити виконаною чи видалити.», and nothing changes
(J-2 step 20, state S17, J-2#AC-57). The same text also replaces «Не зрозуміла» when the route model calls the phrase
`edit` («змінити показаний план») and no plan question is live.
Measurable:
- AC-57 holds in a test through the HTTP app;
- eval `loop` cases for `cannot_do` and for each neighbour (`calendar_edit`, `tasks_edit`, `rename`, `tasks_add`,
  `tasks_complete`, `calendar_delete`, `help`, «додай учасника», an unclear phrase → no tool) are 3/3 on the slice's commit, with no regressions;
- the smoke runs on the walker tag.

## Premise verified
- P-LOOP-CANNOT: the loop model as `load_config` runs it (`gemini-3.8-flash`, level `low`) calls a tool `cannot_do`
  for these phrases, from the declaration in this contract (Seam): repeat (with and without a card), daily repeat,
  reminder, colour, guests, description, place. It keeps its own tools for move, time, rename, «зміни назву»,
  «допиши», «додай задачу», delete and «що ти вмієш?». It calls no tool for «ну воно якось так».
  Evidence: `poc/spike_cannot_do.py` → `.engine/artifacts/spikes/cannot-do-loop-2026-12-02.txt`, 17 phrases × 3
  runs, `SPIKE PASSED`, 2026-12-02; and the task neighbours and «додай учасника» (critic R1.1):
  `.engine/artifacts/spikes/cannot-do-loop-tasks-2026-12-02.txt` — «додай учасника Ганну до лікаря» → `cannot_do`,
  «перенеси задачу купити хліб на завтра» (under a task list) → `tasks_edit`, «познач купити хліб виконаною» →
  `tasks_complete`, 3/3 each, `SPIKE PASSED`, 2026-12-02; and a task-side phrase (cold reader C1.5):
  `.engine/artifacts/spikes/cannot-do-loop-task-repeat-2026-12-02.txt` — «нехай задача купити хліб повторюється
  щотижня» (under a task list) → `cannot_do` 3/3, `SPIKE PASSED`. All 19 tools of `tools.TOOLS` (S1 and S2 included) were
  declared, with the draft appended last.
- P-ROUTE-EDIT: a phrase that the loop leaves (no tool) and that the route model calls `edit` reaches
  `assistant._dispatch` only when no plan question is live. Plan questions (`reply_to.kind == "plan"`) are answered
  earlier by `answer_pending` → `planning.answer_plan`; a phrase the plan parser passes on (`kind` `add` or
  `new_command`, `planning/__init__.py:841-846`) goes on through the loop and the route with the plan still shown, and
  a route `edit` there also gets `CANNOT_DO_TEXT` — accepted: she asked for a change the plan parser did not take. `_dispatch` has no `edit` branch and returns
  `Reply(CANNOT_TEXT)` (`src/mamamemory/assistant.py:95-102, 268-318`). Code read 2026-12-02, no external system.

## Out of scope (deliberately)
- Actually making repeats, reminders, colours, guests, descriptions or places: not in J-2. A new journey would be
  the owner's decision (Art. 5).
- Synonym groups in the tool descriptions and the loop instruction that lists what the app can do: S5
  loop-synonyms (card 1725).
- The «що ти вмієш?» guide text and the «Не зрозуміла» menu (`not-understood-menu`, another feature). They stay as
  they are; only the two paths named in Goal change.
- Changing «Не зрозуміла» anywhere else (`CANNOT_TEXT` from the loop's NO_SUBJECT, `_dispatch` for intents other
  than `edit`, planning's `NOT_UNDERSTOOD_EDIT` under a live plan): those are other states of J-2 (S5, S14) or of J-1.
- Naming which item she meant, or checking that it exists. «зроби лікаря повторюваним», with no «Лікар» anywhere,
  gets the same text. S17 is about the kind of change, not the item.

## Seam (contract)
- Signature: tool `cannot_do`, appended last to `tools.TOOLS` (the order the spike declared):
  `Tool("cannot_do", <description>, {"type": "object", "properties": {"what": {"type": "string", "description":
  "What she asked to change"}}}, _cannot_do)`, with `_cannot_do(context: ToolContext, args: dict[str, Any]) ->
  ToolResult`. The description is the spike's text verbatim:
  «Mom asks to change something about an existing task or event that no other tool can change: make it repeat, add
  or change a reminder, a colour, guests or attendees, a description, a location. Nothing is changed; the app tells
  her what it can do instead. Not for moving or changing its time or day (calendar_edit / tasks_edit), its title
  (rename), deleting, completing, or adding a new task.»
- Returns: `ToolResult(Reply(CANNOT_DO_TEXT, state="no-match"), "cannot do")`. The loop ends on the first
  `ToolResult` with a `reply` (`integrations/ai.py` `run_tools`), so no other tool runs after it. `what` is
  ignored by the code; it goes into the turn's trace through the tool call, as for every tool.
- Text: `replies.CANNOT_DO_TEXT = "Цього я ще не вмію. Можу перенести, змінити назву, позначити виконаною чи
  видалити."`, verbatim from J-2 S17 and AC-57.
- Route: in `assistant._dispatch`, `intent == "edit"` → `Reply(CANNOT_DO_TEXT, state="no-match")` in place of the
  final `Reply(CANNOT_TEXT)`. Other intents are unchanged.
- Errors: none of its own. `_cannot_do` reads nothing and writes nothing (no Google, no store), so it cannot fail.
  An error in the loop or the route is handled as today.
- Dependencies (injected): `ToolContext` (unused, required by the `Tool` signature).
- Does NOT do: any write; any lookup of the item; any question (`reply.question is None`, no `choices`); any change
  to the loop instruction, other tool descriptions, `CANNOT_TEXT` or the route prompt and schema.

## Decisions (with WHY)
- Q1: a loop tool `cannot_do`, not a sentence in the loop instruction telling the model to answer the text itself.
  Chosen because the loop answers only through tools (`TOOLS_RULE`: «коли фраза … ні про що з цього — нічого не
  відповідай»), the text must be verbatim (AC-57), and the spike shows the tool is chosen 30/30 with no neighbour
  stolen — 21 phrases × 3 runs over the three spike files, neighbours `calendar_edit`, `tasks_edit`, `rename`,
  `tasks_add`, `tasks_complete`, `calendar_delete`, `help` and no tool. Rejected: model-written text — not verbatim, and P1 (no second call) would need a new free-text path.
  Rejected: a keyword list in code («повтор», «нагадування»…) — the owner's phrases vary («нехай повторюється»,
  «запроси Ганну») and S5 owns word lists.
- Q2: the route's `edit` without a live plan gives `CANNOT_DO_TEXT`, not `CANNOT_TEXT`. Chosen because the feature
  entry says so verbatim («маршрут `edit` без показаного плану — той самий текст замість «Не зрозуміла»») and the
  route model's `edit` means «змінити показаний план»: she asked to change something. Rejected: leaving
  `CANNOT_TEXT` — the owner's complaint (feedback 007) was this exact «Не зрозуміла» after a change request.
- Q3: `state="no-match"`, as `recent.WHICH_TEXT`. J-2 S17 is type `no-match`, and the page treats it like the
  other no-match replies (no buttons, 🔊 on demand). Rejected: no state — the page would show it as an ordinary
  answer, unlike S5/S14.
- Q4: `what` is optional and unused. Chosen because the text does not depend on it (a judgement, not measured: a required
  argument might make the model skip the tool when it cannot fill it; the spike measured only the optional one). Rejected: no argument at all — the trace would not
  show what she asked for.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
Tests in `tests/test_cannot_do.py`. The first RED is Seam 4 (`tools.TOOLS` has no `cannot_do`, `replies` has no
`CANNOT_DO_TEXT` — an import of the name fails the module until it exists); then Seam 1. The harness is
`tests/rename_core_world` with its route answer made scriptable (today `ScriptAI.generate_json` always returns
`{"intent": "other"}`, `tests/rename_core_world.py:181-182`): a queue of route answers and a count of route calls,
default `other` so the existing tests are unchanged — keyed by `task_type` («route» has its own queue and counter, so
`parse_edit` under a plan cannot take the route's answer); the plan boundary stores a shown draft and scripts one
`parse_edit` answer, and checks the route counter stays 0 (critic note phase 3 R2.1).
- **Seam 1: AC-57 through the HTTP app** — `tests/rename_core_world.RenameApp` (the real app, a scripted loop
  model): an event «Лікар» in Google, the loop calls `cannot_do` for «зроби лікаря повторюваним щотижня» → the
  page's answer `text == CANNOT_DO_TEXT` exactly, `state == "no-match"`, no `question`, no `choices`;
  `google.writes == []`, no proposal in `actions/current`, `len(ai.contexts) == 1` and no route call (the turn
  ended on the tool; the real loop's «first ToolResult with a reply» is `integrations/ai.py:60`, already built). Rules
  out a test that calls `_cannot_do` directly and never sees the page's reply, or one that checks only
  `"не вмію" in text`.
- **Seam 2: the route's `edit` without a live plan** — phrase «зміни лікаря, щоб повторювався» (no «це» / «його»:
  `recent.unclear_reference` would answer `WHICH_TEXT` first, also `no-match`); the loop calls no tool, the scripted
  route model answers `{"intent": "edit"}`, no `reply_to` → `CANNOT_DO_TEXT`, `state == "no-match"`. Then the boundary: an intent
  `_dispatch` does not know (scripted `{"intent": "something_else"}`) still gives `CANNOT_TEXT`; and «зміни лікаря
  на 11» under a live plan question (`reply_to.kind == "plan"`) still reaches `planning.answer_plan` (its reply, not
  `CANNOT_DO_TEXT`). Rules out replacing `CANNOT_TEXT` wholesale and a check that passes because both texts start
  the same way.
- **Seam 3: under a live rename question** — S1's «Змінити назву «Лікар» на «Лікар, аналізи»?» is live; she says
  «зроби його повторюваним щотижня» with `reply_to` that question. `actions.answer` takes it as a new command (not
  «так» / «ні» / «ні, допиши Z»), the loop calls `cannot_do` → `CANNOT_DO_TEXT`; nothing written, and a later «так»
  to the old question writes nothing either (the question was removed, S1 behaviour). Rules out a pending «так»
  surviving the S17 answer.
- **Seam 4: the declaration** — `tools.TOOLS[-1].name == "cannot_do"`; its description equals the Seam's text
  verbatim; its schema has `what` and no `required`. Rules out a drifted description, which the eval would show
  only by chance.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — a turn whose reply is `CANNOT_DO_TEXT` changes nothing in Google and creates no proposal: no write to
  Google in that turn; after it `actions/current` holds no proposal (an earlier action question may be removed —
  S1's «інше → нова команда» — but none is created); and a later «так» to any question shown before it writes
  nothing.
  - Domain: every turn answered with `CANNOT_DO_TEXT`, from the tool or from the route's `edit`, with or without a
    shown card, with no question before it, or with a live rename or delete question before it. A live move question at stage
    `when` is outside: there `actions._answer_edit` first parses the phrase as the answer (`actions.py:395-401`),
    the move's own behaviour, not this slice's. A live plan
    question is outside: there the phrase goes to `planning.answer_plan` first and the plan draft's own
    bookkeeping (`passed_at`, `planning/__init__.py:845-846`) is the plan's behaviour, not this slice's.
  - Source: J-2#AC-57 «і нічого не змінено»; J-2 S17 «нічого не змінено».
  - Broken by: `_cannot_do` storing a proposal so «так» could follow; a live rename or delete question answered by
    a stray «так» path while the S17 text is shown; the route `edit` branch calling `planning` for a draft that
    does not exist.

## Exit criterion
- Tests `tests/test_cannot_do.py` on Seams 1–4 and I1 (`test_I1_…` on the Domain's edges: the tool and the route's
  `edit`; no card and a day card; no question before, and a live rename and a live delete question before), green;
  J-2#AC-57 through the HTTP app (Seam 1). ruff, mypy clean; every existing test green, existing test files unchanged (only the harness
  `tests/rename_core_world.py` changes, its route answer defaulting to `other`).
- Eval: `scripts/build_cannot_do_eval.py` writes `evals/cannot-do.jsonl` (kind `loop`, `source: spike:cannot-do`)
  from `poc/spike_cannot_do.py` `CASES`, one case per spike phrase, ids `cannot-do-<name>`:
  `cannot-do-repeat`, `-repeat-no-card`, `-repeat-daily`, `-reminder`, `-colour`, `-guests`, `-description`,
  `-place`, `-guest-add`, `-task-repeat` (→ `cannot_do`); `-move`, `-time` (→ `calendar_edit`); `-task-move` (→ `tasks_edit`);
  `-rename`, `-rename-change`, `-append` (→ `rename`); `-add-task` (→ `tasks_add`); `-task-done` (→
  `tasks_complete`); `-delete` (→ `calendar_delete`); `-help` (→ `help`); `-unclear` (→ `no_tool`). The full
  `scripts/eval_run.py` run on the slice's code: each of these `k == runs == 3` (f11-rename.md line 29 «[тех] eval:
  … 3/3, без регресій інших», the frame the owner ratified 2026-12-02 «1 так, 2 так, 3 так.») (threshold
  owner-ratified); the older cases — `regressions == []` against three named bases, each computed explicitly from the files (all
  read with `eval_run.read_base`): an id is a regression when its `ok` is `true` in the base's `cases[]` or it is named in the
  base's `regressions`, and its `ok` is `false` in the run's `cases[]` — the rule of `eval_run.regressions` (`src/mamamemory/eval_run.py:362-366`) (the runner itself compares only with
  the newest clean run it finds, `src/mamamemory/eval_run.py:478-479`): (1)
  `evals/local/results/20261202T165002Z-83eb019.json`, the newest clean run before this slice, which holds S1's
  `rename-*` and the `s2-*` cases — the neighbours `cannot_do` could take; (2)
  `.engine/artifacts/spikes/name-by-time-full-eval-2026-12-02.json`, the S2 run, the only one holding the five
  `rename-week-*` / `rename-next-week-two-days` cases («допиши до таски на 16:00 …», the nearest neighbour) and the
; (3)
  `evals/local/results/20261129T061836Z-c4ccbcc.json`, the f11 base (eval before S1). All three by the runner's `ok`
  (more than half the runs right, `src/mamamemory/eval_run.py:89-90`). The builder's report names the result file and
  the three outputs.
- Smoke on the walker tag (Sonko): `scripts/smoke_cannot_do.py` — runs at any hour (tomorrow's first free hour 9..19 in
  Berlin; none free → `NO FREE HOUR`, exit 2, not PASSED — rerun another day); adds an event «перевірка вміння <sha7>» tomorrow at <H>:00 (proposal → «так»); «що в мене завтра?» puts
  its card into `shown`; «зроби подію перевірка вміння <sha7> повторюваною щотижня» → answer `text ==
  CANNOT_DO_TEXT` exactly, no `question`; a fresh «що в мене завтра?» shows exactly one row at <H>:00 with the same
  title and time (a recurrence would not show on the card; «nothing written» is proven by Seam 1 and I1); clean-up: the event deleted; `SMOKE PASSED`, exit 0.

## Deferred to later slices
- Synonym groups and the loop instruction's list of what the app can do — why later: S5 loop-synonyms (card 1725)
  owns every verb group, `cannot_do` included (f11 «S4 → S5») — revisit trigger: S5's plan. S5 pays: it rewrites
  every tool description, the change most likely to move a phrase onto or off `cannot_do`, and its ratified base
  (eval before S1) has no `cannot-do-*` ids; so S5's eval keeps every `cannot-do-*` case at `k == runs == 3` and
  compares, by hand from `cases[].k` and `ok`, against this slice's result file as a second base (named in the
  builder's report; the runner takes one base only, `eval_run.py:354-359`). Recorded in f11's «S4 → S5» line.
- The «що ти вмієш?» guide and the «Не зрозуміла» menu — why later: f10-add-proposal S6 `not-understood-menu`
  (`.engine/architecture/feature/f10-add-proposal.md:108`), not planned yet — revisit trigger: that slice's plan,
  or the owner's walk of J-2 showing «Не зрозуміла» after a change request that is neither J-2 state S17 nor J-2 state S5.
- A change the model reads as `cannot_do` that a tool can make (a false S17) — why later: no such case in 63 spike
  runs (mostly one phrasing per category; others, e.g. other forms of «запроси Ганну», unmeasured); the eval watches it — revisit
  trigger: a `cannot-do-*` id in a run's `regressions`, or `k < 3` on one, read by the builder of any slice that
  changes `tools.py` (the runner reports only `ok` changes); or a trace with `cannot_do` the owner calls wrong.
