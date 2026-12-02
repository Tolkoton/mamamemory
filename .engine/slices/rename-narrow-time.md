# Slice rename-narrow-time — planning artifact

Driven by feature f11-rename (`.engine/architecture/feature/f11-rename.md`, slice S3b; depends on S2 name-by-time and
S3a rename-narrow-name, both code complete). Frame supplied by the feature artifact, ratified by the owner 2026-12-02
«1 так, 2 так, 3 так.». Acceptance: J-2#AC-61, J-2#AC-64 (journey J-2 v5, sealed; state S18).

## Goal
When Mom names an item by a time that is on three or more days of a shown week card, she is asked «Котрий день —
«Standup» о 16:00? Скажіть день.» (with «Скасувати»), and her «у середу» leads to the rename question of that day's
row; a day with no row at that time gets «У неділю о 16:00 нічого немає. Котрий день — …»; three or more rows at one
time on one day get «О 16:00 кілька. Яку саме? Скажіть назву.», and her «Standup» leads to the rename question of that
row — never to a new task. Today both cases answer «Не зрозуміла…» (`CANNOT_TEXT`, name-by-time Seam 8 / 15f).
Measured by: AC-61 and AC-64 green through the HTTP app; the smoke on the walker tag passes.

## Premise verified
- P-LOOP-RENAME by time on a week card without a day («допиши до таски на 16:00 нотатки», 16:00 on several days) —
  the loop calls `rename(at_time)` with no `day`: name-by-time spikes `week-no-day` 3/3,
  `.engine/artifacts/spikes/name-by-time-full-with-q4-2026-12-02.txt` — 2026-12-02. The same call for three rows on a
  day card — `owner-16` / `four-pm` (one row), the call does not depend on the number of rows (the model sees the
  card text, the code resolves) — same file. **Falsified for three rows on one day:** «допиши до таски на 16:00
  нотатки» under a day card with three rows at 16:00 — `rename` 1 of 3, silence 2 of 3
  (`.engine/artifacts/spikes/rename-narrow-time-day-three-rows-2026-12-02.txt`). With the sentence of Seam 1 («The
  same when several items share that time on one day of the plan: still call it with at_time, the app asks
  which.») — 3/3, and `owner-16`, `owner-16-short`, `week-no-day`, `this` stay 3/3
  (`.engine/artifacts/spikes/rename-narrow-time-day-three-rows-extra-2026-12-02.txt`) — 2026-12-02. The spike
  appended it at the end; its place in the description (Seam 1) is checked by the full eval (Exit criterion).
- The answers under the two new questions are read by code only (Q2), so no model premise.
- Everything else is S3a's (the expiry, `touch`, the page deadline, «Скасувати») and S2's (`resolve_by_time`,
  `missed`, `day_label`) — built and tested.

## Out of scope (deliberately)
- A date or a relative day as the answer («2 грудня», «післязавтра», «наступного вівторка») — only a weekday,
  «сьогодні», «завтра» (Q2); anything else under «Котрий день …?» is a new command (J-2 S18 «фраза з днем чи часом →
  S2»).
- Ordinal answers under «О <час> кілька …» for different titles («перша») — J-2 S18 gives ordinals only for equal
  titles («Першу, другу чи третю?»).
- «Скасувати» / 10 minutes under any other question (f9 S4, S6, S7).

## Seam (contract)
- **Seam 1 — the two questions** (`src/mamamemory/tools.py`, `src/mamamemory/actions.py`):
  - `rename`'s description gains, right after the name-by-time Q4 sentence (before S3a's narrow sentence and the
    cannot-do sentence, which stays last): «The same when several items share that time on one day of the plan:
    still call it with at_time, the app asks which.» (P-LOOP-RENAME above).
  - `tools._rename_by_time`: a `Choice` of three or more rows (today `NO_SUBJECT`) → `_row_items` as for two (a gone
    / cancelled event → `NO_SUBJECT`) → `actions.propose_rename(…, choice=found.kind, missed=found.missed, ask=ask)`.
  - `actions.propose_rename`, more than two items (with `choice`): rows on three or more distinct dates, or on two
    dates with three or more rows (Q6) → stage `rename_day`; all on one date → stage `rename_row`; written and asked
    by `_ask_which(session, store, proposal, zone, now, *, prefix="", again=False) -> Reply` (stage, `shown_at`, a new
    step id as S3a's asker; `chosen` stays `None`):
    - `rename_day`: `ASK_DAY = "Котрий день — «{title}» о {time}? Скажіть день."` — `{title}` the rows' title when
      all are the same, else the first row's (Q4); `{time}` the rows' `H:MM`; `missed` before it (J-2 AC-61);
    - `rename_row`: `ASK_ROW = "О {time} кілька. Яку саме? Скажіть назву."`; when all titles are equal —
      `"Першу, другу чи третю?"` for three, and for four to ten the same list form with every ordinal
      («Першу, другу, третю чи четверту?», Q7); more than ten rows at one time → `NO_SUBJECT` as today; the ordinals are spoken answers, the only button is «Скасувати»;
    - `Reply(text, Question("action", id, None, expires_in_s=600), choices=["Скасувати"])`; a re-ask — the same text,
      `rename_day` with `EXAMPLE_DAY = " Наприклад: «у середу»."`, `rename_row` without (Q5); a re-ask never ends it.
  - `NARROW` gains `rename_day`, `rename_row`: `labels()` → «Скасувати», `_expired`, `touch` as S3a; the page needs
    no change (it reads `expires_in_s`).
- **Seam 2 — the answers** (`actions.parse_which`, `_answer_narrow`):
  - `parse_which(stage: str, text: str, items: list[dict[str, Any]], now: datetime, zone: str) -> dict[str, Any]` —
    its own reader, no model and no `ai` (S3a's `parse_answer` and its f9 signature unchanged): STOP → `{"kind":
    "stop"}`; AGAIN → `{"kind": "repeat"}`; then
    - `rename_day`: `matching.normal(text.translate(matching.APOSTROPHES))` (’ ʼ ` → ' before `normal`, which keeps
      ' and turns ` into a space), without the words `{"у", "в", "на", "будь", "ласка", "мабуть", "давай",
      "то"}` is exactly a weekday form (nominative, accusative, «п'ятниця», «п'ятницю» — one apostrophe form after `APOSTROPHES`) →
      `{"kind": "weekday", "weekday": n}` (0 = Monday); «сьогодні» / «завтра» → `{"kind": "date", "date":
      <now's date in zone> / +1, "word": "Сьогодні" | "Завтра"}` (a date, not a weekday — Q3); else `{"kind":
      "other"}`;
    - `rename_row`: all titles equal and the phrase is one ordinal («першу» … «десяту», nominative too, up to the
      number of items; read through the same `APOSTROPHES` + `normal` as `rename_day`) → `{"kind": "row", "index": n}`; else the items whose `matching.normal(title)`
      equals `matching.normal(text)` — exactly one → it; two or more (they share the title, among others) →
      `{"kind": "same", "indexes": [...]}`; none exact → the items `matching.matches(text, title)` — exactly one → it;
      more than one → `repeat`; none → `{"kind": "other"}`.
  - `_answer_narrow` branches on the stage before it reads `chosen`: at `rename_day` / `rename_row` after the S3a
    expiry check — `stop` → «Добре, нічого не змінюю.»; `repeat` → `_ask_which(again=True)`; `other` → proposal
    deleted, `None`; `same` → as a day answer with those items: two →
    S2's `rows` choice («Котру: першу чи другу?» with its two buttons), three or more → `rename_row` of them (all
    equal, so «Першу, другу чи третю?»), Q8; `weekday` / `date` → the items on
    that weekday / date (an item's date is the date of its
    `start` in `zone`): none → `"{Day} о {time} нічого немає. "` + the same question (`{Day}` — «У» and the weekday in
    the accusative, as S2's `missed` text and J-2 AC-61 «У неділю», or «Сьогодні» / «Завтра»), `shown_at` now; one → chosen; two → S2's `rows` choice of the two (stage `choose`,
    `choice="rows"`); three or more → `rename_row` of them; `row` → chosen. A chosen item → S1's
    `_rename_confirm(…, now=now)`: text given — the confirm with its `day_label`; no text — S3a's narrow question.
- Dependencies (injected): `now`, `calendar.timezone()`, `store`, `calendar` — as S1–S3a.
- Does NOT do: dates other than «сьогодні» / «завтра», relative days; a model call for these answers; other
  questions' «Скасувати».

## Decisions (with WHY)
- Q1: the two questions are stages of the same `rename` proposal (as S3a) — chosen because S3a's expiry, `touch`,
  «Скасувати» and page deadline then hold with one tuple change. Rejected: a separate pending kind — a second answer
  route and a second expiry.
- Q2: the answers are read by code, in `parse_which` (a closed list of weekday words; titles by exact then
  `matching.matches`), not by S3a's `parse_answer` — chosen because P1 (no model call where code is enough), J-2
  S18 fixes what counts (a day with a row, a day without, a title of this hour, anything else new), and the f9 parse
  signature stays as S3a sealed it. Rejected: the S3a classify call — an extra call per answer; its gain (a phrase
  with a word off the list) costs only a repeat by Mom, nothing written.
- Q3: a weekday answer counts by weekday — the card window is ≤ 7 days (S2 Q1, Q7), so a weekday names one date of
  the card; «сьогодні» / «завтра» count by date — on a «На наступний тиждень» card «сьогодні» is never on it (→
  «Сьогодні о 16:00 нічого немає.») and «завтра» is on it only on a Sunday (then Monday's row); never next week's
  same weekday.
- Q4: rows of different titles on three or more days — the question names the first row's title (the confirm
  question then shows the real title, so nothing is renamed wrongly). J-2 gives one form for the daily event; mixed
  titles is a J-2 gap — AUTONOMOUS entry in escalations, item (5) of proposal 1732.
- Q5: «О <час> кілька …» re-asks without an example — J-2 S18 names examples for the other three questions only.
- Q6: two dates with three or more rows → «Котрий день …?» — J-2 1k gives the two-button «Котру: …, понеділок, чи
  …, середа?» for two days with one row each; with three rows on two days the two buttons cannot hold them. Asking
  the day, then S2's choice or «О <час> кілька …» on that day uses only J-2 texts. A J-2 gap — the same entry and
  item.
- Q7: four or more equal titles — the list form of J-2's «Першу, другу чи третю?» with every ordinal; a J-2 gap — the
  same entry and item.
- Q8: equal titles among others at one hour («Standup», «Standup», «Обід») and «Standup» said — the equal ones are
  asked as any group of that size: two → S2's «Котру: першу чи другу?» (J-2 1k), three or more → «Першу, другу чи
  третю?». Rejected: `repeat` — a question that never ends; a new «Першу чи другу?» without buttons — a second text
  for the same two rows. Logged with Q4.

## Hardest seams (test-confidence points)
- **Seam A: AC-61 end to end** — week card, Standup 16:00 Mon–Fri, Saturday: «допиши до таски на 16:00 нотатки» →
  «Котрий день — «Standup» о 16:00? Скажіть день.» with «Скасувати»; «у середу» → «Змінити назву лише цього разу
  (середа, 16:00): «Standup» на «Standup, нотатки»?»; nothing written; separately «у неділю» → «У неділю о 16:00
  нічого немає. Котрий день — «Standup» о 16:00? Скажіть день.»; «допиши до таски на 16:00» (no text) → «у
  середу» → «Що дописати до «Standup»?» (S3a's question).
- **Seam B: AC-64 end to end** — day card, three events at 16:00: «О 16:00 кілька. Яку саме? Скажіть назву.»;
  «Standup» → «Змінити назву «Standup» на «Standup, нотатки»?»; `tasks_add` never called (the loop's script has no
  second step and `google.writes == []`).
- **Seam C: equal titles** — three «Standup» at 16:00 on one day → «Першу, другу чи третю?»; «другу» → the second
  row's question.
- **Seam D: no model** — under both stages a counting fake model is never called.
- **Seam E: day forms** — «середа», «у середу», «в середу будь ласка», «у п’ятницю» (typographic apostrophe) →
  `weekday`; «завтра» → `date` (Friday's card: Saturday's date; on a «На наступний тиждень» card on a Wednesday → «Завтра о
  … нічого немає.», on a Sunday → Monday's row); «Подзвонити Вольфу завтра», «середа о п'ятій», «2 грудня» → `other`.
- **Seam F: two rows on the picked day** → S2's «Котру: «A» чи «B»?»; three rows on the picked day → «О <час>
  кілька. Яку саме? Скажіть назву.».
- **Seam H: a title among equal ones** — «Standup», «Standup», «Обід» at 16:00 on one day, «Standup» → «Котру: першу
  чи другу?»; «Standup» and «Standup review», «Standup» → the «Standup» row (exact before `matches`). «обід» → the «Обід з Ганною» row (`matches`, one row).
- **Seam J: Q6, Q7, Q4** — Monday one row and Wednesday two rows at 16:00 → «Котрий день …?»; «у середу» →
  S2's «Котру: …» choice of the two; four equal titles on one day → «Першу, другу, третю чи четверту?», «четверту»
  → the fourth row's question; mixed titles on three days → the question names the first row's title and the
  confirm after «у середу» shows Wednesday's real title.
- **Seam I: the S3a mechanism on the new stages** — for `rename_day` and `rename_row`: a phrase at 600 s after the
  last showing → new command (`None`, nothing changes), the button → `NOT_ACTUAL`; the «У неділю … нічого немає.»
  re-ask, a repeat word and 🔊 (`touch`) each restart the ten minutes (a phrase 9 minutes after them is answered);
  «Скасувати» and «стоп» → «Добре, нічого не змінюю.»; the re-ask text — `rename_day` with « Наприклад: «у
  середу».», `rename_row` without.
- **Seam G: superseded** — name-by-time Seam 8 (three or more → `CANNOT_TEXT`) and Seam 15f (`missed` lost on ≥ 3)
  tests now get the questions.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — nothing said or pressed under «Котрий день …?» or «О <час> кілька …» writes to Google before the
  confirm question's «так».
  - Domain: every phrase or «Скасувати» under `rename_day` / `rename_row`, live or expired — the narrow's own
    handling writes nothing (an expired phrase returns `None` with `google.writes == []` at that step; what the
    loop then does with it is its own confirm).
  - Source: J-2 S18 (no exit to S4); AC-61, AC-64 «нічого не змінено».
  - Broken by: a day or row answer that patches at once.
- **I4** — under a live «Котрий день …?» / «О <час> кілька …» a weekday, «сьогодні», «завтра», an ordinal or a title
  of the asked rows never reaches the loop and never becomes a new task.
  - Domain: live answers (< 600 s from the last showing) — under `rename_day`: the whole phrase, without the filler
    words of Seam 2, is exactly a weekday form, «сьогодні» or «завтра»; under `rename_row`: a title of the asked
    rows, or an ordinal up to the number of rows when all titles are equal. Every other answer is outside I4 by
    design (it is a new command, J-2 S18 «інше → S2»).
  - Source: J-2 AC-64 «нової задачі «Standup» їй не пропонують»; S18 «назва з цієї години → S3».
  - Broken by: a title answer passed to the loop (`None`); a day word classified as a new command.
- **I2** — the row chosen under «Котрий день …?» is on the named weekday, or for «сьогодні» / «завтра» on that
  date, or nothing is chosen.
  - Domain: every day answer (weekday words, «сьогодні», «завтра»), cards «На цей тиждень» and «На наступний
    тиждень», windows across a month or a year end.
  - Source: Seam 2; Q3; S2 Q7.
  - Broken by: a weekday matched by the model's date; «сьогодні» / «завтра» mapped to a weekday (next week's same
    day); the first row when the day has none.

- **I3** — the row chosen under «О <час> кілька …» is one of the asked rows, or nothing is chosen.
  - Domain: every title or ordinal answer, any card.
  - Source: Seam 2; J-2 S18 «назва з цієї години».
  - Broken by: matching against every row of the card or the calendar; an ordinal beyond the number of rows.

## Conversation delta
немає моделі розмови; два нові етапи пропозиції `rename` (питання дії з «Скасувати» і 10 хвилинами, як S3a).

## Exit criterion
- Tests `tests/test_rename_narrow_time.py` on Seams A–J and `test_I1_…`–`test_I4_…` on their Domains' edges (I2: a
  window across a month and a year end, a «На наступний тиждень» card with «сьогодні» / «завтра» on a Wednesday and
  «завтра» on a Sunday; I3: an ordinal one past the number of rows, and «десяту» with ten; I4: each stage's exact forms), J-2#AC-61, AC-64 through the HTTP app; ruff, mypy clean;
  every existing test green, except name-by-time's Seam 8 / 15f tests: `tests/test_name_by_time.py` (builder's) —
  rewritten by the builder; `tests/test_name_by_time_contract.py` (tester's, lines of Seam 8 and 15f) — through
  `testing.py request name-by-time --tester supersede --by rename-narrow-time --package <file>`.
  `tests/test_rename_narrow_name.py::test_b5…` stays green unchanged (the description still ends with S3a's
  sentence and the cannot-do one), and a new test asserts the new sentence sits directly before S3a's sentence.
- Eval: `loop` cases `rename-day-three-rows` (the spike's phrase and card, `expect.tool == "rename"`,
  `args_contain` `at_time` «16:00») and `rename-day-three-rows-ask` («допиши до таски на 16:00», the same card,
  `args_contain` `at_time` «16:00» and `ask` «append», `args_empty` `append`, `new_title`) in `evals/rename.jsonl` via `scripts/build_rename_eval.py`; the full
  `scripts/eval_run.py`: it and every `rename-*`, `rename-narrow-*`, `rename-answer-*`, `cannot-do-*`, `synonyms-*`
  case `k == runs == 3` (f11-rename.md line 29 «[тех] eval: … 3/3, без регресій інших», the frame the owner ratified
  2026-12-02 «1 так, 2 так, 3 так.») (threshold owner-ratified); the older cases `regressions == []` against
  `evals/local/results/20261202T165002Z-83eb019.json` (by `eval_run.read_base` and the rule of
  `eval_run.regressions`).
- Smoke `scripts/smoke_rename_narrow_time.py` on the walker tag (Sonko), any hour, real loop model, two branches;
  free hours 9..19, none — `NO FREE HOUR`, exit 2:
  - AC-61: three events «Перевірка дня <sha7>» at an hour free next Monday, Wednesday and Friday → «що в мене
    наступного тижня?» → «допиши до таски на <H>:00 тест» → exactly «Котрий день — «Перевірка дня <sha7>» о <H>:00?
    Скажіть день.» with `choices == ["Скасувати"]` → «у середу» → «Змінити назву (середа, <H>:00): …» → «ні»;
  - AC-64 (its free hour computed after the AC-61 events exist, so the branches never share a row): three events
    «Перевірка години <sha7> один / два / три» at an hour free tomorrow → «що в мене завтра?» →
    «допиши до таски на <H>:00 тест» → exactly «О <H>:00 кілька. Яку саме? Скажіть назву.» → «Перевірка години
    <sha7> два» → «Змінити назву (<tomorrow's weekday>, <H>:00): «…два» на «…два, тест»?» (the «На
    завтра» card gives every row its day label, name-by-time Q5) → «ні» → a fresh «що в мене завтра?» has the same items as the first card (compared as
    sets; nothing titled «…тест»; no new task);
  - clean-up of all six; `SMOKE PASSED`; output in `.engine/artifacts/smoke/rename-narrow-time-tag-<date>.txt`.

## Deferred to later slices
- Dates and relative days as answers under «Котрий день …?» («2 грудня», «післязавтра») — why later: J-2 S18 names a
  day only; what the next slice pays: `parse_which` gains a date reader, I2's domain widens, Seam E's «2 грудня» →
  `other` test flips — revisit trigger: proposal `tasks/proposed/1732-open-item-j2-past-week-card.md` item (6) (the next J-2
  decides whether a date answers «Котрий день …?»). Accepted until then: a date said there drops the question and goes
  to the loop as a new command (Seam E, J-2 S18 «фраза з днем чи часом … → S2») — changing that is a behaviour change.
- The J-2 texts of Q3 («Сьогодні / Завтра о <час> нічого немає.»), Q4 (mixed titles — the first row's title), Q6
  (three rows on two dates — the day asked first), Q7 (four or more ordinals), Q8 (equal titles among others) — built
  now as decided (escalations 2026-12-02 AUTONOMOUS), not yet journey text; what the next J-2 pays: name them in 1k /
  S18 or change them (then these tests change) — revisit trigger: proposal
  `tasks/proposed/1732-open-item-j2-past-week-card.md` item (5).

## Open items requiring human decision (if any)
- немає.

## Critic notes (non-blocking)
