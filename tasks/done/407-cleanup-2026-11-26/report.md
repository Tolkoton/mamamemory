# 407 — Прибирання 2026-11-26 — звіт

## Що змінилось для власника

У коді нічого не змінено і нічого не видалено. Нічний режим знову показав різке зростання, тож simplifier
пройшов один раз (lens `code`, scope `src`). Він дав чотири знахідки, усі про невживаний код. Вони чекають
вашого огляду в `.engine/simplifier/report.md`, розділ «2026-11-26T16:59:49Z — code, nightly 2026-11-26»:

- `F-3141290d` (`confirm`) — клас `OAuthStateMismatch` у `src/mamamemory/errors.py:12` ніхто не створює і не ловить.
  Callback у `src/mamamemory/http/app.py:720` лише передає рядок `"OAuthStateMismatch"` як вид запису в журнал.
  Знайдено вперше.
- `F-a9892b0a` (`flag_only`) — константа `TASK_ID = "t1"` у `src/mamamemory/planning/__init__.py:32`. Це втретє
  (задачі 404 і 405). Validator знизив `confirm -> flag_only`, бо жоден тест її не захищає.
- `F-66f6d33f` (`flag_only`) — константа `LOGIN_AGAIN` у `src/mamamemory/cases/documents.py:26`. Текст «увійдіть
  знову» web-клієнт бере з власної константи (`src/mamamemory/web/documents.js:6`, ужито в рядку 83). Але sealed
  контракт `.engine/slices/show-document.md:40` називає цю константу, тож без вас її не прибрати. Це вдруге (задача 405).
- `F-85c1d340` (`flag_only`) — поле `Claims.email_verified` у `src/mamamemory/integrations/google_auth.py:37`.
  Його заповнюють, але ніхто не читає, відколи ви 2026-11-06 зняли перевірку email_verified. Його будують багато
  тестів, reversal risk — medium.

## Вивід нічного режиму

`python3 .claude/hooks/simplifier.py nightly` (exit 0):

```
50 signal(s) in .claude/state/simplifier/signals-full.json
SIMPLIFIER CALL: files grew from 23 (median of the last 5 runs) to 35; lines grew from 4956 (median of the last 5 runs) to 9577; functions grew from 312 (median of the last 5 runs) to 621; complexity grew from 18 (median of the last 5 runs) to 37
Reversal rate: 0 of the last 0 removals came back (0.0 %; the corridor is 5-20 %) — too few removals to judge (0 of the 10 needed)
```

## Прохід simplifier-а

1. `python3 .claude/unattended/board.py extra-allowed`: «додаткові сесії Claude за сім днів: 0.00 USD (межі немає)», exit 0.
2. `python3 .claude/hooks/simplifier.py request --lens code --paths src` → `.engine/simplifier/2026-11-26-code-request.txt`.
   У запиті 50 signals: 40 complexity/nesting, 4 dead-code, 2 unused-dependency і 4 trend.
3. Агент `simplifier` отримав цей запит як увесь свій prompt. Його відповідь — `.engine/simplifier/2026-11-26-code-answer.json`.
   Чотири знахідки: дві `confirm`, дві `flag_only`.
4. `validate`: «4 valid, 0 rejected, 1 lowered». Знижено `TASK_ID`: `confirm -> flag_only` («logic with no test
   protecting it is flagged, not acted on»).
5. Другої думки в цьому двигуні немає: у `.claude/hooks/simplifier.py`, `.claude/references/` і `.claude/project.env`
   немає ні налаштування, ні кроку для неї. Я її пропустив, як і в задачах 404 і 405.
6. `route --title "code, nightly 2026-11-26"`: «4 finding(s) for the owner in .engine/simplifier/report.md; 0 auto_remove».

## Що прибрано

Нічого, тому й commit-ів із `Simplifier-Finding:` немає. Знахідок `auto_remove` не було. Окрім того, у
`.claude/project.env` порожній `TEST_CMD_FULL`, тож третю умову прибирання («після прибирання повний набір
тестів зелений») сьогодні й не було б чим перевірити. Повний набір тестів я не запускав, бо «Готово, коли» вимагає
його лише тоді, коли щось прибрано.

## Що чекає огляду власника

Чотири знахідки вище, у `.engine/simplifier/report.md`. Simplifier нічого не сказав про 40 сигналів
complexity/nesting (найскладніша — `handle_message` у `src/mamamemory/assistant.py:75`, complexity 33) і про
`tzdata` та `uvicorn` у `pyproject.toml`. Ріст від задачі 405 знову великий: функцій 444 → 621, рядків 7096 → 9577.

## Демонстрація на хвилину

```bash
python3 .claude/hooks/simplifier.py nightly
sed -n '/2026-11-26T16:59:49Z/,$p' .engine/simplifier/report.md
```

## Витрати

Одна сесія агента `simplifier`: близько 31 тис. tokens, 31 с. Суми в USD скрипт не показує.

## Діапазон commit-ів

Від `b68857d` (задача → doing) до commit-у, що переносить задачу в `done/`.

## Відкладене

- У робочому дереві лежать три незакомічені `.engine/e2e/<commit>/results.json`, які робив не я (їх уже помітила
  задача 406). Я їх не чіпав і не комітив.

## Рішення, які я ухвалив сам

- Другу думку пропустив, бо в двигуні її немає (крок 5).
- Відповідь агента зберіг дослівно в `.engine/simplifier/2026-11-26-code-answer.json`, як і в задачах 404 і 405.
