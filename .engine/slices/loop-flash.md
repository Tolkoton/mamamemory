# Slice loop-flash — the tool loop back on gemini-3.8-flash — planning artifact

## Goal
Цикл інструментів на сервері працює на `gemini-3.8-flash` (`low`) замість `gemini-4-hydrogen`. Власник 2026-11-22 у
розмові з агентом, на пропозицію «Перевести цикл на Flash 3.8? Моя порада — так»: «1. Так.» (і раніше, F6 S1: «беремо
флеш, якщо він кращий»). Це відповідь на картку `tasks/blocked/776-open-item-model-hydrogen-keep.md` («лишаємо Hydrogen
… чи відкочуємо на Flash?»), записана OWNER 2026-11-22 в `.engine/overseer/escalations.md`. Підстава — перша знахідка eval (F8): порівняння на корпусі, 3 прогони
(`~/sonko/done/2026-11-21-mamamemory-loop-models-compare.md`): Hydrogen 55/66, 8 обривів (`ServerError` за ~24,5 с і
`MALFORMED_RESPONSE`), p50 2,3 с, p90 24,5 с; Flash 3.8 63/66, 0 обривів, p50 1,9 с, p90 3,3 с. Вимірний сигнал: тести
Seam 1; прогін eval (`scripts/eval_run.py`) на закоміченому дереві; smoke циклу після викладки.

## Premise verified
- `gemini-3.8-flash` у Vertex `eu` приймає `thinking_level=low` і відповідає на виклики циклу з інструментами —
  прогін 2026-11-21 (`~/sonko/done/2026-11-21-mamamemory-loop-models-compare.md`, 63/66, свіжий); до 2026-11-18 цикл
  на сервері працював саме на ньому (tools-speed).
- P-RECENT-CONTEXT на Flash 3.8: під підказкою сервера (`assistant.loop_system` з MEMORY.md і останніми обмінами, без
  `ask_which`) він бере «це» / «його» з обмінів і не кличе інструмента на двозначне «видали його» (J-2 S14) — досі
  перевірено лише на Hydrogen (спроба 8, 68/69) і спростовано на Flash-Lite. Проба — та сама спроба з
  `MODEL=gemini-3.8-flash LEVEL=low` — **перевірено 2026-11-22**: `SPIKE PASSED`, 69 з 69 (23 випадки × 3), зокрема
  двозначне «видали його» (`nothing-named`, `list-then-his`) — без інструмента 6 з 6, «видали його» після картки з
  одного рядка — `tasks_delete` «Купити мило» 3 з 3, «ну не знаю» — без інструмента 3 з 3
  (`~/sonko/done/2026-11-22-mamamemory-spike-flash-recent.md`; Hydrogen у спробі 8 — 68 з 69).

## Out of scope (deliberately)
- `find_document` лишається на `gemini-4-hydrogen` — eval не має випадків пошуку документа, тож порівняння немає
  (smoke model-hydrogen на Hydrogen — `SMOKE PASSED`); trigger нижче.
- Маршрутизатор (Flash-Lite, `route` 60/84 у тому ж звіті: «видали задачу купити ліки» → `edit`) — окрема знахідка, не
  ця зміна.
- `parse_when`, `transcribe`, виклики справ — без змін.

## Seam (contract)
- `config.load_config(...).models["tools"] == ModelChoice("gemini-3.8-flash", "low")`.
- `config.DEFAULT_MODELS` — без змін (`tools` за замовчуванням Flash-Lite, `find_document` — Hydrogen `low`).
- Коментар над значенням у `load_config` називає підставу (звіт порівняння і пробу P-RECENT-CONTEXT) і відкат.
- Скрипти, що кличуть цикл, як сервер: `scripts/smoke_tools_all.py`, `smoke_match_words.py`, `smoke_show_document.py`
  (`MODEL`), `smoke_find_document.py` (`"tools"`) і типова `MODEL` у `spike_recent_turns.py` — `gemini-3.8-flash`;
  типове `ASK` у `spike_recent_turns.py` — `0` (сервер `ask_which` не оголошує, recent-turns); `find_document` у них —
  як був.
- Does NOT do: змін інших моделей, підказок, схем розбору; змін коду циклу.

## Decisions (with WHY)
- Q1: Flash 3.8, а не Hydrogen з іншим повтором. Чому: обриви Hydrogen не постійні (два прогони eval того самого
  ранку — 0 збоїв моделі, p90 3,6 і 5,8 с), але коли трапляються — `ServerError` за межею виклику (~24,5 с) і зламані
  відповіді двічі поспіль; «що в мене завтра?» — `MALFORMED_RESPONSE` 3 з 3
  (`~/sonko/done/2026-11-21-mamamemory-probe-three-loop-misses.md`), «видали задачу купити ліки» — без інструмента 3 з 3
  у базі eval; Flash обидві фрази зробив правильно і мав 0 обривів; повтор лише подвоює чекання мами. Rejected:
  лишити Hydrogen і повторювати `MALFORMED_RESPONSE` ще раз — найсильніше за: коли Hydrogen відповідає, він такий самий
  точний, а модель у попередньому доступі може виправитися; але p90 24,5 с уже за межею терпіння, а повтор його не
  зменшує.
- Q2: `find_document` не чіпати. Чому: виміряно лише цикл. Rejected: обидва на Flash разом — найсильніше за: одна модель,
  простіший відкат, та сама попередня версія Hydrogen; але пошук документа не має випадків eval, і його smoke на
  Hydrogen пройшов.
- Q3: `low`, як міряно. Відкат — одне значення назад на `gemini-4-hydrogen`.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: модель циклу** — `load_config(...).models["tools"] == ModelChoice("gemini-3.8-flash", "low")`; запит циклу
  (`AI.run_tools` з конфігом сервера, фейковий клієнт записує запит) іде на `gemini-3.8-flash` з `thinking_level` LOW —
  ловить зміну значення без зміни того, що справді летить у Vertex; `DEFAULT_MODELS["find_document"]` лишається
  `ModelChoice("gemini-4-hydrogen", "low")`, решта моделей сервера — як у `DEFAULT_MODELS`.

## Invariants (rules that hold for every input in the stated domain)
None — одне значення конфігурації; поведінку моделі перевіряє прогін eval, не код.

## Conversation delta
немає — заміна моделі, станів, намірів і питань не додає.

## Exit criterion
- `pytest` зелений: Seam 1; запечатані тести, що тримали Hydrogen у циклі, переписано через supersede: model-hydrogen
  `test_seam1_server_config_runs_the_tool_loop_on_hydrogen_low`,
  `test_seam1_the_loop_request_goes_to_hydrogen_with_thinking_level_low`; tools-speed
  `test_seam2_server_config_runs_the_tool_loop_on_flash_low`, `test_seam2_the_loop_request_carries_thinking_level_low`;
  `tests/test_tools_model.py` (не запечатаний, автора) — на `gemini-3.8-flash`.
- Прогін eval (Сонько, `docs/infra.md` «Прогін eval перед викладкою») на закоміченому дереві, проти бази Hydrogen:
  код 0 — викладка. Будь-який id під «Регресії» чи випадок `loop` під «Не оцінено» (усі прогони — збій моделі) — без
  викладки: картка на дошці з виводом прогону, відкат (Q3) — новим контрактом чи supersede, бо Seam 1 і переписані
  тести тримають Flash. Код 1 лише через `route` чи `when` під «Не оцінено» (їх моделі ця зміна не чіпає) — ще один
  прогін; знову так — викладка, з рядком у звіті. Код 2 чи 3 — виправити названу причину і прогнати знову; без
  викладки, доки не 0. Три випадки, хибні вже в базі, — не регресії.
- Викладка (Сонько): перша траса на новій ревізії, у `path` якої є крок `loop`, має `{"type": "tools", "model":
  "gemini-3.8-flash"}` у `calls` (`trace.py`); фрази циклу до викладки вже покрив прогін eval.
- Записи: рядок P-RECENT-CONTEXT у `.engine/premises/premise-log.md` — твердження без назви моделі, Flash 3.8 серед
  перевірених; коментар у `config.py` — про Flash 3.8; після викладки картка 776 — у `tasks/done/776-…/report.md` з
  відповіддю власника 2026-11-22 (дата, місце, дослівно).

## Deferred to later slices
- `find_document` на Flash — why later: немає випадків eval — revisit trigger: випадки пошуку документа в датасеті
  (F8 траси) чи обрив Hydrogen у трасах пошуку.
- Hydrogen знову для циклу — why later: обриви в попередньому доступі — revisit trigger: загальна доступність
  Hydrogen і прогін eval без обривів.

## Open items requiring human decision (if any)
- (немає)

## Critic notes (non-blocking)
- Cold-reader 2 (2026-11-22): CRITIC_REVISE — картка 776 і рішення власника не названі (Goal, OWNER-запис, закриття після викладки); нотатки N1–N5 внесено: відкат — новим контрактом, дії на коди 1/2/3, траса з кроком `loop`, рядок premise без назви моделі, `ASK=0` у спробі.
- Cold-reader 1 (2026-11-22): CRITIC_PREMISE_PROBE_REQUIRED — P-RECENT-CONTEXT на Flash 3.8 не перевірено (проба в «Premise verified»); у тому ж раунді: smoke-скрипти мали Hydrogen у коді (Seam), відкат за eval — механічний, Q1 — переривчасті збої й дві фрази, застарілі записи.
- Cold-reader 3 (2026-11-22): CRITIC_PASS. Нотатки для будівника: N1/N7 — регресія чи «Не оцінено» лише в `route` / `when`, а також одиничний збій Vertex на `loop` — ще один прогін перед відкатом; N2 — коли гілка відкату, файл результату Flash відкласти з `results/`, щоб він не став базою; N3 — трасу на новій ревізії дає фраза з walker-тегом на `mamamemory-walker`, не лише мамина; N4 — обидві фрази Q1 — за базою eval (проба йшла з `ask_which`); N5 — `find_document` на Hydrogen — також порада картки 776, прийнята власником 2026-11-19; N6 — рядок у `f6-tools.md:85` про Hydrogen — за бажанням.
