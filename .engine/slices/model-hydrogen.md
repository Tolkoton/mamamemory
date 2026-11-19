# Slice model-hydrogen — the tool loop and the document search on gemini-4-hydrogen; «моє» in the search — planning artifact

## Goal
Цикл інструментів і пошук документа за змістом працюють на `gemini-4-hydrogen` замість `gemini-3.8-flash`. Власник
2026-11-18: «Давай поміняємо його на Hydrogen, попробуємо. Він мав би бути такий самий по ціні, але кращий.»
Порівняння (`~/sonko/done/2026-11-18-mamamemory-hydrogen-compare-2.md`): та сама точність (13/13, 4/4, 4/4), швидше
в 2–4 рази (1,5–3,1 с проти 2,3–9,3 с на виклик). Вимірний сигнал: тести; smoke на Hydrogen — усі `SMOKE PASSED`
(з виправленим промптом пошуку документа: «моє резюме» → резюме); прохід власника.

## Premise verified
- `gemini-4-hydrogen` є у Vertex `eu` (попередній доступ), приймає `thinking_level=low`
  (`~/sonko/done/2026-11-18-mamamemory-hydrogen-probe.md`); у `europe-west3` його немає — сервер кличе `eu`
  (`VERTEX_LOCATION=eu`) — конфіг.
- Ціна — у метаданих API немає; власник: «такий самий по ціні» — `unverified` (білінг); не поріг.

## Out of scope (deliberately)
- Розпізнавання голосу (`transcribe`), `classify_case`, `describe_case`, `choose_material` — не міряні на Hydrogen;
  лишаються на `gemini-3.8-flash` — trigger нижче.
- Flash-Lite-виклики — без змін.

## Seam (contract)
- `config.load_config`: `models["tools"] = ModelChoice("gemini-4-hydrogen", "low")`.
- `config.DEFAULT_MODELS["find_document"] = ModelChoice("gemini-4-hydrogen", "low")`.
- `DEFAULT_MODELS["tools"]` (Flash-Lite за замовчуванням) і решта — як були.
- Промпт `find_document` (`documents._pick`): замість «Мама просить…» — «людина, що користується застосунком»; вибір
  «за видом і змістом»; правило: усі файли покажчика — її, «моє» / «мій» не означає, що в документі стоїть її ім'я, не
  відкидати документ через ім'я в ньому. (Обидві моделі відкидали «моє резюме», бо в резюме ім'я власника, а prompt
  казав «мама»: compare-2 §3.1, §3.2.)
- Smoke-скрипти (`smoke_tools_all.py`, `smoke_match_words.py`, `smoke_find_document.py`) беруть модель циклу з
  `load_config`-значення (`gemini-4-hydrogen`, `low`), а `find_document` — з `DEFAULT_MODELS`, як сервер.
- Does NOT do: змін інших моделей.

## Decisions (with WHY)
- Q1: Лише цикл і пошук документа. Чому: саме їх виміряно на Hydrogen. Rejected: усі виклики 3.8 Flash одразу —
  найсильніше за: слово власника «поміняємо»; але розпізнавання голосу (нещодавня поломка через роздуми) не міряне.
- Q2: `low`, як у Flash. Чому: виміряно з `low`.
- Q3: «моє» — правило в prompt, а не власник у покажчику. Чому: застосунок не знає, хто людина (ім'я); файли акаунта —
  її за визначенням. Rejected: вид документа окремим полем у рядку покажчика — найсильніше за: менше залежить від
  формулювання; але не знімає відкидання через чуже ім'я. Rejected: ім'я акаунта в prompt — найсильніше за: модель
  зіставить «Мирон» з резюме; але в мами ім'я з Google не збігатиметься з іменами в її документах.
- Q4: Відкат — два значення конфігу (Hydrogen у попередньому доступі може зникнути чи змінити ціну).

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 2: prompt «моє»** — фейк `find_document` записує prompt: у ньому правило «моє» / «мій» і «не відкидай
  документ через ім'я», і немає «Мама просить».
- **Seam 1: моделі** — `load_config(...).models["tools"] == ModelChoice("gemini-4-hydrogen", "low")`; запит циклу йде на
  `gemini-4-hydrogen` з `thinking_level` LOW; `DEFAULT_MODELS["find_document"] == ModelChoice("gemini-4-hydrogen",
  "low")`; `transcribe`, `classify_case`, `describe_case`, `choose_material` — без змін.

## Invariants (rules that hold for every input in the stated domain)
None — два значення конфігурації і формулювання prompt; правило «моє» перевіряє модель на smoke, не код.

## Exit criterion
- `pytest` зелений: Seam 1; запечатані — зелені (supersede: tools-speed `test_seam2_server_config_runs_the_tool_loop_on_flash_low`,
  `test_seam2_the_loop_request_carries_thinking_level_low`; find-document `test_models_find_document_is_flash_low_and_summarize_document_is_flash_lite`);
  `tests/test_tools_model.py` (не запечатаний, автора) — оновити на `gemini-4-hydrogen`.
- Smoke (Сонько, Vertex `eu`, smoke-скрипти з `TOOLS_CHOICE`/моделями з конфігу): `smoke_tools_all.py`,
  `smoke_match_words.py`, `smoke_find_document.py` (усі 7, зокрема «моє резюме» → резюме, з цим prompt і змішаними моделями, як на сервері) — `SMOKE PASSED`; викладка;
  access shell.
- Прохід власника: фрази з інструментами на телефоні.

## Deferred to later slices
- Розпізнавання голосу й вибір справ на Hydrogen — trigger: окреме порівняння на записах PoC 2 і фразах справ (картка
  на дошці після цього slice).
- Ціна Hydrogen — trigger: опублікована ціна чи рядок білінгу; відкат — Q4.

## Open items requiring human decision (if any)
- (немає)

## Critic notes (non-blocking)
- Раунд 1 (cold-reader): BLOCKING — prompt «моє» поза контрактом; внесено (Seam, Q3, Seam 2, smoke). Нотатки:
  `test_tools_model.py`; SWAP міряв усі Flash-виклики — вихідний smoke перевіряє саме змішаний набір; smoke беруть модель
  з конфігу; ціна й відкат (Q4); власник відкладеного — картка.
