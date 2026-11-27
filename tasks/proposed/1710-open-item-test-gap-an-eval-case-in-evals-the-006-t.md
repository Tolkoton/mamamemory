# 1710 — Брак тесту (overseer): an eval case in evals/ (the 006 trace phrase about Charlotte and Donaueschingen, and the AC-1 phrase) expects one event with the place in its title, so the real-model behaviour is held in a corpus as

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-an-eval-case-in-evals-the-006-trace-phrase-about-charlotte-a-ddaf3f93

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261127T175253Z-6d6ddc`) і знайшов брак тесту: the owner asked for 'тест-кейс і вал' and feedback 006 says 'Корпус: —'. The prompt line is checked only by the substring 'одна зустріч', so if a later prompt edit loses the instruction and the model splits the meeting again, only the deterministic merge would catch it, and only when the starts match exactly Де: `evals/when.jsonl`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-27T17:54:20Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «an eval case in evals/ (the 006 trace phrase about Charlotte and Donaueschingen, and the AC-1 phrase) expects one event with the place in its title, so the real-model behaviour is held in a corpus as well as the stubbed unit test»: тест червоніє на тому, що описано вище (the owner asked for 'тест-кейс і вал' and feedback 006 says 'Корпус: —'. The prompt line is checked only by the substring 'одна зустріч', so if a later prompt edit loses the instruction and the model splits the meeting again, only the deterministic merge would catch it, and only when the starts match exactly), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
