# 1750 — Брак тесту (overseer): test_I1: plain «так» with reply_to=None while the conversation's plan is live and fresh → Google unchanged and the plan is dropped

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-test-i1-plain-with-reply-to-none-while-the-conversation-s-pl-e776142e

## Що сталося
Overseer прийняв юніт `model-leads|504-model-leads-in-product|unit 1` (PASS, запит `20261204T205954Z-27bae6`) і знайшов брак тесту: I1's domain includes every reply_to, but every 'так' in today's tests carries the plan's reply_to. A turn that treats any plan_yes text as an answer to the conversation's live plan, ignoring reply_to, passes all tests Де: `tests/test_model_leads.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-04T21:03:14Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «test_I1: plain «так» with reply_to=None while the conversation's plan is live and fresh → Google unchanged and the plan is dropped»: тест червоніє на тому, що описано вище (I1's domain includes every reply_to, but every 'так' in today's tests carries the plan's reply_to. A turn that treats any plan_yes text as an answer to the conversation's live plan, ignoring reply_to, passes all tests), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника

## Закрито

Тест додано в тій самій задачі 504, коміт fd93e64 (`tests/test_model_leads.py`): прогалину закрито до того, як пропозицію прочитав власник.
