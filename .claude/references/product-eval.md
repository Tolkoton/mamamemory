# The yardstick of a product with a model in the loop — real data only (board 508)

Read on demand: by `/master-architect` (M4, M5) and `/feature-architect` when the product gives a person's open
language to a model; by anyone who writes a smoke, a probe or an eval against a live model. The mechanics:
`python3 .claude/hooks/product_eval.py check | run | number`.

## The owner's rule

2026-12-03, verbatim: «тести оцінки ми всі eval-системи ми будуємо тільки після того, як ми зібрали найпростішу
версію продукту … І тоді ми від нього відштовхуємося. Значить, нам треба заборонити йому генерити свої сценарії.»
And about mamamemory: «викидай всі … тест-кейси, які він придумав сам. Їх не має бути в датасеті, і збирай датасет
з того, з реальних даних.»

**No case is invented by the agent.** Not a generator, not a «seed», not a spike's or a probe's phrase, not a test
account. An empty dataset is more honest than an invented one: «no number yet» is true, «no regressions» on
invented phrases was false.

## Why

mamamemory: 235 cases from 2026-11-21, about 220 invented by the agent for its own slice (`spike…`, `probe…`, `seed`),
5 from real traces, 5 from the owner's words; each checked one step of a decision. The run said «no regressions».
Mama's first real session (2026-11-27): 0 of 10. Traces of the conversation appeared in week four; real phrases were
exported once. Checks against the live model required an exact match from one run: 27 of 87 deploy requests were
cancelled on them.

The sources (read 2026-12-03):
- Hamel Husain, Shreya Shankar, <https://hamel.dev/blog/posts/evals-faq/>: «Error analysis is the most important
  activity in evals»; «Start with error analysis, not infrastructure»; «Look at 50 to 100 real user conversations
  and find the most common ways the product is failing». Invented data «cannot tell you how common a failure is in
  production». «If you're passing 100% of your evals, you're likely not challenging your system enough.»
- Langfuse, <https://langfuse.com/academy/monitoring/error-analysis>: «Generic metrics rarely match what's actually
  failing»; for each kind of failure a decision — fix once, add a check, or watch; repeat after a change of the
  prompt, the model or a new feature.
- Anthropic, «Demystifying evals for AI agents», <https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents>:
  «20-50 simple tasks drawn from real failures is a great start»; a good task is one two experts would judge the same
  way independently; grade «what the agent produced, not the path it took»; balance «should happen» with «should
  not»; a code grader where possible, a model grader checked against a human — «You won't know if your graders are
  working well unless you read the transcripts»; several runs, and for a product a person uses all k must pass.

The sources allow synthetic data to start when nothing real exists. The owner's rule is stricter, and the order
below makes a start without it possible: the simplest version works first, and real data comes from its use.

## The order

1. **The simplest version is deployed** (`simplest-version.md`; for a project, the walking skeleton of M5).
2. **Every turn leaves a trace from the first deploy** — part of the skeleton, not a later feature: the phrase, the
   context sent to the model, the tools called with their arguments, the answer, every model call, the revision, the
   account. A trace has an id; the account says whose it is.
3. **The owner or a real user uses it.** Not the agent, not a test account.
4. **Error analysis** — the procedure of the sources: read the traces one by one; in each, note the **first**
   failure in a sentence; group the notes into kinds; count each kind; read until new traces bring no new kinds.
   The rubric is written after reading, never before. For each kind a decision: fix once, add a case, or watch.
5. **The dataset** from what was read: a case for each kind worth a check, with its source.
6. **The run**: `product_eval.py run` — the number, per revision.

Repeat 3–6 after a change of the prompt, the model, a tool, or a new feature.

## A case

`product_eval.py` holds the form (its docstring has the JSON). In words:

- **the source** — a real conversation's trace (`trace` id + `account`) or the owner's verbatim words with the date
  and the place (`owner` + `when`); an owner complaint recorded by `conversation.py complaint` is carried by a case
  whose source names it (`complaint: c001`) — `check` finds a complaint no case carries;
- **the conversation before the phrase** (`history`), **the phrase**, and **what the person wanted** — one sentence;
- **a checkable result of the whole answer** — what was recorded, what was shown, what was said (`must`,
  `must_not`: `contains` or `matches`). Never the intent a router chose or another step of the decision: the
  person does not see the steps;
- **a pair** «must happen / must not happen» where one exists (`pair`).

`check` refuses (exit 1, each named): no source; a bare string as source; a trace id or an account carrying `spike`,
`seed`, `probe`, `generated`, `synthetic`, `fake`, `invented`, `test`, `demo`, `example`, `sample`, `mock`, `dummy`;
the owner's words without a date; a trace absent from `PRODUCT_EVAL_TRACES` when that directory is set; no phrase,
no `wanted`, no check of the result, a check of anything but recorded/shown/said. The Stop gate runs it whenever
the dataset exists.

## Where the data lives

`.engine/product-eval/dataset.json`, or `PRODUCT_EVAL_DATASET` in `.claude/project.env`. When the goals speak of
personal data, the dataset and the traces live **outside git** (the variable names a path outside the repository);
in git stay only the owner's words. The run records (`.engine/product-eval/runs/`) hold the revision, the counts and
the ids — never a phrase or an answer — and are committed.

## The run and the number

`product_eval.py run` gives every case to the product's adapter (`PRODUCT_EVAL_RUNNER`): the real model, against
the deployed revision or the same code path. k runs, 3 by default; **a case passes only when all k pass**. It prints
N of M, the **first five minutes** apart (the cases whose phrase is one of the first three of its conversation —
where a new person decides whether the product works), every failure with the phrase, what was wanted and what
broke, and what got worse against the previous run. `product_eval.py number` prints the last number of a revision:
what board 220 and the reports read. Each run records `in_session` — whether it ran inside a Claude Code session;
only a run outside one is an external check: `done_check.py record` makes a model slice DONE from it when the
contract's `Real cases:` pass and nothing got worse (`e2e.md`, «DONE is the external check's word»).

The number of a capability set starts low and that is right; a regression set stays near 100 %. A dataset at 100 %
on its first run is not challenging the product.

The agent never deploys and never runs the real model with the project's secrets: the run on the deployed revision
is the operator's (`e2e.md`, «The request to the operator»).

## Any check against a live model

A smoke, a probe, a sketch's measurement, an eval: **a threshold over k runs, never an exact match from one run**.
One run of a model is a sample; three in a row at 75 % each pass together about 42 % of the time. Write the
threshold and k beside the check (`e2e.md`, «The judge» and «The corpus» hold the same for the journeys).

## What this is not

- Not the code's tests: they check the mechanics and stay; they say nothing about whether the product works.
- Not `conversation.py gen`: its corpus is generated from the conversation model's own examples — a check that
  the router obeys the model (mechanics), never the product's number. Its complaints are real and go into the
  dataset.
- Not a generator: nothing here writes a case. A case is written by a person reading a trace.
