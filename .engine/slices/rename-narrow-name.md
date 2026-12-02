# Slice rename-narrow-name — planning artifact

Driven by feature f11-rename (`.engine/architecture/feature/f11-rename.md`, slice S3a; depends on S1 rename-core,
deployed in revision 00075). Frame supplied by the feature artifact, ratified by the owner 2026-12-02 «1 так, 2 так,
3 так.». Acceptance: J-2#AC-58, J-2#AC-60, J-2#AC-62 (journey J-2 v5, sealed; state S18).

## Goal
When Mom names the item but not the text — «допиши до таски на 16:00», «перейменуй задачу купити бульбу» — she gets a
narrower question with a «Скасувати» button instead of «Не зрозуміла»: «Що дописати до «<назва>»?» or «Скажіть нову
назву для «<назва>».». Her next phrase is taken as the text and leads to S1's «Змінити назву «…» на «…»?»; a
question, a command or a phrase with a day or a time is a new command; «Скасувати» and the stop words end it with
«Добре, нічого не змінюю.»; 10 minutes after its last showing the question no longer counts — the server takes a
later phrase as new and the page greys the question and «Скасувати» at that moment, also after returning from the
background, before she says anything. Measured by: AC-58, AC-60, AC-62 green in tests through the HTTP app and the
page; the new eval cases each `k == runs == 3` with no regressions; the smoke on the walker tag passes.

## Premise verified
- P-LOOP-NARROW — the loop model calls `rename` with no `append` / `new_title` and a new argument `ask` (`append` for
  «допиши / додай до», `new_title` for «перейменуй / зміни назву») when the text is missing, and the cannot-do spike's
  phrases keep their tools. Evidence: `.engine/artifacts/spikes/rename-narrow-name-loop-2026-12-02.txt`
  (`poc/spike_rename_narrow.py`: 10 narrow phrases + the 23 phrases of `poc/spike_cannot_do.py`, 3 runs each, the
  draft property and sentence of Seam 2) — 2026-12-02: 99 of 99 `PASS`, `SPIKE PASSED` (the eight phrases without
  text → `rename` with the right `ask` and no text, 24/24; with text → `append` / `new_title` as before; every
  cannot-do case on its tool).
- P-LOOP-NARROW with the sentence placed just before the cannot-do sentence (Seam 2, which keeps that sentence last):
  `.engine/artifacts/spikes/rename-narrow-name-loop-before-add-to-2026-12-02.txt` (`BEFORE_ADD_TO=1`) — 99 of 99,
  `SPIKE PASSED` — 2026-12-02.
- P-RENAME-CLASSIFY — one narrow call (`gemini-3.8-flash`, thinking `low`, the prompt of Seam 3) tells the text for
  the title from a question / command / phrase with a day or a time, under both stages. Evidence:
  `.engine/artifacts/spikes/rename-narrow-name-classify-2026-12-02.txt` (`poc/spike_rename_classify.py`: 25 phrases ×
  3 runs, 75/75, `SPIKE PASSED`) — 2026-12-02. With the J-2 S18 interference rows («покажи документ», «видали задачу aSXSA», «що в мене сьогодні?»,
  «розказати Сему про персональних асистентів», both stages) and two neighbours — 33 phrases × 3, 99/99:
  `.engine/artifacts/spikes/rename-narrow-name-classify-interference-2026-12-02.txt` — 2026-12-02.
- P-BACKGROUND (inherited from f9 through the feature artifact): page timers are throttled in the background, so the
  grey after returning is computed from a stored deadline on `visibilitychange`, not from the timer — documentation,
  `untested — common knowledge`; checked by the page test with a substituted clock and a dispatched
  `visibilitychange` (Seam 5).
- The 10 minutes are the owner's (J-2 v4 changelog, 2026-11-23: «якщо 10 хвилин не відповідає, то теж скасувати
  автоматично»), counted from the last showing (J-2 S18 «10 хвилин — від цього показу», S13).

## Out of scope (deliberately)
- «Котрий день — «…» о <час>? Скажіть день.» and «О <час> кілька. Яку саме? Скажіть назву.» (stages `rename_day`,
  `rename_row`) — f11 S3b, built on this slice's parse function and expiry.
- «Скасувати» and 10 minutes under «Що змінити …?», «Яку задачу?», «На коли перенести …?», and under S1's «Змінити
  назву …?» yes/no question — f9 S4 / S6 / S7 and a later J-2 version, split in «Deferred».
- «Скасувати» answered by the page itself without internet (f9 contract «S7: … власник цього — S7»); here an answer
  that could not be sent leaves the narrow question live (AC-62), nothing more.
- The offline text for every other question (AC-53 is f9 S7's); here only under a narrow question.
- Synonym groups in tool descriptions — f11 S5 (narrowed to a standing eval, `evals/synonyms.jsonl`).

## Seam (contract)
- **Seam 1 — the narrow question** (`src/mamamemory/actions.py`):
  - `propose_rename(context, items, new_title, append, via, *, choice=None, missed="", ask=None)` — new keyword `ask:
    Literal["append", "new_title"] | None`. With neither `new_title` nor `append` and `ask` set, the proposal stores
    `ask`; where S1 went to stage `confirm` (one item, or after the choice «Котрий …?»), it goes to stage
    `rename_text` (`ask == "append"`) or `rename_name` (`ask == "new_title"`) with the title read from Google now (as
    `_rename_confirm` does; gone / completed — S1's «Вже немає …» / «Вже виконано …»).
  - Texts: `ASK_APPEND = "Що дописати до «{}»?"`, `ASK_NEW_NAME = "Скажіть нову назву для «{}»."`; on a re-ask the
    same text plus `EXAMPLE_APPEND = " Наприклад: «розказати Сему»."` / `EXAMPLE_NAME = " Наприклад: «Купити
    картоплю»."` (J-2 S18 «удруге перепитала — з прикладом»). Each with `prefix` as S1 (`missed`).
  - Reply: `Reply(text, Question("action", _element_id(proposal), None, expires_in_s=600), choices=["Скасувати"])`.
  - The proposal gains `shown_at` (ISO, `now` of the showing), written at every showing of the narrow question (first,
    re-ask) and by Seam 4.
- **Seam 2 — the tool** (`src/mamamemory/tools.py`): `rename`'s schema gains `ask` (`{"type": "string", "enum":
  ["append", "new_title"], "description": "Only when she did not say the text: «допиши до …» → append; «перейменуй
  …» → new_title"}`) and its description gains, just before its last sentence («Whatever X is — …: this tool, never cannot_do.», which
  stays last — `tests/test_cannot_do.py` b8), the spike's sentence verbatim: «When she names the item
  but not the text — «допиши до лікаря», «додай щось до назви лікаря», «перейменуй задачу купити хліб», «зміни назву
  лікаря» — still call this tool, with no append and no new_title, and ask: append for adding to the title,
  new_title for a whole new title; the app asks her for the text.». `_rename`: no text and `ask` one of the two →
  the same subject resolution as today (title, «це», time) and `propose_rename(..., ask=ask)`; no text and no valid
  `ask` → `NO_SUBJECT` as today; a text and `ask` together → the text wins, `ask` is ignored (S1's path).
- **Seam 3 — the parse function** (`src/mamamemory/actions.py`):
  `parse_answer(stage: str, text: str, item: dict[str, Any], now: datetime, *, ai: Any) -> dict[str, Any]` — the f9
  contract's `(stage, text, item, now) → {kind…}` (f9 S4 adds its stages to it later). For `stage ∈ {"rename_text",
  "rename_name"}`:
  - `matching.normal(text)` in `STOP = NO | {"нічого", "скасуй", "відміни", "скасувати"}` (S1's `NO`, `actions.py:30`,
    so «ні, не треба», which ends S1's question, is never taken as a title here)
    → `{"kind": "stop"}` (J-2 S18 «стоп, «ні», «не треба», «нічого», «скасуй», «відміни» чи «Скасувати» → S8»);
  - in `REPEAT ∪ {"так", "да", "добре", "повторіть", "ще раз", "не почула", "що ви сказали"}` → `{"kind": "repeat"}` (S18 «перепитує чи «так», «добре» → S18»);
  - otherwise one call `ai.generate_json("parse_rename", prompt, {kind: text | other})` — the spike's prompt
    verbatim (`poc/spike_rename_classify.py` `prompt`), model `parse_rename: ModelChoice("gemini-3.8-flash", "low")`
    in `config.DEFAULT_MODELS`; `text` → `{"kind": "text", "text": <the phrase without fillers>}`: the phrase stripped of spaces
    and of `FILLERS = {"е", "е-е", "ее", "еее", "ем", "м-м", "мм", "ну"}` as whole words, ignoring case, at its start and its end, repeatedly,
    together with the punctuation between the filler and the rest (`,` `…` `...` `.` `?` `!` and spaces): «ну розказати
    Сему, е-е.» → «розказати Сему» (the comma before a stripped filler and a final mark after it go with it); a final
    `.` of the remaining text is dropped as well when it ends in exactly one `.` (a title carries no sentence period;
    «розказати Сему...» and «…» stay as said) — on the raw text split on whitespace, not on `matching.normal(text)`, so
    the title keeps her punctuation and capitals — J-2 1l «вставні звуки («е-е», «ну») у назву не йдуть» («е-е розказати
    Сему» → «розказати Сему»; «ну розказати Сему, е-е» → «розказати Сему»; a filler inside the phrase stays — it may
    be part of a name); nothing left after stripping → `{"kind": "repeat"}`; `other` →
    `{"kind": "other"}`.
  - Errors: the call raises or returns neither → `{"kind": "text", "text": <without fillers, as above>}` (nothing is written without S1's
    «так», and «ні» under that question costs one phrase; logged `{"event": "error", "kind": "ParseRenameFailed",
    "error": <type>}`, C1). `LoginExpired` / `MissingScopes` cannot come from it (no Google call).
- **Seam 4 — the answer and the expiry** (`actions.answer` → `_answer_rename`, `labels`, `http/app.py`):
  - `labels()` returns `["Скасувати"]` while the current proposal is `rename` at stage `rename_text` / `rename_name`
    (so `/api/action/answer` accepts the button).
  - At those stages: `now - shown_at >= 600 s` → the proposal is deleted and `None` returned (voice: the phrase goes
    to the loop as new; button: `NOT_ACTUAL`). Else by `parse_answer`: `stop` → «Добре, нічого не змінюю.», proposal
    deleted; `repeat` → the same question with the example, `shown_at` now — at these stages a re-ask never
    ends the question (J-2 S18 «перепитує чи «так», «добре» → S18», no count; S1's `MAX_REPEATS` does not apply):
    only the 10 minutes, a stop word or «Скасувати» end it; every showing from the second one on carries the example; `text` → `append` (stage `rename_text`) or `new_title`
    (`rename_name`) set to the text, then S1's `_rename_confirm` (new step, new question id: «Змінити назву «…» на
    «…»?» «так» «ні»; nothing written); `other` → proposal deleted, `None` (the loop answers as without a question).
  - `/api/speak` accepts an optional `question_id` (str): equal to the current proposal's element id at a narrow
    stage → `shown_at = now` (`actions.touch(session, store, question_id, now)`, inside `store.transact`, only when the id is the current
    proposal's and `now - shown_at < 600`; otherwise nothing); anything else ignored, the audio as today.
  - `replies.Question` gains `expires_in_s: int | None = None` (default keeps every other question as it is; JSON
    carries it; `Question(**body["reply_to"])` accepts it).
- **Seam 5 — the page** (`src/mamamemory/web/`): when the page shows a reply whose `question.expires_in_s` is a number,
  it stores `{question id, deadline = clock() + expires_in_s·1000}`; any newer reply from the server (not a failed
  send) clears it. When the clock passes the deadline — by a timer and on `visibilitychange` to visible — without a
  request, the page greys exactly that question's buttons («Питання вже не діє.» after them, as `retire`) and drops
  `reply_to` **only while `reply_to` is still that question** (after «розказати Сему» the confirm «Змінити назву …?»
  is `reply_to`, and the old deadline must not take it away). 🔊 under that question sends
  `question_id` with `/api/speak` and moves the deadline to `clock() + expires_in_s·1000` only after a `/api/speak` request carrying `question_id` came
  back ok (any part — the server then touched `shown_at`) and only while the question is still live on the page; a failed
  🔊 keeps the old deadline, and 🔊 under a greyed question does not un-grey it. «Скасувати» under a narrow question
  behaves as a press in a card (J-2 13b, 1h): it stops 🔊 reading, discards recognised text waiting for ➤ in the field,
  and while 🎤 is red or «Розпізнаю…» stops the recording and discards it — then sends the press. A send that failed because there is no internet while the question is live: the page shows
  «Немає інтернету. Спробуйте, коли з'явиться.», the question's buttons stay enabled without the note, `reply_to` stays
  that question and the deadline does not move.
- Dependencies (injected): `ai` (the model), `store`, `calendar`, `now` — as S1; the page's clock and timers are
  injectable in the page module for tests.
- Does NOT do: S3b's stages; «Скасувати» / 10 minutes under any other question; offline «Скасувати» by the page; any
  change to S1's texts, `NO_APPEND` / `NO_RENAME` or the confirm stage; other tools' descriptions.

## Decisions (with WHY)
- Q1: the loop says which question by a new argument `ask` — chosen because the spike gives 30/30 on 10 phrases
  with the sentence, and the code then needs no list of verbs. Rejected: the code reads the verb from Mom's phrase
  (`context.text`, «допиш» / «перейменуй» / «назв») — cheaper (P1) but recognised speech varies («допишіть»,
  «доповни», «щоб називалось»), and a wrong guess asks the wrong question; the model already reads the phrase. Also
  rejected: an empty string in `append` / `new_title` — the schema cannot force an empty string, and the model drops
  empty arguments.
- Q2: one narrow model call classifies the answer, after code takes the stop / repeat words — chosen because
  P-RENAME-CLASSIFY (already accepted under P1 in the feature: one call per answer under a narrow question) and the
  spike give 75/75, and AC-58 needs «Подзвонити Вольфу завтра» to be new while «розказати Сему» is text. Rejected:
  code only (anything not a stop word is text) — breaks AC-58's «нова задача»; the loop model on the answer — a full
  tool call per answer, and the loop would need the pending question in its prompt.
- Q3: a failed classify call counts as text — chosen because the next step is a yes/no question and nothing is written
  without «так». Rejected: as `other` — the phrase would go to the loop, which may add a task from «розказати Сему»;
  as «Не вдалося…» with the same question — one more turn for a failure she cannot fix.
- Q4: the expiry is checked by the server at the answer (from `shown_at`), and the page greys from its own deadline —
  chosen because the f9 contract says so (server the source of truth, page counts from receipt, P-BACKGROUND).
  `shown_at` is the request's `now`, a few seconds before the page receives the reply — accepted: the window is
  seconds wide against ten minutes. Rejected: page only — best: no server state and no `/api/speak` change; loses
  because a phrase sent by a page whose clock is wrong (or a tab left open) would still answer; a server job — no push
  channel, N5.
- Q5: the narrow stages live in the same `rename` proposal (`actions/current`) as S1's stages — chosen because f11's
  «S1 → усі» contract already names `rename_text`, `rename_name` there and the answer path, ids and «Питання вже не
  діє.» come with it. Rejected: a separate pending kind — a second store path and a second answer route.
- Q7: fillers are stripped by code from a closed list at the ends of the phrase — chosen because the classify spike
  already returns `text` for «е-е розказати Сему» and a code list costs nothing (P1). Rejected: the model returns the
  cleaned text — one more field in the schema and a new spike of P-RENAME-CLASSIFY, for a short closed list of sounds;
  stripping fillers anywhere — «Ну» or «Ем» can be part of a name inside a phrase. The final `.` of the remaining
  text is dropped too: speech recognition ends a phrase with a period (owner's trace «…асистентів.»), which is not her
  word and would sit inside the title; other marks without a filler («розказати Сему!») stay as said (J-2 1l «як
  сказано»).
- Q6: offline under the narrow question only — chosen to meet AC-62 without changing the offline text and the grey of
  every other question (AC-53 is f9 S7's). Rejected: change `NOT_SENT` for all — touches the tested behaviour of
  every question now.

## Hardest seams (test-confidence points)
- **Seam A: the expiry at the boundary** — the store's `shown_at` and an injected `now`: 599 s — the answer counts;
  600 s — the phrase is new and the proposal gone; a re-ask and a 🔊 with the matching `question_id` at 500 s move the
  count (the answer at 1000 s counts), a 🔊 with another id does not; a 🔊 at 650 s, then the phrase at 660 s → new, proposal
  gone; «Скасувати» by `/api/action/answer` at exactly 600 s → `NOT_ACTUAL`. Rules out a count from `created` or from
  the first showing, and a `touch` without its guard.
- **Seam B: AC-58 through the HTTP app** — the day card, «допиши до таски на 16:00» (scripted loop `rename` with
  `at_time` and `ask: append`), «Що дописати до «Sam read doc, esg marking page»?» with `choices == ["Скасувати"]`
  and `expires_in_s == 600`; then three branches from that state: «розказати Сему» (classify `text`) → the S1
  question, no write; «Скасувати» by `/api/action/answer` → «Добре, нічого не змінюю.», no write; «Подзвонити Вольфу
  завтра» with `reply_to` (classify `other`) → the reply equals the same phrase's reply with no question (same
  scripted loop), no rename proposal, the title unchanged. Rules out an answer path that renames from a new command.
- **Seam C: AC-60** — task «Купити бульбу», «перейменуй задачу купити бульбу» → «Скажіть нову назву для «Купити
  бульбу».» with «Скасувати», nothing written; «купити картоплю» → «Змінити назву «Купити бульбу» на «Купити
  картоплю»?» (S1's capital). A press in a card while it is live → the narrow proposal is gone, a later «купити
  картоплю» is a new phrase.
- **Seam D: the classify call is made only when needed** — stop and repeat words make no model call (a counting
  fake); «ні, не треба» is a stop (S1's `NO`); a raising fake gives the S1 question with the phrase as text.
- **Seam F: fillers** — classify `text` on «е-е розказати Сему», «ну розказати Сему, е-е», «ну розказати Сему, е-е.», «Е-е… розказати Сему», «розказати Сему.» (→ «розказати Сему»; «розказати Сему!» and «розказати Сему…» stay as said — only a single final `.` goes) →
  S1's question with «…, розказати Сему» (capital and punctuation inside kept); «розказати Ну Сему» keeps «Ну»; «е-е»
  alone → the same question again with the example, nothing proposed; and with a raising classify fake the same
  stripping. Rules out stripping after `matching.normal` (it turns «е-е» into «е е» and loses the case).
- **Seam G: re-asks never end it** — «що?», «так», «добре», «повтори» five times in a row: each time the same question
  with the example, the proposal alive, `shown_at` moved; then «розказати Сему» → S1's question. Rules out S1's
  `MAX_REPEATS` leaking into the narrow stages.
- **Seam E: the page** — a Node test with a substituted clock: the deadline passes → the buttons grey with the note
  and the next send has no `reply_to`; a `visibilitychange` after the clock jumped past the deadline (timer never
  fired) → the same; 🔊 moves the deadline; an offline send → «Немає інтернету…», buttons enabled, `reply_to` kept;
  the input's text untouched on expiry, 🔊 and offline. A newer reply clears the deadline: narrow question, «розказати
  Сему», the confirm «Змінити назву …?» at 9:50, the clock past 10:00 → `reply_to` is still the confirm and its buttons
  live. «Скасувати» with recognised text waiting for ➤ → the field empty, then the press sent; while 🎤 is red → the
  recording stopped and discarded, then the press. Rules out a grey that waits for the next reply, and a stale deadline
  that takes away a newer question.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — no answer under a narrow question writes to Google: the only write of the rename flow stays S1's «так» under
  «Змінити назву …?».
  - Domain: every phrase or button answer (text, stop, repeat, other, expired, classify failure) to a `rename_text` or
    `rename_name` question, voice or `/api/action/answer`, and a press in a card while it is live (the card press
    replaces `actions/current`, as S1's — the narrow answer is gone).
  - Source: J-2 S18 (its exits go to S3, S8, S2, S1 — none to S4) and AC-58 / AC-60 «нічого не змінено».
  - Broken by: a `text` branch that patches at once, or an expired answer that falls through to the old step.
- **I2** — after 10 minutes from the last showing nothing she sends is taken as the narrow question's answer.
  - Domain: every phrase and the «Скасувати» button, any time ≥ 600 s after the latest of: the first showing, a
    re-ask, a 🔊 with the question's id sent while the question was live (< 600 s after the previous of these).
  - Source: J-2 S18 «10 хвилин без відповіді → S1»; owner 2026-11-23; f9 contract S7.
  - Broken by: a count from `created`, a re-ask that does not reset `shown_at`, a check only on the page.

- **I3** — the text taken from a narrow answer (X or Y) never begins or ends with a filler sound.
  - Domain: every phrase classified `text` (or taken as text on a classify failure) under `rename_text` /
    `rename_name`, any number of fillers from `FILLERS` in any case, each with the punctuation around it (`,` `…` `...`
    `.` `?` `!`).
  - Source: J-2 1l «вставні звуки («е-е», «ну») у назву не йдуть»; Seam 3.
  - Broken by: the phrase used as said; stripping only the first filler; stripping on `normal(text)`; a filler
    matched only in lower case; a filler left behind by the comma or «…» stuck to it.

## Exit criterion
- Tests `tests/test_rename_narrow_name.py` on Seams A–D, F, G, I1–I3 (`test_I1_…` … `test_I3_…` on their Domains' edges)
  and J-2#AC-58, AC-60, AC-62 (server side) through the HTTP app; `src/mamamemory/web/rename_narrow_name.test.js` on
  Seam E (AC-62 page side), run by the suite as the other `*.test.js`. ruff, mypy clean; every existing test green (`tests/test_cannot_do.py`
  b8 included — the cannot-do sentence stays last).
- Eval: `scripts/build_rename_narrow_eval.py` writes `evals/rename-narrow.jsonl` — kind `loop` from the spike's 10
  narrow phrases (`expect.tool == "rename"`, `args_contain` `ask` and a new `expect.args_empty: ["append",
  "new_title"]` for the eight without text — `eval_run._loop_right` fails a call where any named key holds a non-blank
  value, as the spike's check did; `append` / `new_title` with the text for the two with it), and a new eval kind
  `rename_answer` (added to `eval_run.KINDS`, its own branch in `right()` — correct when `got.kind == expect.kind`, and
  for `text` the stripped text equal to `expect.text`, which the build script writes for each `text` case: the phrase
  itself, except «е-е розказати Сему» → «розказати Сему» — and in `replay`, running `parse_answer` on `{stage, item, text}`) from the
  classify spike's 33 phrases, which include every model-decided row of J-2 S18 in `.engine/journeys/interference.md`
  (lines 78–82: «що в мене сьогодні?», «розказати Сему про персональних асистентів», «Подзвонити Вольфу завтра»,
  «видали задачу aSXSA», «покажи документ») under both stages. The full `scripts/eval_run.py` run: each new case `k == runs == 3` (f11-rename.md line 29 «[тех]
  eval: … 3/3, без регресій інших», the frame the owner ratified 2026-12-02 «1 так, 2 так, 3 так.») (threshold
  owner-ratified); every `synonyms-*` case (`evals/synonyms.jsonl`, 76 — the
  `rename` description changes here, and no base holds them yet) `k == runs == 3` in the same run, absolutely (the
  same f11 rule); the older cases `regressions == []` against exactly `evals/local/results/20261202T165002Z-83eb019.json`
  and `.engine/artifacts/spikes/cannot-do-full-eval-2026-12-02.json`, each read with `eval_run.read_base` and
  computed by the rule of `eval_run.regressions`; and no older case that was `ok` in a base is unjudged in
  this run (a model failure is rerun, as before every deploy).
- Smoke `scripts/smoke_rename_narrow_name.py` on the walker tag (Sonko), any hour (tomorrow): an event «перевірка
  назви <sha7>» at tomorrow's free hour; «перейменуй подію перевірка назви <sha7>» → exactly «Скажіть нову назву для
  «перевірка назви <sha7>».», `choices == ["Скасувати"]`, `question.expires_in_s == 600`; «Скасувати» → «Добре,
  нічого не змінюю.»; «допиши до події перевірка назви <sha7>» → «Що дописати до «…»?»; «розказати Сему» with
  `reply_to` → «Змінити назву «перевірка назви <sha7>» на «перевірка назви <sha7>, розказати Сему»?»; «ні»; the
  title unchanged on a fresh «що в мене завтра?»; clean-up: the event deleted; `SMOKE PASSED`, exit 0; the output kept in
  `.engine/artifacts/smoke/rename-narrow-name-tag-<date>.txt`.

## Deferred to later slices
- S3b's stages `rename_day`, `rename_row` — why later: S3b (depends on S2, S3a) — what S3b pays: adds its stages to
  `parse_answer`, `labels()` and the expiry check (the same proposal, Q5) — revisit trigger: S3b's plan.
- «Скасувати» under «Що змінити …?» — owner f9 S4 (f9-buttons.md:145-146); under «Яку задачу?» — f9 S6 (f9:161); the 10
  minutes under those and «Скасувати» / 10 minutes under «На коли перенести …?», offline and expired-login
  «Скасувати» answered by the page, the offline text under every question — f9 S7 (f9:167–170, 203–206). What they
  pay (the handoff, f11 «S3a → f9 S4, S7»): `labels()` gives «Скасувати» only for `rename` at `rename_text` /
  `rename_name` — each widens it to its stage; `parse_answer` carries the keyword `ai`, not in the f9 signature
  `(stage, text, item, now)` — f9 S4 takes it as is or passes it; `actions.touch` and `Question.expires_in_s` exist
  only for the narrow question — f9 S7 widens them to every question it owns. Revisit trigger: f9 S4's plan (the
  first to take `parse_answer` and the «Скасувати» label), then f9 S6's and S7's.
- «Скасувати» and 10 minutes under S1's «Змінити назву «…» на «…»?» — J-2 S3 does not give them (J-2:36; the f11 line
  «Нові питання (усі з … 10 хвилин)» overstates it — corrected when the owner answers proposal 1736). Until then: after «розказати Сему»
  the yes/no question has «так» / «ні» only, and any other phrase lifts it (S3 «інше → S2»). Revisit trigger: the
  proposal `tasks/proposed/1736-open-item-j2-cancel-under-rename-confirm.md` (the owner's question for the next J-2).

## Open items requiring human decision (if any)
- None.

## Critic notes (non-blocking)
- (filled by the loop)
