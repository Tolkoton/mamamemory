# 1705 — Брак тесту (overseer): message emits request_end on every path, the catch of a rejected fetch included, before it returns (the contract: 'кожен кінець запиту, і вдалий, і ні; до show')

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-message-emits-request-end-on-every-path-the-catch-of-a-rejec-6e513aa3

## Що сталося
Overseer прийняв юніт `-|-|unit 2` (PASS, запит `20261126T101107Z-01c702`) і знайшов брак тесту: a catch that returns NOT_SENT before request_end leaves awaiting=true. A phrase without network then stays 'processing' instead of 'offline' (J-1 S11), and every later kind is 'processing' until another request ends. Mutation run in a copy: 17 passed Де: `tests/test_e2e_seam_2_web.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-26T10:16:50Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «message emits request_end on every path, the catch of a rejected fetch included, before it returns (the contract: 'кожен кінець запиту, і вдалий, і ні; до show')»: тест червоніє на тому, що описано вище (a catch that returns NOT_SENT before request_end leaves awaiting=true. A phrase without network then stays 'processing' instead of 'offline' (J-1 S11), and every later kind is 'processing' until another request ends. Mutation run in a copy: 17 passed), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
