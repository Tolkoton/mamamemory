# Slice eval-cases — one case type, the dataset files and their seed (F8 S2) — planning artifact

## Goal
Один тип випадку датасету eval (`mamamemory.dataset.Case`), завантаження й перевірка файлів `evals/*.jsonl` (посів, у
git) і `evals/local/*.jsonl` (з реальних трас, поза git), і посів: рядки `evaluation.CORPUS`, 23 випадки «це/його»
спроби recent-turns, відповіді «коли?» власника 2026-11-20 і проби годин словами (F8 AC-3;
`.engine/architecture/feature/f8-eval.md`, S2). Власник 2026-11-19: «Візьми, збери датасет з наших розмов. Ну і
потрохи формуй його». Вимірний сигнал: тести; `dataset.load()` читає весь посів без помилок.

## Premise verified
- Форма входу кроків — та сама, що пише траса (turn-trace, запечатано): `route` — `{"reply_to", "titles", "asked"}`;
  `loop` — `{"memory", "exchanges", "zone", "now"}`; `short` «коли» — `{"draft", "zone", "now"}`; `reply_to` —
  `{"kind", "id"}` або null; `now` — ISO UTC — код (`trace._jsonable`, `assistant.handle_message`).
- `evaluation.CORPUS` (запечатаний eval-switch): `Case(phrase, intent, tool, reply_to, titles, asked)`; `intent None` —
  жоден намір не обслуговує фразу — код.
- Випадки «це/його» — `scripts/spike_recent_turns.py::CASES` (назва, обміни, фраза, очікуване: підрядок назви
  задачі, `ask_which`, `=інструмент` чи `None`), з MEMORY.md `«Фокус»` і поясом Europe/Berlin — код; на сервері
  (ASK=0) двозначне — без інструмента (P-RECENT-CONTEXT, premise-log).
- Відповіді «коли?» власника 2026-11-20 — `scripts/smoke_when_answer_all.py` (фрази в git; чернетку там будує
  справжній `parse_task`); проба годин словами — `~/sonko/done/2026-11-20-mamamemory-probe-words-hours.md` (7 фраз,
  одна задача `t2` «Підготувати листи з думками на вакансії» з днем 2026-11-20, `now` = 2026-11-20T11:37:05Z,
  очікувані години) — записи. `try_answer_when` пише в задачу день (`constraints.day`), місцеві `start_local`,
  `end_local` і `from_now` (`_when_task`, `_when_row`); «від зараз» — початок моделі (12:35 о 11:35:41Z), межа кроку
  (12:45) — справа розстановки — код, when-answer-all.
- `memory.refresh` на порожньому сховищі дає не `None`, а відрендерений MEMORY.md (`# MEMORY.md … Поки нічого не
  збережено.`); сервер завжди рендерить пам'ять (критик раунду 1, проба) — код.

## Out of scope (deliberately)
- Прогін випадків (S3), вивантаження трас і чернетки з них (S4).
- Зміна `evaluation` (запечатаний eval-switch) і `scripts/eval_tools.py`.
- Випадки видів, крім `route`, `loop`, `when`.

## Seam (contract)
- Новий модуль `mamamemory.dataset` (сервер його не імпортує; залежить лише від стандартної бібліотеки й
  `mamamemory.evaluation`):
  - `Case` (frozen): `id: str`, `kind: Literal["route", "loop", "when"]`, `phrase: str`, `input: dict[str, Any]`,
    `expect: dict[str, Any] | None` (`None` — чернетка без очікуваного, S4), `source: str`.
  - Вхід за видом: `route` — `reply_to` (`{"kind", "id"}` або null), `titles` (список рядків), `asked` (рядок або
    null); `loop` — `memory` (рядок або null), `exchanges` (список `{"said", "answered", "at"}`), `zone`, `now`;
    `when` — `draft` (документ `plans/current`), `zone`, `now`. `zone` — назва поясу IANA, `now` — ISO-час із зоною.
  - Очікуване за видом: `route` — `{"intent": <намір>}`; `loop` — `{"tool": <ім'я>, "args_contain": {<аргумент чи
    "*">: [<підрядок>, …]}}` (кожен підрядок, без регістру, є в значенні аргументу; значення-список — з'єднане; `"*"` —
    усі значення аргументів разом; `args_contain` може бути `{}`) або `{"no_tool": true}`; `when` — `{"times":
    {<task_id>: {"day": "YYYY-MM-DD" | null, "start": "YYYY-MM-DDTHH:MM" | null, "end": "YYYY-MM-DDTHH:MM" | null,
    "from_now": bool (необов'язково, за замовчуванням false)}}}` (місцевий час `zone`; ті поля, які пише
    `try_answer_when`) або `{"not_answer": true}`.
  - `parse(obj: dict, where: str) -> Case` — перевіряє форму вище; хибна — `DatasetError(f"{where}: <що не так>")`.
    Невідомі ключі всередині `input` зберігаються (обміни з `message_id`, поля чернетки); невідомі ключі верхнього
    рівня — помилка.
  - `load(paths: Sequence[Path]) -> list[Case]` — кожен рядок кожного файлу JSONL (порожні рядки пропущено) через
    `parse` з `where` = `файл:рядок`; рядок не JSON — `DatasetError` з місцем; два випадки з однаковим `id` —
    `DatasetError` з обома місцями.
  - `corpus_cases() -> list[Case]` — з `evaluation.CORPUS`: для кожного рядка з `intent` — випадок `route` (`reply_to` —
    `{"kind": reply_to, "id": "eval-<kind>"}` або null, `titles`, `asked` або null; `id` — `corpus-route-<n>`); для
    кожного рядка з `reply_to is None` — випадок `loop` (`tool` — інструмент або `no_tool`, `memory` — MEMORY.md, який
    `memory.refresh` рендерить для порожнього сховища (як сервер і eval-switch), `exchanges` [], `zone` Europe/Berlin,
    `now` фіксований 2026-11-19T09:00:00+00:00; `id` — `corpus-loop-<n>`); `source` — `"corpus"`.
  - `seed_paths(root: Path) -> list[Path]` — `root/evals/*.jsonl` за назвою; `local_paths(root)` —
    `root/evals/local/*.jsonl` за назвою.
- Файли посіву (у git), id кожного випадку — назва з джерела:
  - `evals/recent-turns.jsonl` — 23 випадки `loop` з `CASES` спроби: обміни — ті самі тексти, `at` = `now` − 2·(len−n)
    хв від фіксованого `now` 2026-11-19T09:00:00+00:00; MEMORY.md спроби (з «Фокус»); `zone` Europe/Berlin;
    очікуване: підрядок назви → `tool: "tasks_delete"`, `args_contain: {"*": [підрядки через «|»]}`; `=ім'я` → `tool`
    з `{}`; `ask_which` чи `None` → `no_tool`; `case_move` → `tool: "case_move"`.
  - `evals/when.jsonl` — 11 випадків `when`: (а) відповідь власника 11:35:41Z на чернетку з трьох задач на 2026-11-20
    («Пропрацювати зустріч з Люцом», «Підготувати листи з думками на вакансії від Люца», «Продумати скіли для добудови
    до Unreal Engine»; чернетка — документ, який `planning.start` пише для них з фейком розбору задач на тому `now`,
    питання про першу): перша — 2026-11-20T12:35–13:15 `from_now`, друга 13:00–15:00, третя 15:00–18:00; (б) «12:30» на
    ту саму чернетку — перша 2026-11-20T12:30 без кінця; (в) «завтра о дев'ятій» на чернетку з однієї задачі без дня
    («подзвонити нотаріусу», `now` 11:35:41Z) — 2026-11-21T09:00; (г) «які в мене задачі?», «додай задачу купити хліб»
    на чернетку (а) — `not_answer`; (д) 7 фраз проби на чернетку з однієї задачі `t2` з днем 2026-11-20 на `now`
    2026-11-20T11:37:05Z — години з проби.
  - `evals/local/` — у `.gitignore`.
- Does NOT do: виклику моделей; читання Firestore чи журналу.

## Decisions (with WHY)
- Q1: JSONL-файли в репозиторії й `evals/local/` поза ним, не Firestore чи BigQuery. Чому: агент і оператор читають і
  пишуть їх напряму, історія — у git; реальні траси — поза git (F8 AC-3). Rejected: BigQuery — найсильніше за: SQL і
  одне місце; але потрібен новий сервіс (P1, C6), а кожна зміна випадку — запит оператора.
- Q2: `CORPUS` перетворюється з модуля, не переписується у файл. Чому: запечатаний eval-switch тримає корпус у коді;
  два джерела розійдуться. Rejected: перенести `CORPUS` у JSONL — найсильніше за: один формат; але supersede
  eval-switch.
- Q3: Очікуване `when` — поля, які пише розбір (`day`, місцеві `start`/`end`, `from_now`), не розставлений план. Чому:
  розстановка залежить від календаря людини в мить траси, якого прогін не має, — розставлені часи не відтворюються,
  а розібрані — так. Rejected: перевіряти розставлений план — найсильніше за: ближче до того, що бачить людина; але
  календар прогону — не той, що був у людини, тож план відрізнятиметься без жодної вини розбору.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: `parse`** — кожен вид з правильним входом і очікуваним; кожне хибне поле (невідомий вид, бракує входу,
  `expect` не тієї форми, `args_contain` не словник, `times` з годиною не `HH:MM`, `now` без зони) — `DatasetError` з
  місцем; `expect: null` — чернетка.
- **Seam 2: `load`** — кілька файлів, порожні рядки, номер рядка в помилці, повтор `id` у двох файлах.
- **Seam 3: посів** — `load(seed_paths(repo))` читає всі файли без помилок; кожен названий у Seam id посіву присутній
  (без перевірки точної кількості — посів росте); `corpus_cases()` — випадок `route` на кожен рядок `CORPUS` з
  `intent`, `loop` на кожен з `reply_to is None`; `id` — без повторів по всьому посіву. Відтворюваність без моделі:
  кожен `when` посіву, крім «додай…», доходить до виклику `parse_when` на фейку, що записує виклики (чи — «12:30» —
  відтворюється шляхом годинника до своїх `times`); `assistant.loop_system(zone, now, memory, exchanges)` приймає вхід
  кожного `loop` посіву.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — Кожен `Case`, що повертає `parse` (і `load`, `corpus_cases`), має вхід і очікуване (або `None`) у формі свого
  виду.
  - Domain: будь-який JSON-об'єкт рядка (будь-який вид, відсутні й зайві поля, хибні типи) і кожен рядок `CORPUS`.
  - Source: Seam (`parse` перевіряє форму).
  - Broken by: `parse`, що пропускає `loop` без `exchanges` чи `when` з `times` без `task_id`.

## Exit criterion
- `pytest` зелений: Seam 1–3, `test_I1_…`; запечатані — зелені.
- Без викладки (сервер модуль не імпортує).

## Deferred to later slices
- Прогін (S3), вивантаження й чернетки (S4).

## Open items requiring human decision (if any)
- Немає.

## Critic notes (non-blocking)
- Раунд 1 (cold-reader): REVISE — очікуване `when` без дати і з початком після розстановки (12:45): поля, які пише
  розбір, з датою; перша задача 12:35–13:15 `from_now` (B1). Must-fix: джерело чернеток і `now`/задача проби (N1);
  відтворюваність посіву без моделі (N2); id замість кількості (N3); `args_contain` з кількома підрядками й `"*"` (N4).
  Нотатки: невідомі ключі (N5); WHY Q3 (N6); пам'ять — відрендерений порожній MEMORY.md (N7); фіксований `now` обмінів
  (N8); випадок без дня (N9). Виправлено за ліками критика; печатаю (AUTONOMOUS).
