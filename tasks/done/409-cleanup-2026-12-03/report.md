# 409 — Прибирання 2026-12-03 — звіт

## Що змінилось для власника

У коді нічого не змінено і нічого не видалено. Нічний режим показав різке зростання, тож simplifier пройшов
один раз (lens `code`, scope `src`). Він дав чотири знахідки, усі про невживаний код. Вони чекають вашого огляду
в `.engine/simplifier/report.md`, розділ «2026-12-03T15:57:07Z — code, nightly 2026-12-03»:

- `F-6e7ab74e` (`confirm`) — константа `PLAN_YES` у `src/mamamemory/planning/__init__.py:74` більше ніде не
  читається: слова згоди тепер задають `YES_WORDS` / `YES_CORE` (рядки 90–91). Знайдено вперше. Але sealed
  контракт `.engine/slices/plan-edit-exits.md:102` називає `PLAN_YES`, тож без вас її не прибрати.
- `F-9e73c56a` (`confirm`) — клас `OAuthStateMismatch` у `src/mamamemory/errors.py:12` ніхто не створює і не ловить;
  callback у `src/mamamemory/http/app.py:973-974` лише передає рядок `"OAuthStateMismatch"` як вид запису в журнал.
  Це вдруге (задача 407, там `F-3141290d`).
- `F-a9892b0a` (`flag_only`) — константа `TASK_ID = "t1"` у `src/mamamemory/planning/__init__.py:32`. Це вчетверте
  (задачі 404, 405, 407). Жоден тест її не захищає, тому лише `flag_only`.
- `F-37222528` (`flag_only`) — константа `LOGIN_AGAIN` у `src/mamamemory/cases/documents.py:26`. Web-клієнт бере
  текст із власної константи (`src/mamamemory/web/documents.js:6`), але sealed контракт
  `.engine/slices/show-document.md:40` називає цю константу. Це втретє (задачі 405, 407).

Порада: три з чотирьох знахідок повертаються щоночі. Якщо на огляді скажете «так» для `TASK_ID`,
`OAuthStateMismatch` і `PLAN_YES` (останню — разом зі зміною рядка в контракті), наступне прибирання перестане
їх повторювати.

## Вивід нічного режиму

`python3 .claude/hooks/simplifier.py nightly` (exit 0):

```
79 signal(s) in .claude/state/simplifier/signals-full.json
SIMPLIFIER CALL: lines grew from 9577 (median of the last 5 runs) to 12192; functions grew from 621 (median of the last 5 runs) to 760; complexity grew from 37 (median of the last 5 runs) to 62; nesting grew from 3 (median of the last 5 runs) to 6
Reversal rate: 0 of the last 0 removals came back (0.0 %; the corridor is 5-20 %) — too few removals to judge (0 of the 10 needed)
```

## Прохід simplifier-а

1. `python3 .claude/unattended/board.py extra-allowed`: «додаткові сесії Claude за сім днів: 17.13 USD (межі немає)», exit 0.
2. `python3 .claude/hooks/simplifier.py request --lens code --paths src` → `.engine/simplifier/2026-12-03-code-request.txt`.
   У запиті 79 signals: 68 complexity/nesting, 5 dead-code, 2 unused-dependency, 4 trend.
3. Агент `simplifier` отримав цей запит як увесь свій prompt. Відповідь — `.engine/simplifier/2026-12-03-code-answer.json`:
   дві `confirm`, дві `flag_only`, жодної `auto_remove`.
4. `validate`: «4 valid, 0 rejected, 0 lowered».
5. Другої думки в цьому двигуні немає (ні налаштування, ні кроку в `.claude/hooks/simplifier.py` і
   `.claude/references/simplifier.md`), тож її пропущено, як і в задачах 404–407.
6. `route --title "code, nightly 2026-12-03"`: «4 finding(s) for the owner in .engine/simplifier/report.md; 0 auto_remove».

## Що прибрано

Нічого, тому commit-ів із `Simplifier-Finding:` немає: знахідок `auto_remove` не було. До того ж у
`.claude/project.env` порожній `TEST_CMD_FULL`, тож третю умову прибирання («після прибирання повний набір тестів
зелений») не було б чим перевірити. Повний набір тестів не запускав — «Готово, коли» вимагає його лише тоді,
коли щось прибрано.

## Що чекає огляду власника

Чотири знахідки вище. Simplifier нічого не сказав про 68 сигналів complexity/nesting (найскладніші — `start` у
`src/mamamemory/planning/__init__.py:278`, complexity 34, і `handle_message` у `src/mamamemory/assistant.py:75`,
complexity 31), про поле `email_verified` (сигнал `S-244418ab`; знахідка `F-85c1d340` із задачі 407 уже чекає вас)
і про `tzdata` та `uvicorn` у `pyproject.toml`. Ріст від задачі 407: рядків 9577 → 12192, функцій 621 → 760.

## Демонстрація на хвилину

```bash
python3 .claude/hooks/simplifier.py nightly
sed -n '/2026-12-03T15:57:07Z/,$p' .engine/simplifier/report.md
```

## Витрати

Одна сесія агента `simplifier`: близько 35 тис. tokens, 28 с. Суми в USD скрипт не показує.

## Діапазон commit-ів

Від `74f503e` (задача → doing) до commit-у, що переносить задачу в `done/`.

## Відкладене

Нічого.

## Рішення, які я ухвалив сам

- Другу думку пропустив, бо в двигуні її немає (крок 5).
- Відповідь агента зберіг у `.engine/simplifier/2026-12-03-code-answer.json`, як у задачах 404–407; у двох
  полях `detail` скоротив дужки з цитатами (перелік слів «так», «да»… і лапки навколо «failed») — зміст знахідок той самий.
- Зауваження про sealed контракт для `PLAN_YES` (`.engine/slices/plan-edit-exits.md:102`) — моє, не агента: агент
  послався лише на `.engine/slices/plan-edit-more.md`.
