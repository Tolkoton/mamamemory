# 1727 — Брак тесту (overseer): Seam 9 should cover every verb form the contract lists. «ні, дописати Z» and «ні, додай до назви Z» should each give a new question with Z appended, and «ні, зміни назву на Y» a new question with Y. «

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-seam-9-should-cover-every-verb-form-the-contract-lists-z-and-94d8ecb8

## Що сталося
Overseer прийняв юніт `rename-core|-|unit 1` (PASS, запит `20261202T101339Z-32f7be`) і знайшов брак тесту: Today's tests try only «ні, допиши» and «ні, перейменуй на». If «дописати», «додай до назви» or «зміни назву на» were dropped from NO_APPEND or NO_RENAME, the correction would go to the loop, where the spike lost it 2 times out of 3, and every test would still pass. The same holds if NO_RENAME were widened to «зміни на», which J-2 5a says is a move. Де: `tests/test_rename_core.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-02T10:16:31Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «Seam 9 should cover every verb form the contract lists. «ні, дописати Z» and «ні, додай до назви Z» should each give a new question with Z appended, and «ні, зміни назву на Y» a new question with Y. «ні, зміни на Y» should return None and drop the proposal.»: тест червоніє на тому, що описано вище (Today's tests try only «ні, допиши» and «ні, перейменуй на». If «дописати», «додай до назви» or «зміни назву на» were dropped from NO_APPEND or NO_RENAME, the correction would go to the loop, where the spike lost it 2 times out of 3, and every test would still pass. The same holds if NO_RENAME were widened to «зміни на», which J-2 5a says is a move.), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника

## Стан 2026-12-02

Зроблено будівником до коміту rename-core: `tests/test_rename_core.py` (45 тестів). Пропозицію можна прибрати.
