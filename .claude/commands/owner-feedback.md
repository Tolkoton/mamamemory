---
description: Take the owner's feedback at the level of the journey and the class, not one phrase. Splits the owner's words (verbatim) into observations, binds each to a journey and a step — or, when no journey has the step, makes it a question to the owner — names the class of the defect, checks every state of the inventory for the same defect, fixes the code and the journey in one unit (the owner's words are the approval), writes one test over the whole class, puts the phrase into the corpus, closes only on a deployed revision checked by someone else, sends a repeat of a class to a root-cause analysis, and asks for a new walk. `feedback.py check` holds the record. Use when the owner's answer under a walk card is anything but «так», and whenever the owner says a step of a journey behaves wrongly.
---

You are running **/owner-feedback**. `$ARGUMENTS` is the owner's feedback — the board task whose answer
it is (an answer under a walk card `owner_walk.py walk-card`, anything but «так»), or the words themselves.

WHY (board 412; `docs/research/2026-11-userflow/R4-flow-first-process.md` §3.3). mamamemory, 11.11 18:45:
«Я сказав, які в нас плани на сьогодні? А воно подумало і сказало. Скільки часу це займає?». The fix closed
the question of duration; on 12.11 the questions of the week's plan caught the owner's phrase the same way. A
complaint patched as a phrase comes back. Here it is taken as a class, over every state, journey first.

THE LINE STOPS (board 324). mamamemory, 2026-11-27: «в принципі, додаток не юзабельний взагалі» — four records ended
«J-1 v3 … на печатку власникові», the code did not change, and fourteen other slices were built in six days. The owner,
2026-12-03: «100 раз ми робили якісь правки, я казав, зроби правки, вони не робились.» An open complaint on the main
action (severity ≥ 3, or the core journey) stops new slices and features (`feedback.py gate`) until its fix is deployed
and checked by someone else. The answer to a complaint is a fix begun, never a card: nothing here asks the owner again
what the owner has already said. A wish («було б добре», severity 0–1) does not stop the line.

Obey `.claude/constitution.md`. Speak the owner's language; write the record in the language of the
project's documents; technical terms stay English.

## 1. The quote and the observations

Copy the owner's words **verbatim**, with the date and where they were said. Split them into observations —
one thing that went wrong each. Every observation gets its own record: `.claude/templates/feedback-record.md`
→ `.engine/feedback/NNN-<name>.md` (the next free three-digit number), the same `Цитата:` in each.

## 2. The journey and the step

For each observation: which journey (`.engine/journeys/J-N-*.md`) and which step of its sample dialog. A
step no journey has is the class **«відсутній J»**: behaviour nobody wrote down is a product decision
(Article 5). Put the question to the owner (`board.py open-item --to blocked`: what they said, the journey it
would go into, options with your advice), name it in `Питання власникові:`, and nothing else is done for that
observation — no slice, no code.

## 3. The class

One of: стан, перехід, вихід, відсутній J, текст, поріг, дубль, модель (the conversation model, not the
journey, is wrong). Severity by NN/g, 0–4: frequency, impact, persistence.

## 4. The same places — every state, not the one where it showed

The table «Ті самі місця» lists every state `J-N S-k` of every journey — or every state of one kind, named in
`Обсяг:` (a pending question is `question`) — each «так» or «ні» with its evidence: a line of code, a test, a
step. «питання висить і ловить наступну фразу» is checked for every pending question, not for duration only.

## 5. The code and the journey together — the owner's words are the approval

`python3 .claude/hooks/feedback.py gate --fix .engine/feedback/NNN-<name>.md` first: exit 0 is the fix starting now,
before any other slice. Exit 3 names why not — a repeat (step 5a) or a closed record.

The owner asked for visible behaviour in the owner's own words: those words are the approval. Build the fix at once,
and in the same unit of work update the journey (states, exits, Given/When/Then; unless the class is «модель»), raise
its version (`J до:` keeps the old one) with a «Зміни» line `- vN — … (feedback/NNN)`, and seal it with
`python3 .claude/hooks/journeys.py amend-by-feedback j-N .engine/feedback/NNN-<name>.md` — the record's quote goes
to `approvals.md`. There is no second round of a seal: never `seal-journey` under a question for this. Behaviour the
owner did not name stays a question (Article 5) — that part only, in its own record of class «відсутній J».

## 5b. The short path — a screen or text fix by risk (board 222)

A fix of the screen or the text that the owner named in the owner's own words, which touches no data, money, access
or what the model understands, goes the short path: the code, a test, the deploy and the check on the deployed
revision (board 220) — no slice in the feature graph, no journey-critic round, no new version for a seal. The border
is a script, not a judgement: `python3 .claude/hooks/short_path.py check <the task or this record> [--base <rev>]` —
the owner's words found verbatim in their file (`Слова власника:` of a task, `Цитата:` of a record), no risk path
(`testing.py`'s list and `TESTING_RISK_PATHS`), no prompt or tool of the model (`MODEL_BEHAVIOR_PATHS`), no new
dependency, migration, schema file or public API contract. Exit 1 names the condition and the work goes the full
path (this command's steps, or `/plan-slice`; everything of Article 5 and any new behaviour). For a board task on the
short path the journey gets one line in «Зміни» with the owner's words and `python3 .claude/hooks/journeys.py note
j-N <task>` re-seals it; a feedback record keeps its own step 5 (`amend-by-feedback`). The overseer and the Stop gate
stay. A large diff here is a signal for the simplifier, not a refusal.

## 5a. A repeat — the analysis of the cause, not a third patch

`feedback.py` counts complaints by class and journey: a record whose class and journey an earlier record with another
quote has, or that names it in `Повтор:`, is a repeat, and `gate --fix` refuses it. `python3 .claude/hooks/feedback.py
rca .engine/feedback/NNN-<name>.md` prints the prompt for the agent `root-cause` (fresh, read-only); write its answer
as given to `.engine/feedback/rca/NNN-<name>.md` (`.claude/templates/feedback-rca.md`). «та сама причина» → the fix of
the cause goes on. «хибний підхід» → one finding for the owner in human words with advice
(`board.py open-item --to blocked --reason decision`); this class waits for the owner's word (`Слово власника:`), the
rest of the line does not.

## 6. One test on the class, the phrase in the corpus

`Тест:` — one test, parametrised over every state answered «так». With a conversation model
(`.engine/architecture/conversation-model.json`), the owner's phrase goes into the regression corpus for
ever (`tests/conversations/complaints.json`, board 209) and `Корпус:` names its id.

## 7. The fix, deployed and checked by someone else, then a new walk

Fix the class (`/bugfix` discipline: the test red first, the smallest change). The record closes only when the fix is
in a deployed revision and someone other than the builder checked it there (board 220): `Стан: закрито`,
`Виправлено: <revision> · <where deployed>`, `Перевірено: <date>, <who>: <evidence file>`, `Випадок: <the dataset
case or E2E step that names this record>`. A changed journey alone closes nothing. Then
`python3 .claude/hooks/owner_walk.py walk-card j-N --feedback .engine/feedback/NNN-<name>.md` — a card for what only
the owner can judge (convenient, clear); it does not hold the closing of the record.

## 8. The check

```bash
python3 .claude/hooks/feedback.py check .engine/feedback/NNN-<name>.md
```

Exit 0 is the record standing. Exit 3 lists what is missing — a state not looked at, a journey not changed
with the fix, a test that misses a state, no new card, a record that says it is closed without the external check:
do it, never edit the check's output away. `feedback.py status` shows every open complaint with its age in hours.
