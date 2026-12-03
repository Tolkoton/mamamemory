# 1746 — Брак тесту (overseer): a layout test run in CI against a locally served page at 390x844 (not only on the deployed tag) that shows a tasks card with «Зроблено»/«Видалити» rows and asserts document.scrollingElement.scrollWidt

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-layout-test-run-in-ci-against-a-locally-served-page-at-390-4a17b077

## Що сталося
Overseer прийняв юніт `basics-1127|503-basics-from-1127|unit 2` (PASS, запит `20261203T152125Z-d190a0`) і знайшов брак тесту: a later CSS change that makes a card row wider than the phone again (for example removing flex-wrap from .card li). pytest and node stay green, and only the operator's deployed run would notice Де: `scripts/check_basics_1127.spec.ts`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-03T15:23:19Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «a layout test run in CI against a locally served page at 390x844 (not only on the deployed tag) that shows a tasks card with «Зроблено»/«Видалити» rows and asserts document.scrollingElement.scrollWidth <= innerWidth and that a tap on the centre of #send hits #send»: тест червоніє на тому, що описано вище (a later CSS change that makes a card row wider than the phone again (for example removing flex-wrap from .card li). pytest and node stay green, and only the operator's deployed run would notice), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
