# 798 — Брак тесту (overseer): A test that imports scripts/smoke_tools_all.py, smoke_match_words.py and smoke_show_document.py and asserts each TOOLS_CHOICE == load_config(_environ()).models['tools']. It also asserts that spike_rec

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-a-test-that-imports-scripts-smoke-tools-all-py-smoke-match-w-4755cd77

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261123T154308Z-4da4c7`) і знайшов брак тесту: The loop model has moved three times in a week (Flash low → Hydrogen → Flash). The next change to config.py:118 that leaves any of these hard-coded literals on the old model still passes all 1918 tests. The post-deploy smoke of that slice would then check the old model and print PASSED. This contract's cold-reader 1 caught exactly that drift by hand. Де: `tests/test_loop_flash.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-23T15:46:05Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «A test that imports scripts/smoke_tools_all.py, smoke_match_words.py and smoke_show_document.py and asserts each TOOLS_CHOICE == load_config(_environ()).models['tools']. It also asserts that spike_recent_turns.TOOLS_CHOICE with MODEL and LEVEL unset equals the same choice, and that WITH_ASK is False when ASK is unset.»: тест червоніє на тому, що описано вище (The loop model has moved three times in a week (Flash low → Hydrogen → Flash). The next change to config.py:118 that leaves any of these hard-coded literals on the old model still passes all 1918 tests. The post-deploy smoke of that slice would then check the old model and print PASSED. This contract's cold-reader 1 caught exactly that drift by hand.), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
