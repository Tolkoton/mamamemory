# Bug 001-hour-question-loop

type: bugfix
status: fixed

## 1. Record
- Symptom: під «О котрій годині «Подзвонити в банк de7a1fb-24ef»?» (після «сьогодні») кожне «не знаю» дає те саме
  питання ще раз — без прикладу, без «Записати в список задач до …, без години?»; п'ять разів поспіль.
- Expected: відповідь без години — промах: перший — питання з прикладом «Скажіть день і годину, наприклад «у п'ятницю
  о десятій».», другий — «Записати в список задач до <день>, без години?» з «так» «ні».
- Where the expected is written: `.engine/slices/when-exits.md:60-63` (крок 3: «відповідь (`is_answer: true`) без дня
  й часу — лічильник `when_misses` … 1 — … з прикладом …; 2 і далі … (день відомий — «Записати в список задач до
  <день>, без години?»)»); `:76` (скидає лічильник лише «відповідь з днем чи годиною»); J-5 S5
  (`.engine/journeys/J-5-dodaty-podiiu-chy-zadachu.md:31`: «удруге без часу … «Записати в список задач до <день>, без
  години?»»).
- Actual: «не знаю» після відомого дня вважається відповіддю з днем: лічильник скинуто, те саме «О котрій годині …?».
- Where it was seen: смоук `scripts/smoke_redraw_all.py` на тегу `redraw-de7a1fb` (ревізія `mamamemory-walker-00020`,
  код `de7a1fb`; when-exits — той самий, що на робочому `mamamemory-00071`), 2026-11-29 22:45 UTC, розмова
  `59aa9b080d85426a9a1a3ac70b79ffcc` (`~/sonko/done/2026-11-29-mamamemory-redraw-all-smoke-again.md`). Знайшов агент.

## 2. Reproduction

### Attempt 1
- Command: справжній `parse_when` (flash-lite, як викладено) на підказці `_when_all_prompt("не знаю", …)` для задачі з
  відомим днем 2026-11-29 (скрипт `/tmp/claude-1001/repro_hour.py`):
  `GCP_PROJECT=pocket-lawyer-431614 uv run python /tmp/claude-1001/repro_hour.py`
- Output:
  ```
  {"is_answer": true, "day": "2026-11-29", "start_local": null, "end_local": null, "from_now": false, "others": []}
  {"is_answer": true, "day": "2026-11-29", "start_local": null, "end_local": null, "from_now": false, "others": []}
  {"is_answer": true, "day": "2026-11-29", "start_local": null, "end_local": null, "from_now": false, "others": []}
  ```
  Модель повертає вже відомий день як відповідь (підказка каже їй «День уже відомий: 2026-11-29.»), і `try_answer_when`
  бере це за відповідь з днем: `_answered_when` скидає `when_misses`, `_advance` питає годину знову.
- Result: reproduced

### Attempt 2
- What is different from attempt 1: через `assistant.handle_message` (світ тестів when-exits), фейк `parse_when` дає те,
  що модель у спробі 1.
- Command: `uv run pytest -q -p no:cacheprovider tests/test_bug_001_hour_question_loop.py`
- Output: `AssertionError: Reply(text='О котрій годині «Подзвонити нотаріусу»?', … choices=['Скасувати'] …)` — замість
  питання з прикладом.
- Result: reproduced

### Attempt 3
- What is different from attempts 1 and 2: не потрібна — відтворено.
- Command: —
- Output: —
- Result: —

## 3. Failing test
- Test: `tests/test_bug_001_hour_question_loop.py::test_i_dont_know_under_the_hour_question_gives_the_example_then_the_offer_with_the_day`
  — через `handle_message`, як фразу мами.
- Command that runs it: `uv run pytest -q -p no:cacheprovider tests/test_bug_001_hour_question_loop.py`
- It fails with: `AssertionError: Reply(text='О котрій годині «Подзвонити нотаріусу»?'` — те саме питання, без прикладу.
- Tests written first to pin the present behaviour around the code: none.

## 4. Cause
- Where it showed: `src/mamamemory/planning/__init__.py:465-468` — `try_answer_when`: `updated` не порожній, тож
  `_answered_when` і `_advance` замість `_missed_when`.
- Why it happened: `_when_updates` / `_when_task` рахують задачу «оновленою», щойно у відповіді є день, навіть коли це
  той самий день, що вже в задачі; модель же на «не знаю» повертає відомий день (підказка його називає). Відповідь, що
  не додає ні нового дня, ні години, — не відповідь з днем, а промах, як пише контракт.
- Same places: `grep -n "_when_task(\|_when_updates(\|_when_row(\|День уже відомий" src/mamamemory/planning/__init__.py`
  і `grep -n "_when_prompt(" -r src` — той самий розбір з відомим днем ще в `actions._parse` (`src/mamamemory/actions.py:480-494`,
  J-2 «перенеси лікаря»: «О котрій годині перенести «Лікар»?»): день без години, рівний уже відомому `new_day`, дає
  те саме питання знову (`_with_when` → `_save_edit` з `repeats: 0`). Виправлено тут, свій тест
  `tests/test_bug_001_hour_question_loop.py::test_neighbour_i_dont_know_under_what_hour_to_move_an_event_does_not_ask_it_again`
  (падає: те саме «О котрій годині перенести «Лікар»?»); вихід — уже наявний шлях «не відповідь» цієї правки (фраза
  йде далі, `test_seam3_not_an_answer_goes_to_the_loop`). Інших місць немає.

## 5. Fix
- What changed: `planning/__init__.py` `try_answer_when` — оновлення, що лишає задачу такою самою (той самий день, без
  години), відкинуто до перевірки «нічого не оновлено», тож це промах; `actions.py` `_answer_edit`, крок «на коли?» (`stage == "when"`) — день без години, рівний
  відомому `new_day`, — не відповідь, вихід правки, як `None` від `_parse` (сам `_parse` без змін: його шлях «ні …» під
  «Перенести …?» поводиться, як був).
- Nothing else: no tidying on the way, no renaming, no new helper for later.

The budget below is the ready small budget of a bug fix. The 40 is a signal, not a ceiling —
going over any line calls the simplifier; when it does not find the excess justified, this
stops being a bug fix and becomes a slice through `/plan-slice`. The numbers are not edited.

## Complexity budget
base_commit: 997341804760ee98e27f35f6da8cdc61668c252a
max_new_files: 0
max_net_new_lines: 40
max_new_public_symbols: 0
max_new_abstractions: 0
max_new_dependencies: 0
justification: none

## 6. Proof

```
$ python3 .claude/hooks/bugfix.py prove --record .engine/bugs/001-hour-question-loop.md --test tests/test_bug_001_hour_question_loop.py --cmd "uv run pytest -q -p no:cacheprovider tests/test_bug_001_hour_question_loop.py" --expect "О котрій годині"
PROVED: tests/test_bug_001_hour_question_loop.py fails on 9973418 and passes on the working tree; the failure shows «О котрій годині»
  command: uv run pytest -q -p no:cacheprovider tests/test_bug_001_hour_question_loop.py
  before the fix: exit 1
  with the fix: exit 0
```

## 7. Gate and overseer
- Gate: `uv run pytest -q` — 2206 passed; `ruff check`, `mypy src tests` — чисті; `complexity_budget.py check` — within budget (+4 рядки коду, 0 нових файлів і назв).
- Overseer:
- The regression test stays in the suite: `tests/test_bug_001_hour_question_loop.py` (обидва тести)

## 8. Lesson
- Answer: a test was missing — тести when-exits давали `parse_when` на «не знаю» «без дня й години», а справжня модель
  при відомому дні (підказка його називає) повертає той самий день; відповідь фейка мала б братися зі справжнього
  прогону.
- Queued: #8330cadc added
