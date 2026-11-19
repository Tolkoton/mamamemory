# Slice loop-flash-lite — the tool loop on Flash-Lite, the document search stays on Hydrogen — planning artifact

> **Не запечатано, не будується (2026-11-19).** Проба premise P-RECENT-CONTEXT, якої вимагав cold-reader раунду 2,
> фальсифікувала його для Flash-Lite: без рівня і з `low` — 63 з 69, на двозначному «видали його» модель кличе
> `tasks_delete` з вигаданою назвою чи `case_show_material` замість тиші (J-2 S14); Hydrogen `low` — 68 з 69 без цього
> класу промахів (`~/sonko/done/2026-11-19-mamamemory-spike-flash-lite-recent.md`, `…-flash-lite-low.md`). Цикл
> лишається на Hydrogen; запис — `.engine/overseer/escalations.md`, AUTONOMOUS 2026-11-19 «loop-flash-lite».

## Goal
Цикл інструментів на сервері працює на `gemini-3.5-flash-lite` без рівня міркування замість `gemini-4-hydrogen` `low`.
Власник 2026-11-19 (розмова з Claude Code, картка 776 «Hydrogen на інструментах: лишити чи відкотити на Flash?», порада
в картці — «Flash-Lite для циклу …; пошук документа (find_document) лишається на Hydrogen»): «776. Ну, нехай буде
флешлайт.» Підстава — eval (`~/sonko/done/2026-11-19-mamamemory-eval-tools.md`, slice eval-switch): корпус 28 фраз, 3
прогони, межа виклику 15 с — Flash-Lite 66/66, p50 0,7 с, p90 0,8 с; Hydrogen 62/66, 1 обрив, p50 2,2 с. Вимірний
сигнал: тести; викладка; smoke на Flash-Lite — `SMOKE PASSED`.

## Premise verified
- Без рівня міркування запит циклу йде без `thinking_config` (`AI._tools_config`, ai.py: `thinking_level` `None` →
  `thinking_config=None`) — код;
  так ішов і прогін eval (`scripts/eval_tools.py`, `_choices` — `ModelChoice(model, None)`, той самий клас `AI`) —
  числа вище зняті саме з таким запитом.
- `gemini-3.5-flash-lite` у Vertex `eu` — на ньому вже маршрутизатор і розбір фраз на сервері (`DEFAULT_MODELS`) — код,
  викладка.
- Промах F6 S1 («додай задачу купити хліб» → `tasks_list`, Flash-Lite 6/7, коментар у `load_config` і
  `tests/test_tools_model.py`) був на ранній підказці циклу; з чинною (`assistant._with_memory`) eval дав цю фразу
  правильно 3 з 3 — журнал eval.
- P-RECENT-CONTEXT (`.engine/premises/premise-log.md`): модель циклу розв'язує «це», «його» з останніх реплік і мовчить на
  двозначному — перевірено лише на Hydrogen `low` (спроба 8: 68/69; `smoke_recent_turns.py` 12/12); eval ішов над
  порожнім сховищем, без заголовка реплік. Проба на Flash-Lite без рівня (`scripts/spike_recent_turns.py`, `RUNS=3
  ASK=0`, як спроба 8): FALSIFIED — 63 з 69 без рівня і з `low` (див. примітку вгорі).

## Out of scope (deliberately)
- `find_document` — лишається `gemini-4-hydrogen` `low` (порада в картці 776, яку власник прийняв).
- Маршрутизатор, розбір, решта моделей — без змін.
- Увімкнення інструментів мамі (картка 787) — окреме питання власнику.

## Seam (contract)
- `config.load_config(...).models["tools"] == ModelChoice("gemini-3.5-flash-lite")` (`thinking_level` `None`) — те саме,
  що `DEFAULT_MODELS["tools"]`; перевизначення в `load_config` прибрано разом із коментарем про Flash/Hydrogen, на його
  місці — рядок про eval і відкат.
- Запит циклу з конфігом сервера: `model == "gemini-3.5-flash-lite"`, `config.thinking_config is None`.
- `DEFAULT_MODELS["find_document"] == ModelChoice("gemini-4-hydrogen", "low")` — без змін.
- Скрипти, що досі ставили цикл на `ModelChoice("gemini-4-hydrogen", "low")` «as `load_config` runs the loop»
  (`smoke_tools_all.py`, `smoke_match_words.py`, `smoke_show_document.py`, `smoke_find_document.py`,
  `spike_recent_turns.py`), беруть модель циклу як `DEFAULT_MODELS["tools"]` (те саме, що `load_config`, — Seam 1).
  `smoke_tools_all.py` друкує ідентифікатор і рівень моделі циклу першим рядком і будує системну підказку, як сервер і
  eval: `assistant._with_memory` над порожнім `InMemoryStore` (не `_tools_system` без пам'яті).
- `tests/test_tools_model.py` (автора, не запечатаний) — видалено: після зміни він дублює Seam 1.
- Does NOT do: змін `ai.run_tools`, підказок, інструментів, інших моделей; скрипти — лише модель циклу і (у
  `smoke_tools_all.py`) підказка, як вище. `smoke_confirm_core.py`, `smoke_confirm_edit.py` ставлять цикл на
  `gemini-3.8-flash` `low` своїм рішенням (не «as `load_config`») — не чіпаю.

## Decisions (with WHY)
- Q1: Без рівня міркування. Чому: так виміряно (66/66, p50 0,7 с). Rejected: `low` — найсильніше за: так стояли Flash і
  Hydrogen; але Flash-Lite з `low` не міряли, а без міркування він уже без помилок на корпусі.
- Q2: Значення за замовчуванням, а не явне перевизначення в `load_config`. Чому: модель циклу сервера знову збігається
  з `DEFAULT_MODELS`, одне місце для зміни. Rejected: явний `ModelChoice("gemini-3.5-flash-lite")` у `load_config` —
  найсильніше за: видно, що це рішення сервера; але два однакові значення в двох місцях розходяться при наступній зміні.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: модель циклу** (новий файл `tests/test_loop_flash_lite.py`) — `load_config(...).models["tools"] ==
  ModelChoice("gemini-3.5-flash-lite")` і `== DEFAULT_MODELS["tools"]`; запит циклу
  (справжній `AI` з фейковим клієнтом, конфіг сервера) — `model` `gemini-3.5-flash-lite`, `thinking_config is None`;
  `find_document` — `ModelChoice("gemini-4-hydrogen", "low")`; `load_config(...).models == DEFAULT_MODELS` цілим словником
  (інші значення `DEFAULT_MODELS` тримають запечатані тести, як `tests/test_find_document.py`).

## Invariants (rules that hold for every input in the stated domain)
None — одне значення конфігурації, перевірене прикладом у Seam 1.

## Exit criterion
- `pytest` зелений: Seam 1; запечатані — зелені (supersede: model-hydrogen
  `test_seam1_server_config_runs_the_tool_loop_on_hydrogen_low`,
  `test_seam1_the_loop_request_goes_to_hydrogen_with_thinking_level_low`; tools-speed
  `test_seam2_server_config_runs_the_tool_loop_on_flash_low`, `test_seam2_the_loop_request_carries_thinking_level_low`);
  `tests/test_tools_model.py` видалено (дублює Seam 1).
- До викладки (Сонько, Vertex `eu`, з цього коду): вивід `smoke_tools_all.py` показує модель циклу
  `gemini-3.5-flash-lite` без рівня і `SMOKE PASSED`; `smoke_recent_turns.py` — 12/12 `SMOKE PASSED`;
  `smoke_find_document.py` — `SMOKE PASSED`. Будь-який рядок FAIL цих smoke суперечить базі eval (усі їхні фрази —
  у 66/66) чи пробі P-RECENT-CONTEXT: не переганяти до зеленого — назад до власника (картка 776) з виводом, викладки
  немає.
- Викладка Соньком; `smoke_access_shell.py` — `SMOKE PASSED`.
- Рішення власника з числами eval записано: `.engine/overseer/escalations.md`, «2026-11-19 — OWNER — 776 модель циклу…»
  (рамка f6 S8: «рішення — за числами eval, записується в escalations.md»).
- `premise-log.md`: P-RECENT-CONTEXT — з результатом проби і smoke на Flash-Lite; P-TOOLS-MALFORMED — позначка, що
  Hydrogen у ньому — історія (виправлення tools-retry від моделі не залежить).

## Deferred to later slices
- Перегляд моделі циклу на справжніх маминих фразах — trigger: eval-система на трасах розмов (нова функція, власник
  2026-11-19) покаже промахи інструмента, обриви чи хибні аргументи (дати, назви: eval-switch міряв лише назву
  інструмента і схему аргументів; шкоду обмежує підтвердження confirm-core).

## Open items requiring human decision (if any)
- Немає: власник 2026-11-19 «нехай буде флешлайт».

## Critic notes (non-blocking)
- Раунд 1 (cold-reader): REVISE — `smoke_tools_all.py` ставив цикл на Hydrogen сам, без `load_config`: модель циклу
  скриптів — `DEFAULT_MODELS["tools"]`, smoke друкує модель і будує підказку через `_with_memory` (O1, O3, O4).
  Нотатки: `_tools_config`, не `_thinking` (O2); запис в escalations.md (O5); хибні аргументи в тригері (O6); файл
  Seam 1 і docstring (O7); docstring `tests/test_tools_speed.py:4` — запечатаний, оновлює tester supersede.
- Раунд 2 (cold-reader): PREMISE_PROBE_REQUIRED — P-RECENT-CONTEXT перевірено лише на Hydrogen: проба на Flash-Lite
  (premise вище), `smoke_recent_turns.py` 12/12 у виході до викладки. Нотатки: smoke — до викладки (O2); жодного
  переганяння будь-якого FAIL (O3); запис OWNER уже є (O4); `models == DEFAULT_MODELS` цілим (O5); premise-log (O6);
  `smoke_find_document.py` у тому ж прогоні, confirm-скрипти не чіпаю (O7); `test_tools_model.py` видалити, docstring
  `test_model_hydrogen.py:1–2` — tester supersede (O8).
