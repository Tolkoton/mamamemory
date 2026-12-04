# 410 — Прибирання 2026-12-04 — звіт

## Що змінилось для власника

У коді нічого не змінено і нічого не видалено. Код у `src` не змінювався від учорашнього прибирання (задача 409):
`git diff --stat 74f503e HEAD -- src` нічого не показує. Нічний режим знову показав різке зростання, тож
simplifier пройшов один раз (lens `code`, scope `src`). Він дав ті самі чотири знахідки про невживаний код, що й
учора. Вони чекають вашого огляду в `.engine/simplifier/report.md`, розділ «2026-12-04T12:20:37Z — code, nightly 2026-12-04»:

- `F-46e9cda6` (`confirm`) — клас `OAuthStateMismatch` у `src/mamamemory/errors.py:12` ніхто не створює і не ловить.
  Callback лише передає рядок `"OAuthStateMismatch"` як вид запису в журнал. Це втретє (задачі 407 і 409).
- `F-00e9f8ad` (`flag_only`) — константа `TASK_ID = "t1"` у `src/mamamemory/planning/__init__.py:32` ніде не
  читається. Жоден тест її не захищає. Це вп'яте.
- `F-0c54b348` (`flag_only`; агент дав `confirm`, validator знизив: «logic with no test protecting it is flagged,
  not acted on») — константа `PLAN_YES` у `src/mamamemory/planning/__init__.py:74` ніде не читається. Sealed
  контракт `.engine/slices/plan-edit-exits.md:102` її називає, тож без вас її не прибрати. Це вдруге.
- `F-11cf4b0b` (`flag_only`) — константа `LOGIN_AGAIN` у `src/mamamemory/cases/documents.py:26`. Текст для
  web-клієнта береться з `src/mamamemory/web/documents.js`. Це вчетверте.

Порада: ті самі знахідки повертаються щоночі, а код не змінюється. Якщо на огляді скажете «так» для `TASK_ID`,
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

1. `python3 .claude/unattended/board.py extra-allowed`: «додаткові сесії Claude за сім днів: 32.48 USD (межі немає)», exit 0.
2. `python3 .claude/hooks/simplifier.py request --lens code --paths src` → `.engine/simplifier/2026-12-04-code-request.txt`.
   У запиті 75 signals: 68 complexity/nesting, 5 dead-code, 2 unused-dependency. Чотирьох сигналів `trend`, які були
   в запиті задачі 409, цього разу в запиті немає, хоча nightly про зростання повідомив. Інших відмінностей від учорашнього запиту немає.
3. Агент `simplifier` отримав цей запит як увесь свій prompt. Його відповідь — `.engine/simplifier/2026-12-04-code-answer.json`.
4. `validate`: «4 valid, 0 rejected, 1 lowered» (`PLAN_YES`: `confirm` → `flag_only`).
5. Другої думки в цьому двигуні немає, тож її пропущено, як і в задачах 404–409.
6. `route --title "code, nightly 2026-12-04"`: «4 finding(s) for the owner in .engine/simplifier/report.md; 0 auto_remove».

## Що прибрано

Нічого: знахідок `auto_remove` немає, тому немає й commit-ів із рядком `Simplifier-Finding:`. До того ж `TEST_CMD_FULL`
у `.claude/project.env` порожній. Повний набір тестів не запускав: «Готово, коли» вимагає його лише тоді, коли щось прибрано.

## Що чекає огляду власника

Чотири знахідки вище. Simplifier нічого не сказав про 68 сигналів complexity/nesting (найбільша складність — у `start`,
`src/mamamemory/planning/__init__.py:278`, complexity 34), про поле `email_verified` (`S-244418ab`) і про `tzdata` та
`uvicorn` у `pyproject.toml`.

## Демонстрація на хвилину

```bash
python3 .claude/hooks/simplifier.py nightly
sed -n '/2026-12-04T12:20:37Z/,$p' .engine/simplifier/report.md
```

## Витрати

Одна сесія агента `simplifier`: близько 37 тис. tokens, 21 с. Суму в USD скрипт не показує.

## Діапазон commit-ів

Від `923d7a3` (задача → doing) до commit-у, що переносить задачу в `done/`.

## Відкладене

Нічого.

## Рішення, які я ухвалив сам

- Simplifier запустив, хоча код від задачі 409 не змінився: так велить задача на `SIMPLIFIER CALL`.
- Другу думку пропустив: у двигуні її немає.
- Відповідь агента зберіг у `.engine/simplifier/2026-12-04-code-answer.json`, як у задачах 404–409. У полі `traceability`
  першої знахідки скоротив українську цитату в дужках. Зміст знахідок той самий.
