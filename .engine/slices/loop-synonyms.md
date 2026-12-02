# Slice loop-synonyms — planning artifact

Driven by feature f11-rename (`.engine/architecture/feature/f11-rename.md`, slice S5; depends on S1 rename-core and
S4 cannot-do, both DONE and deployed in revision 00076). Frame supplied by the feature artifact, ratified by the owner
2026-12-02 «1 так, 2 так, 3 так.» (answer 3: card 1725 taken into f11 as S5). The card's own words, verbatim, owner
2026-12-01 (session Claude Code): «Нам треба ще якусь інструкцію, типа, вдосконалити. Бо там в нас є, типу, слова
ключові, на які воно буде реагувати, щоб викликати тул. … зроби картку, вдосконалити інструкцію, щоб воно включало
весь наш оце все, що воно вміє … І наступне слово змінити, перейменувати. Там є багато синонімів. Ті всі синоніми
треба знайти і погрубувати. Значить, то саме, що видалити, витерти і так далі, це все одна група команд. Ці синоніми
треба познаходити і попакувати так, щоб вони добре мапились на tool-call.»

## Goal
Mom says a command with any common Ukrainian verb for it — «витри», «зітри», «викресли» as well as «видали»;
«пересунь», «посунь» as well as «перенеси»; «відміть», «виконала» as well as «я зробила» — and the loop model calls the
same tool as for the verb it already knows; a neighbour's phrase («запиши до пані Шмідт, що …», «нагадай про пана
Коха», «зроби лікаря щотижневим») keeps its own tool.

Measurable target: a synonym eval (kind `loop`, `evals/synonyms.jsonl`), one case per synonym of the six groups
(delete; rename; move; mark done; show; add) and per guarded neighbour, every case 3/3 on the loop model; the full
eval `regressions == []` against the f11 base `evals/local/results/20261129T061836Z-c4ccbcc.json` and against the
latest clean run before S5; every `cannot-do-*` and `rename-*` case still 3/3. ([тех], f11 acceptance «[тех] eval:
фрази власника й синоніми дії … 3/3, без регресій інших».)

## Premise verified
- P-LOOP-SYNONYMS-BASE — **FALSIFIED in the direction of «nothing to fix»**: today's descriptions already map the
  synonyms. `poc/spike_synonyms.py` without `GROUPS`:
  `.engine/artifacts/spikes/loop-synonyms-baseline-2026-12-02.txt` — 51 phrases × 3, 151 of 153 (the two misses:
  «викресли купити хліб» → `tasks_complete` 2 of 3); `.engine/artifacts/spikes/loop-synonyms-baseline-hard-2026-12-02.txt`
  — 26 colloquial phrases (infinitives, «хай лікар буде …», «не треба, прибери», «будь ласка, пересунь», «впиши»,
  «занеси в календар») × 3, 78 of 78 — 2026-12-02.

## Outcome (scope narrowed — AUTONOMOUS, escalations 2026-12-02)
The groups of synonyms in the tool descriptions and the capability list in the loop instruction are **not built**:
with no failing phrase they could only move phrases (the risk the cannot-do work met, `rename-add-to` 0/3). What is
built is card 1725 point 3 — the phrases as a standing eval: `scripts/build_synonyms_eval.py` →
`evals/synonyms.jsonl` (76 cases, kind `loop`), judged by every `scripts/eval_run.py` before a deploy, so a later
description change that breaks a synonym is a regression. «викресли» waits for the owner (tasks/blocked/1735);
point 4 (what the app cannot do → «Цього я ще не вмію…») is S4 cannot-do, DONE.

## Out of scope (deliberately)
- The text Mom sees for «що ти вмієш?» (`assistant.GUIDE_UK`, J-4 step 3 / J-6) — user-visible, its words are a
  journey's; the loop instruction lists the same capabilities for the model only. Card 1725 asks for the instruction
  «тими самими словами, що «що ти вмієш?»» — the guide does not yet name delete / move / rename / done; changing it is
  a journey change (proposal, see Deferred).
- New tools or new arguments; the route model (`assistant.ROUTE_SCHEMA`, intent `edit`) — only tool descriptions and
  the loop instruction (f11 build parameters: «нових моделей і підказок поза описом інструмента й інструкцією циклу
  немає»).
- Relative moves without a target time («зсунь на годину пізніше») — `calendar_edit` takes a day and a time; S5
  only checks that such a phrase does not land on a wrong tool.
- Words for undo / cancel of a pending question («скасуй» under a proposal — proposal 1723).

## Seam (contract)
[phase 2]

## Decisions (with WHY)
[phase 2]

## Hardest seams (test-confidence points)
[phase 3]

## Invariants (rules that hold for every input in the stated domain)
[phase 3]

## Conversation delta
немає моделі розмови (`.engine/architecture/conversation-model.json` відсутній); нових станів, намірів чи питань
немає — лише описи інструментів та інструкція циклу.

## Exit criterion
[phase 4]

## Deferred to later slices
[phase 5]

## Open items requiring human decision (if any)
- немає.

## Critic notes (non-blocking)
