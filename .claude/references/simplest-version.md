# The simplest version first — a product with a model in the loop (board 219)

Read on demand: by `/master-architect` before the M2/M3 proposal, by `/mvp-architect` and `/feature-architect`
when the thing has a model in the loop, by the `master-critic` (its `simplest` lens) and the `feature-critic`.
The mechanics: `python3 .claude/hooks/simplest.py check [--record PATH]`.

## When it applies

A **model in the loop**: the product (or the feature) gives a person's open language to an LLM — a conversation,
an assistant, an agent with tools. The journeys say `Інтерфейс: розмова` or `екрани і розмова`, the goals name a
voice, a chat or an assistant, or the design puts an LLM call between what a person says and what happens.
Not for a product without a model in the loop: there is nothing to compare, and nothing here is asked of it.

## Why

mamamemory's design was approved on 2026-11-05 by reading documents: the code led the conversation — a router of
18 intents, a narrow parse after it, states and about 30 kinds of question and answer. Its first real session
(2026-11-27): 10 phrases, 0 gave mama what she asked for. The owner had proposed something simpler three times
(«просто перепитати, якщо вона не розуміє точно, це було б логічніше, чим продумувати мільйон шляхів»). Nothing in
the engine asked whether the complexity was needed: the M2 PoC proves a technical premise, not that.

The sources (read 2026-12-03): Anthropic, «Building effective agents» — «find the simplest solution possible, and
only increasing complexity when needed», complexity «only when it demonstrably improves outcomes»; a workflow
(steps fixed in code) fits a task that decomposes «easily and cleanly» into fixed subtasks, the model leads for
«open-ended problems where it's difficult or impossible to predict the required number of steps»; start with
direct API calls, not a framework. Yuval Yeret (Scrum.org): «try one approach, see how it performs, and only then
try others»; «Put it in front of real customers and see how it's doing.»

## The simplest version

Built as a sketch, before the M2/M3 proposal (and before a feature's design): its code lives in
`sketches/simplest/` (the sketch quarantine, `references/sketch-record.md`) and never becomes product code by
itself — what of it goes into the product is decided in M2/M3.

- **One model, one direct API call** per turn. No framework, no router, no states, no intents.
- **The whole conversation in the context** — every earlier turn goes back to the model.
- **Tools with full descriptions** (the rules below) for what the product does: read, write, delete.
- **A write or a delete only after a «так» the code holds**: the tool returns a proposal, the code keeps it, and
  the change happens only when the person's next phrase is a yes. The model cannot skip the confirmation.
- **The loop stops on a condition**: a maximum number of tool steps per turn.

The tools follow «Tools: their descriptions» in `references/conversation-model.md` (the rules of the source).

## The owner's phrases — never invented

15–20 things the **owner** would say to the product, verbatim, each with its date and the file it is written in
(the interview journal `.engine/goals/interview.md`, an answer in a board task, a journey's sample dialog the
owner approved). None at hand → one question to the owner: «Напишіть 15–20 речей, які ви сказали б продукту,
так, як сказали б уголос.» The agent does not write phrases: `simplest.py check` finds every phrase, verbatim, in
the file its row names — as a whole saying: a «…» quote or a line of its own, never a fragment of a longer one.

## The record `.engine/architecture/simplest-version.md`

A feature's own: `.engine/architecture/feature/<slug>-simplest.md`; an MVP's: `.engine/architecture/mvp/<slug>-simplest.md`
— checked with `simplest.py check --record <path>`.

~~~markdown
# Найпростіша версія — <проєкт або функція>
Вибір: найпростіша
Підстава: <one sentence>

## Що збудовано
<sketches/simplest/: the model, the tools, the confirmation; why this is the simplest version>

## Команда і вивід
```
$ <the exact command, from the project root>
<its output, as it came>
```

## Фрази
| # | Фраза | Джерело | Найпростіша | Так/ні | Час, с | Ціна, $ | Складніша | Так/ні | Час, с | Ціна, $ |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | що в мене сьогодні? | 2026-11-07, .engine/goals/interview.md | прочитала три події дня | так | 2.1 | 0.004 | — | — | — | — |
~~~

- `Вибір:` — `найпростіша` or `складніша`.
- `Підстава:` for `складніша` — either `виграш` (on the same phrases the complex design has more «так»), or
  `обмеження <line>` — a standing G, C or D line of the goals the simplest version measurably does not hold (time,
  price, the safety of a write), with the measured number in the sentence.
- `Джерело` — a date (`YYYY-MM-DD`) and a path in the project that holds the phrase verbatim.
- `Так/ні` — did the person get what they asked for; `Час, с` and `Ціна, $` — numbers from the run.
- The three columns of the complex design are filled when `Вибір: складніша`, measured on the same phrases.

## The rule

A more complex design — a router, states, intents, steps fixed in code for open language — is proposed only with a
number beside it: on the same phrases it beats the simplest version, or the simplest version measurably breaks a
named constraint of the goals. `simplest.py check` refuses: a conversation model or a router key with no record, or
with a record that chose `найпростіша`; fewer than 15 phrases; a phrase not found verbatim in its source; an empty
or non-numeric measurement; `виграш` where the complex design does not have more «так»; `обмеження` naming a line
the goals do not have. The conversation model (`references/conversation-model.md`) is then required only where the
complex design won (`conversation.py check` reads the record).

## What the owner sees on M2/M3

Not a map to approve but the table of two variants: each phrase, what each version did, «так»/«ні», the time and
the price — and the line `simplest.py check` prints, e.g. `найпростіша: 14/18 так, медіана 2.1 с, $0.004 на фразу ·
складніша: 17/18 так, медіана 1.4 с, $0.006 на фразу · вибір: складніша (виграш)`. The owner approves the number,
not the document.
