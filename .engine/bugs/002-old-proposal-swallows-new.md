# Bug 002-old-proposal-swallows-new

type: bugfix
status: fixed
<!-- status: recorded → reproduced → fixed; or parked (not reproduced in three attempts);
     or question for the owner (the expected behaviour is written nowhere); or became a slice.
     This file is the contract of the fix and its report at once: the overseer audits against it.
     Sections 1–4 are written before the fix exists. -->

## 1. Record
- Symptom: нова фраза «додай …» (список справ власника) дописалась до давньої пропозиції з 20 листопада
  («Республіка закупок», t0 2026-11-20, horizon_end 2026-11-27): нові задачі з `from_add`, той самий `plan_id`; після
  «так» стара задача теж пішла б у Google.
- Expected: пропозиція чи питання «Коли…?», без відповіді 10 хвилин, знято; наступна справа — нова пропозиція, не
  дописується до старої.
- Where the expected is written: `.engine/journeys/J-5-dodaty-podiiu-chy-zadachu.md` S3 «мовчить 10 хвилин … → S1
  (пропозиція …)», S5 «мовчить 10 хвилин → S1 (питання сіріє, нічого не записано)», S6 «наступна справа — нова
  пропозиція, не дописується до старої» (запечатано).
- Actual: `planning.start` вважає показану (`shown`) чернетку покинутою лише після «ні» чи переходу до іншого
  (`declined_at` / `passed_at`), а «питаю» — лише через 24 години (`STALE_AFTER`); давня пропозиція поглинає нову.
- Where it was seen: робоча ревізія `mamamemory-00074-gxs`, 2026-12-02 12:00:43 UTC, акаунт власника; скриншот
  власника 2026-12-02 13:01; траса `turn` (кроки `loop` → `tasks_add`, далі `short` → `when`).

## 2. Reproduction
Three attempts, each a different way. Reproduced — stop at that attempt. Not reproduced after
the third — the status becomes `parked`, nothing below is filled in and no code is changed.

### Attempt 1
- Command: `uv run pytest -q --no-header -p no:cacheprovider tests/test_bug_002_old_proposal.py`
- Output: `E       AssertionError: assert 'c0626c2ce137488ca57d0bf9298648cf' != 'c0626c2ce137488ca57d0bf9298648cf'` (показана
  пропозиція) і те саме для питання «Коли…?»; `2 failed, 1 passed` — нова справа через 11 хвилин дописалась до старої
  чернетки (той самий `plan_id`); у межах 10 хвилин — дописується, як і має (passed).
- Result: reproduced (також траса робочої ревізії 2026-12-02 12:00:43 UTC — розділ 1)

### Attempt 2
- What is different from attempt 1:
- Command:
- Output:
- Result:

### Attempt 3
- What is different from attempts 1 and 2:
- Command:
- Output:
- Result:

## 3. Failing test
- Test: `tests/test_bug_002_old_proposal.py::test_a_matter_said_after_ten_silent_minutes_starts_a_new_proposal`
  (параметри `shown-proposal`, `when-question`) — рівень `planning.start` («додай …»), де мама й бачить ваду
- Command that runs it: `uv run pytest -q -p no:cacheprovider tests/test_bug_002_old_proposal.py`
- It fails with: `AssertionError: assert '<plan_id>' != '<plan_id>'` — та сама чернетка
- Tests written first to pin the present behaviour around the code: `test_a_matter_said_within_the_ten_minutes_is_added_to_the_same_proposal`
  (у межах 10 хвилин — та сама пропозиція; проходить і до, і після)

## 4. Cause
Written before the fix.
- Where it showed: `src/mamamemory/planning/__init__.py` `start`, гілка «дописати до незаписаної чернетки»
  (`_with_tasks(current, tasks_of(current) + added)`).
- Why it happened: умова `abandoned` не має ліку 10 хвилин журні J-5: показана пропозиція без «ні» не старіє ніколи,
  «питаю» — лише через добу (`_stale`, `STALE_AFTER = 24h`, з часів stuck-question, до J-5 v1).
- Same places: `grep -n "_stale\|STALE_AFTER\|_too_old_to_answer" src/mamamemory/planning/__init__.py` —
  `_too_old_to_answer` (відповідь на «Коли…?» старшого за добу питання) — той самий лік доби, але там відповідь на
  питання, яке ще висить на екрані; 10 хвилин для відповіді — f9 S7 (question-expiry), не цей запис.

## 5. Fix
- What changed: `src/mamamemory/planning/__init__.py` — у `start` умова `abandoned` дістає: чернетка «додай» (`mode:
  add`) у стані «питаю» чи «показано», без відповіді понад 10 хвилин (`_silent`, `_SILENT_FOR`), — покинута, тож
  нова справа починає нову чернетку (J-5 S3, S5, S6). Тиждень (`mode: week`) — без змін: його 24 години — запечатаний
  stuck-question (`tests/test_stuck_question.py::test_seam2_start_before_24h_appends_as_f2`).
- Nothing else: no tidying on the way, no renaming, no new helper for later.

The budget below is the ready small budget of a bug fix. The 40 is a signal, not a ceiling —
going over any line calls the simplifier; when it does not find the excess justified, this
stops being a bug fix and becomes a slice through `/plan-slice`. The numbers are not edited.

## Complexity budget
base_commit: 5fed4488e1587cf2d4ab16552dc4273972d5a972
max_new_files: 0
max_net_new_lines: 40
max_new_public_symbols: 0
max_new_abstractions: 0
max_new_dependencies: 0
justification: none

## 6. Proof
The command and the whole output of `python3 .claude/hooks/bugfix.py prove …`, pasted. `REFUSED` is not a proof.

```
PROVED: tests/test_bug_002_old_proposal.py fails on 5fed448 and passes on the working tree; the failure shows «AssertionError: assert»
  command: uv run pytest -q -p no:cacheprovider tests/test_bug_002_old_proposal.py
  the fix: .engine/PROGRESS.md, .engine/architecture/feature/f11-rename.md, .engine/artifacts/spikes/name-by-time-full-with-extra-2026-12-02.txt, .engine/artifacts/spikes/name-by-time-full-with-extra2-2026-12-02.txt, .engine/artifacts/spikes/name-by-time-two-days-2026-12-02.txt, .engine/artifacts/spikes/name-by-time-week-2026-12-02.txt, .engine/bugs/002-old-proposal-swallows-new.md, .engine/overseer/escalations.md, .engine/slices/name-by-time.md, poc/spike_rename.py, src/mamamemory/planning/__init__.py
  before the fix: exit 1
  with the fix: exit 0
```

## 7. Gate and overseer
- Gate: 2375 pytest passed, ruff і mypy чисті (до правки — 2371 + 4 нові тести)
- Overseer: BLOCK #4 (request 20261202T140451Z-b101ef, `type: ignore` у тесті) → виправлено типом `Callable[[], dict[str, Any]]`; PASS (request 20261202T140910Z-e45a53), прогалина: тест з виправленням через 9 хв (asked_at ≠ t0) — пропозиція `tasks/proposed/1729-…`
- The regression test stays in the suite: `tests/test_bug_002_old_proposal.py::test_a_matter_said_after_ten_silent_minutes_starts_a_new_proposal`

## 8. Lesson
Why was this not caught earlier — one of: a test was missing | the contract was wrong | a rule was missing | external.
- Answer: a test was missing — J-5 v1 приніс «мовчить 10 хвилин → S1», а «додай» тримав лише 24 години stuck-question; тесту «давня пропозиція не поглинає нову справу» не було.
- Queued: #8426b06a added
