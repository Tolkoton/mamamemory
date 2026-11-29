# 1711 — Брак тесту (overseer): trace-005-garbled in evals/plan-answer.jsonl gets a judged expect, for example {kind: unclear}, or an expect form that accepts unclear or an edit of t1 that leaves t1 still scheduled

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-trace-005-garbled-in-evals-plan-answer-jsonl-gets-a-judged-e-68ae0000

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261129T060943Z-8400fd`) і знайшов брак тесту: A parse_edit that reads the garbled trace phrase as 'remove' or 'add', so mama's meeting disappears or a junk task is added, passes the eval today: the case has expect None and is never judged, although the contract asks that every run of every trace phrase be right Де: `evals/plan-answer.jsonl`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-29T06:11:22Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «trace-005-garbled in evals/plan-answer.jsonl gets a judged expect, for example {kind: unclear}, or an expect form that accepts unclear or an edit of t1 that leaves t1 still scheduled»: тест червоніє на тому, що описано вище (A parse_edit that reads the garbled trace phrase as 'remove' or 'add', so mama's meeting disappears or a junk task is added, passes the eval today: the case has expect None and is never judged, although the contract asks that every run of every trace phrase be right), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
