# 776-open-item-model-hydrogen-keep — звіт

## Що змінилось для власника
Помічник відповідає на моделі Flash 3.8 замість Hydrogen, як ви сказали. «Видали їх усі» після показаного списку
питає про кожну задачу по черзі («Видалити «…» (1 з 2)?»), а «ні» нічого не видаляє.

## Що зроблено
- Відповідь власника 2026-11-22 у розмові з агентом: «1. Так.» — записано в картку (`.engine/overseer/escalations.md:778`).
- Slice loop-flash (`.engine/slices/loop-flash.md`): цикл інструментів — `gemini-3.8-flash` `low`, коміт `0f06a66`,
  аудит PASS. Прогін eval 2026-11-23 знайшов регресію «видали їх усі» (`list-then-all` 1/3) — викладку зупинено,
  картка 799.
- Slice loop-flash-all (`.engine/slices/loop-flash-all.md`): речення про «їх усі» в описі трьох інструментів, коміт
  `878acf6`, аудит PASS; 1934 pytest зелені.
- Прогін eval 2026-11-24 (`~/sonko/done/2026-11-24-mamamemory-loop-flash-all-eval.md`,
  `evals/local/results/20261124T193445Z-878acf6.json`): exit 0, регресій немає; `list-then-all`, `move-all`,
  `move-both`, `mark-all` — 3/3.
- Викладка (`~/sonko/done/2026-11-24-mamamemory-loop-flash-all-deploy.md`): ревізія `mamamemory-00068-7s8` на 100%
  трафіку; на тестовому тегу `all-878acf6` розмова «які в мене задачі?» → «видали їх усі» → «Видалити «Купити ліки»
  (1 з 2)?» → «ні» → «Видалити «Подзвонити нотаріусу» (2 з 2)?» → «ні» → «Добре, нічого не змінюю.»; траси з кроком
  `loop` — `{"type": "tools", "model": "gemini-3.8-flash", "outcome": "ok"}`; `smoke_access_shell.py` — SMOKE PASSED;
  `WALKER_TOKEN` у робочому сервісі — 0.

## Що лишилось
- `find_document` (пошук документа) лишається на Hydrogen — порада цієї картки, прийнята 2026-11-19; на Flash — коли в
  датасеті eval будуть випадки пошуку документа (Deferred у `.engine/slices/loop-flash.md`).
- «Зміни задачу купити ліки на купити вітаміни» (`corpus-loop-7`) хибна і на Hydrogen, і на Flash — не регресія,
  окремої картки немає.
