# Slice eval-run — one command runs the dataset on the server's models and names what got worse (F8 S3) — planning artifact

## Goal
Одна команда оператора проганяє весь датасет (посів `evals/*.jsonl`, `evals/local/*.jsonl`, `dataset.corpus_cases()`) на
моделях сервера, кожен випадок RUNS разів (3), і друкує: по видах — правильні/усі, p50/p90 часу; k/RUNS кожного випадку;
кожен провал; кожен випадок, що був правильним у базовому прогоні, а тепер ні (регресія), з назвою файлу бази; код
виходу ≠ 0, коли регресія є (F8 AC-4; `.engine/architecture/feature/f8-eval.md`, S3). Власник 2026-11-19: «вона буде
сипатись, якщо ми не зробимо правильний eval». Driven mode. Вимірний сигнал: тести; прогін Сонька на посіві друкує
підсумок і пише файл результатів, другий прогін називає перший своєю базою.

## Premise verified
- Відтворення поза сервером (P-EVAL-REPLAY, `verified` у F8): маршрутизатор — `ai.generate_json("route",
  assistant._route_prompt(phrase, reply_to, titles, asked), assistant.route_schema(reply_to))`, `reply_to` —
  `Question(kind, id, None)` (`route_schema`, `allowed`, `_route_prompt` читають лише `kind`) — `scripts/eval_tools.py`,
  код; цикл — `assistant.loop_system(zone, now, memory, exchanges)` (чиста, turn-trace; вхід кожного `loop` посіву —
  тест eval-cases) і `ai.run_tools("tools", system, phrase, tools, context)` з інструментами, що записують виклик і
  відповідають `Reply` (так виміряно 23 випадки спроби, з яких посів) — код; «коли?» — `planning.try_answer_when` над
  `InMemoryStore` з чернеткою випадку, `GoogleWork(walker.MemoryGoogle(now, zone), call_timeout_s=config.call_timeout_s,
  deadline=now + 1 год, now=lambda: now)` (`GoogleWork` порівнює дедлайн з тим самим `now`), `plan_id` —
  `draft["plan_id"]` — тест
  eval-cases `test_every_when_of_the_seed…` (зелений), `smoke_when_answer_all.py`.
- `run_tools` перевіряє дедлайн контексту проти справжнього годинника (`datetime.now(UTC) >= context.deadline`,
  ai.py:72), а повтор після 5xx (json-retry) — проти `request_deadline` теж за справжнім годинником; `now` випадку —
  у минулому — код. Тому дедлайни прогону — від справжнього годинника, `now` — з випадку.
- Перший виклик інструмента з `reply` закінчує цикл (`if result.reply is not None: return result.reply`, ai.py:106) —
  код; кожен інструмент `tools.py` відповідає `Reply`, тож і на сервері перший виклик — останній (`trace.last_tool()`).
- `run_tools` ковтає будь-який збій моделі (другий `ServerError`, `ReadTimeout`, вичерпаний дедлайн, зламаний крок) і
  повертає `None` — нічого не кидає (ai.py:116–120; проба критика раунду 1 —
  `scratchpad/probe_loop_fail.py`: `ServerError` двічі → `None` і рядок `ToolFailed`; `ReadTimeout` → `None`). Кожен
  виклик моделі проходить `AI._traced` (turn-trace), який знає підсумок виклику: `"ok"` чи назва класу винятку — код.
  Тому збій видно лише на рівні викликів, не з результату кроку.
- Моделі сервера дає `load_config` (`scripts/eval_tools.py::_config`, `smoke_sign_out_phrase.py`); клієнт з межею
  `call_timeout_s` на виклик — як `main._genai_client` (`eval_tools._client`) — код.
- Тривалість: 77 випадків × 3 (45 `loop`, 20 `route`, 12 `when`); цикл Hydrogen 2,1–46,3 с, медіана 11 с
  (`config.py`), маршрутизатор ~1 с, `parse_when` ~2–4 с — ~25–30 хв; процеси Сонька в сесії живуть ≤ 30 хв (звіт run 3),
  у фоні з `nohup` — скільки треба (e2e run 4, 3,6 год) — записи. Тому оператор запускає з `nohup` у фоні.

## Out of scope (deliberately)
- Вивантаження трас і чернетки (S4); зміна `dataset`, `evaluation` (запечатані) і `scripts/eval_tools.py` (лишається:
  порівняння моделей між собою).
- Модель-суддя для текстів відповідей; паралельний прогін (на Hydrogen паралельне навантаження давало 5xx — run 3).
- Вибір частини датасету (за видом чи id), інші RUNS, ніж змінна середовища.
- Блокування викладки автоматикою: правило оператора (рядок у `docs/infra.md`).

## Seam (contract)
- Новий модуль `mamamemory.eval_run` (сервер його не імпортує):
  - `WatchingAI(AI)` — той самий `AI` (ті самі конструктор і виклики), що записує підсумок кожного виклику моделі:
    перевизначає `_traced` — `"ok"` чи назва класу винятку (виняток далі кидається як був); `outcomes() -> list[str]`
    з останнього `forget()`.
  - `Outcome` (frozen): `got: dict[str, Any] | None`, `seconds: float`, `error: str | None`, `said: str | None` (текст
    відповіді кроку `when`, коли вона є, — щоб провал показав, що почула б людина: розбір міг бути правильним, а
    розстановка — відмовити; інакше None). `got` — рішення кроку у
    формі очікуваного свого виду: `route` — `{"intent": <рядок або null>}`; `loop` — `{"tool": <ім'я>, "args": {…}}`
    (перший виклик інструмента) або `{"no_tool": true}`; `when` — `{"times": {<task_id>: {"day", "start", "end",
    "from_now"}}}` (кожна задача чернетки після кроку: `constraints.day`, `start_local`/`end_local` до хвилини
    `YYYY-MM-DDTHH:MM` чи null, `from_now` — bool) або `{"not_answer": true}` (`try_answer_when` повернула `None`).
    `error` — збій кроку: виняток, що вийшов з кроку (`got` None, `error` — назва його класу); інакше останній виклик
    моделі кроку закінчився не `"ok"` (`error` — його підсумок; `got` — те, що крок усе ж вирішив); інакше `route` чи
    `loop` без жодного виклику моделі (`error` `"NoModelCall"`); інакше None. `when` без виклику (шлях годинника,
    «додай…») — не збій.
  - `replay(case: Case, ai: WatchingAI, config: Config) -> Outcome` — `ai.forget()`, один прогін випадку `route`, `loop` чи `when` на `ai`:
    `now` — з випадку; дедлайн ланцюжка — справжній годинник + (`request_timeout_s` − 2·`call_timeout_s`), і для
    `ToolContext.deadline`, і через `integrations.ai.request_deadline`; `when` — як у «Premise verified» (`plan_id` —
    `draft["plan_id"]`, `GoogleWork` над `MemoryGoogle` з дедлайном `now` + 1 год за `now` випадку); інструменти циклу — `tools.TOOLS` з тими самими
    оголошеннями, `run` записує (ім'я, аргументи) і відповідає `Reply(ім'я)`; сесія без Google; `seconds` — від
    початку до кінця кроку. Не кидає: будь-який виняток кроку — у `error`.
  - `right(case: Case, outcome: Outcome) -> bool` — `outcome.error` не None — ні (збій не рахується правильним);
    далі за `got = outcome.got`: `got` None — ні; `route` — `intent` той самий;
    `loop` `{"no_tool": true}` — не викликано інструмент; `loop` з `tool` — той самий інструмент і для кожного ключа
    `args_contain` кожен підрядок (без регістру) є в тексті значення аргументу (рядок — як є; інше — `json.dumps(значення,
    ensure_ascii=False)`; значення-список рядків — з'єднане пробілом; `"*"` — тексти всіх значень аргументів, з'єднані
    пробілом; ключа немає в аргументах — ні); `when` `{"not_answer": true}` — `got`
    `{"not_answer": true}`; `when` з `times` — для кожного `task_id` очікуваного його рядок `got` має ті самі `day`,
    `start`, `end`, `from_now` (`from_now` відсутній — false); задачі, не названі в очікуваному, не перевіряються.
  - `CaseResult` (frozen): `case: Case`, `outcomes: tuple[Outcome, ...]`; `judged` — прогони без `error`; `k` — скільки
    з них `right`; `ok: bool | None` — None, коли `judged` = 0 (не оцінено: усі прогони — збої), інакше `2·k > judged`
    (більшість оцінених).
  - `run(cases: Sequence[Case], ai: WatchingAI, config: Config, runs: int, say: Callable[[str], None]) -> list[CaseResult]` —
    чернетки (`expect` None) пропущено; коло за колом (`runs` кіл, у кожному — усі випадки по порядку), після кола —
    `say("коло i з runs")`; результати — у порядку `cases`.
  - `record(results, at: datetime, commit: str, dirty: bool, models: dict[str, str], base: str | None, regressed:
    Sequence[str], wall_seconds: float) -> dict` — документ файлу результатів: `format` 1, `at` (ISO UTC), `commit`,
    `dirty`, `runs`, `models`, `wall_seconds` (увесь прогін), `base`
    (назва файлу бази чи null), `regressions` (id), `unjudged` (id з `ok` None), `cases` — [{`id`, `kind`, `k`,
    `judged`, `runs`, `ok`, `seconds`: [на прогін], `got`: [на прогін], `error`: [на прогін]}].
  - `file_name(at: datetime, commit: str, dirty: bool, unjudged: bool) -> str` —
    `<YYYYMMDDTHHMMSSZ>-<commit[:7]>[-dirty][-unjudged].json`.
  - `baseline(directory: Path) -> Path | None` — найновіший за назвою файл теки з назвою рівно
    `<YYYYMMDDTHHMMSSZ>-<7 hex>.json` (без `-dirty` і `-unjudged`); теки немає чи такого файлу немає — None.
  - `regressions(base: dict, results: Sequence[CaseResult]) -> list[str]` — id випадків, які в `results` мають `ok`
    false і або в `base["cases"]` мають `ok` true, або названі в `base["regressions"]` (регресія лишається, доки її не
    виправлено чи не змінено `expect` у git — Q7), у порядку `results`.
  - `read_base(path: Path) -> dict` — документ бази; не JSON, без `"format": 1` чи без `cases`/`regressions` —
    `BaseError` з назвою файлу й причиною.
  - `report(results, base_name: str | None, regressed: Sequence[str], drafts: int) -> str` — по видах
    `<вид>: правильні/усі, не оцінено N, збоїв моделі M, p50 … с, p90 … с` (найближчий ранг, по всіх `seconds` виду;
    власна функція — `evaluation._percentile` приватна, а `evaluation` запечатано); рядок на кожен випадок
    `k/judged id` (і `, збоїв r`, коли є); кожен провал (`ok` false) — id, фраза, очікуване, `got` і `error` кожного
    прогону; кожен неоцінений — id і `error` кожного прогону; база — назва файлу чи «бази немає»; кожна регресія — id;
    кількість пропущених чернеток; увесь час прогону.
  - `main(root: Path, environ: Mapping[str, str], make_client: Callable[[Config], Any], git: Callable[[Path],
    tuple[str, bool]], clock: Callable[[], datetime], say: Callable[[str], None]) -> int` — увесь прогін (нижче);
    `root` — корінь репозиторію (датасет і `root/evals/local/results/`), `make_client` — клієнт genai для конфігурації,
    `git` — (`commit`, `dirty`) для `root`, `clock` — справжній час (`at`, `wall_seconds`), `say` — друк.
- `scripts/eval_run.py` — один рядок зв'язування: `sys.exit(eval_run.main(REPO, os.environ, _client, _git,
  lambda: datetime.now(UTC), print))`; `_client` — як `eval_tools._client`; `_git` — `git rev-parse HEAD` і
  `git status --porcelain -- src evals` непорожній.
- Прогін `eval_run.main`: `RUNS` з `environ` (3), не ціле ≥ 1 — `say` причину й повертає 2;
  `load(seed_paths(root) + local_paths(root)) + corpus_cases()`; `DatasetError` — `say` її й повертає 2 (жодного
  виклику моделі); `load_config` з `GCP_PROJECT`, `VERTEX_LOCATION` з `environ` (як `eval_tools._config`),
  `WatchingAI(lambda: make_client(config), config)`; база — `baseline(root/evals/local/results)` і `read_base` до
  першого виклику моделі (`BaseError` — `say` причину з порадою «відкладіть названий файл з теки» й повертає 3);
  `commit`, `dirty` — `git(root)` (`evals/local/` поза git); пише файл `record(...)` у теку (створює її) атомарно — тимчасовий файл і перейменування;
  `say(report(...))`; повертає 1, коли є регресії або неоцінені випадки (прогін не може поручитися), інакше 0; будь-який
  інший виняток — `say` клас і текст і повертає 3 (не 1 Python-а: 1 — лише «названо в підсумку»).
- `docs/infra.md`: рядок правила — перед викладкою, що змінює модель, підказку чи схему розбору, оператор запускає
  у фоні `nohup sh -c 'GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu uv run python scripts/eval_run.py; echo "exit
  $?"' > evals/local/eval-run.log 2>&1 &` і чекає на рядок `exit`; кожен запит Сонькові на таку викладку містить цей крок
  (агент його пише); коди: 0 — регресій і неоцінених немає; 1 — названо в підсумку, викладка чекає рішення агента;
  2 — датасет чи RUNS хибні; 3 — прогін упав (база не читається — відкладіть названий файл з теки; інший виняток),
  підсумку немає.
- Does NOT do: виклику Google, Firestore чи журналу; зміни датасету; паралельних викликів.

## Decisions (with WHY)
- Q1: Логіка — модуль `mamamemory.eval_run`, увесь прогін теж (`main` з коренем, середовищем, клієнтом, git,
  годинником і друком як аргументами), скрипт лише збирає залежності. Чому: так у проєкті (`evaluation` +
  `eval_tools.py`), і відтворення, оцінка, база й регресії тестуються на фейковому `AI` без мережі. Rejected: усе в
  `scripts/eval_run.py` — найсильніше за: один файл, сервер точно не імпортує; але тести мали б імпортувати скрипт через
  `importlib`, а чисті частини — без меж модуля; `main()` без аргументів — тести або вгадують приватні точки підміни, або пишуть
  файли фейкових прогонів у справжню `evals/local/results/`, і ті стають базою оператора (cold-reader 3, B1).
- Q2: Інструменти циклу записують виклик і відповідають `Reply` — рішення кроку — перший виклик. Чому: так виміряно
  посів (спроба recent-turns) і `eval_tools.py`; справжні інструменти потребували б Google і Firestore з даними під
  кожен випадок; і на сервері кожен інструмент `tools.py` відповідає `Reply`, тож перший виклик там — і останній, що
  пише траса (`trace.last_tool()`). Rejected: справжні інструменти над `MemoryGoogle` — найсильніше за: ланцюжок
  кількох кроків (знайти → видалити) як на сервері; але даних випадку для них немає.
- Q3: База — найновіший файл без `-dirty`; `dirty` — незакомічені зміни лише під `src/` і `evals/`. Чому: рішення
  агента (підказки, схеми, моделі в `config.py`) живуть у `src/`, а очікуване — у `evals/*.jsonl` (змінений, але не
  закомічений випадок змінює, що вважати правильним); `evals/local/` поза git і в `git status` не з'являється; записи й
  картки дошки змінюються постійно — з `dirty` по всьому дереву бази не було б ніколи. Rejected: усе дерево — найсильніше за: жодна зміна не сховається; але база зникає;
  явний аргумент бази — найсильніше за: оператор вибирає; але правило «найновіший раніший» уже в AC-4.
- Q4: Регресія — лише випадок, що є в обох прогонах. Чому: новий випадок не має бази; прибраний — не поломка.
  Rejected: відсутній у новому прогоні — регресія — найсильніше за: не загубиться випадок; але `load` уже падає на
  хибному файлі, а прибраний випадок — рішення агента в git.
- Q6: Збій моделі не рахується ні правильним, ні неправильним: прогін зі збоєм виключено з оцінки випадку; випадок,
  чиї прогони всі зі збоєм, — «не оцінено», файл такого прогону — `-unjudged` і базою не стає; код виходу ≠ 0 і на
  неоцінені. Чому: `run_tools` ковтає збої, тож без цього збій Vertex давав би `no_tool` — «правильно» для 8 випадків
  `no_tool` і хибну регресію для решти; а прогін під час збою Vertex, ставши базою, сховав би наступні регресії
  (критик раунду 1, B1, N1). Rejected: збій — неправильний прогін (як `evaluation._right` з `timed_out`) — найсильніше
  за: простіше, один стан; але кожен 5xx — хибна регресія, а прогін під час збою — база, що ховає регресії;
  поріг частки збоїв для бази — найсильніше за: база не зникає через один збій; але це поріг без джерела.
  Двічі зламаний крок циклу (`MALFORMED_FUNCTION_CALL`) — підсумок виклику `"ok"` і `{"no_tool": true}` — це рішення
  моделі, не збій: сервер так само йде маршрутизатором.
- Q7: Регресія лишається регресією, доки її не виправлено: випадок з `ok` false — регресія, коли база мала `ok` true або
  сама називала його регресією (`base["regressions"]`). Чому: інакше прогін з регресією, чистий за деревом, стає базою, і
  повтор того самого коміту дає код 0 з живою регресією (критик раунду 2, B1, проба `ratchet.py`); намірену зміну
  поведінки приймають зміною `expect` у git. Rejected: прогін з регресіями — `-regressed`, базою не стає — найсильніше
  за: просто, як `-unjudged`; але одна стара регресія тримала б базу на давньому прогоні, і нові поломки інших випадків
  порівнювались би з усе давнішим станом.
- Q8: Спостереження за викликами — перевизначення `AI._traced` у `WatchingAI`, не обгортка клієнта. Чому: `_traced` —
  єдине місце, через яке йде кожен виклик (`_model_step`, `generate_json`), і так уже роблять скрипти
  (`RecordingAI`, `CountingAI` над `_model_step`); перейменування `_traced` не мовчить — жоден виклик не записано, кожен
  `route` і `loop` — `NoModelCall`, усі неоцінені, код 1. Rejected: обгортка `client.models.generate_content` фабрики
  клієнта — найсильніше за: не залежить від приватного імені; але потрібен проксі-об'єкт `models` над справжнім
  клієнтом і окремий шлях підсумку, який `_traced` уже рахує.
- Q5: Послідовно, коло за колом. Чому: паралельні виклики Hydrogen давали 5xx (run 3), а шум між колами розноситься в
  часі. Rejected: пул потоків — найсильніше за: ~5 хв замість ~20; але шум 5xx — хибні регресії.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 0: збій моделі видно й він не правильний.** Справжній `WatchingAI` над фейковим клієнтом, що кидає
  `ServerError` двічі (і окремо `ReadTimeout`), на випадку `loop` `{"no_tool": true}` і на `route`: `error` —
  назва класу, `right` — false; клієнт, що кидає `ServerError` раз, а потім відповідає, — `error` None (повтор
  json-retry вдався). Ловить реалізацію, що судить за `got` (цикл повертає `None` → «no_tool» → правильно).
- **Seam 1: дедлайни прогону від справжнього годинника, `now` — з випадку.** Фейковий `AI` перевіряє, що
  `context.deadline` у майбутньому відносно `datetime.now(UTC)`, а `ToolContext.now` і час у системі — `now` випадку;
  ловить реалізацію, де дедлайн рахують від `now` випадку (цикл не робив би жодного виклику — `NoModelCall` на кожен
  випадок).
- **Seam 2: `right` для кожної форми очікуваного** — `args_contain` з кількома підрядками, `"*"`, значенням-списком,
  відсутнім ключем, `{}`; `times` з непереліченими задачами й `from_now` відсутнім; очікуваного `task_id` немає в `got`
  — ні; `got` `not_answer` проти очікуваних `times` — ні; `got` `times` проти `not_answer` — ні; `got` None.
- **Seam 3: більшість і база** — k з judged (1/1, 2/3, 1/3, 2/4 не більшість; 1 збій з 3 — судять два; 3 збої —
  `ok` None); `baseline` пропускає `-dirty` і `-unjudged`, бере найновіший за назвою, теки немає — None; регресії —
  id `ok` false тепер і `ok` у базі чи названі регресією бази (None — не регресія, а неоцінений); ті самі результати
  двічі проти бази, де X був `ok`, — X регресія обидва рази й код 1 обидва рази; код виходу 1 з регресіями чи
  неоціненими, 2 на `DatasetError` чи RUNS < 1, 3 на базу, що не читається, — до будь-якого виклику моделі; файл
  пишеться атомарно (у теці не лишається тимчасового).
- **Seam 4: `when` відтворюється до чернетки після кроку** — «12:30» посіву дає `times` t1 2026-11-20T12:30 з
  записувальним `AI`, що не викликався (шлях годинника); «додай…» — `not_answer`; фейковий `parse_when`, що відповідає
  правильно, на `owner-three-tasks-at-once` (кілька задач, чернетку показано) і `owner-tomorrow-at-nine` (одна задача,
  розстановка `_refresh`) — `right` true.
- **Seam 5: `main` поза справжньою текою.** Коди виходу, атомарний запис, «двічі проти бази», `-dirty` (git каже
  `dirty` true → файл `-dirty`, базою не стає) — через `eval_run.main` на `tmp_path` як `root` (датасет — файли в
  `tmp_path/evals/`), з фейковим клієнтом, що рахує виклики («до будь-якого виклику моделі» — 0 викликів), і
  фіксованим `git`; жоден тест не пише в справжню `evals/local/results/` (тест-сторож: тека репозиторію не
  змінилась після набору).

## Invariants (rules that hold for every input in the stated domain)
- **I1** — Регресії — рівно ті id, що є з `ok` false у прогоні й мають `ok` true у базі або названі в її `regressions`.
  - Domain: будь-яка база (порожня, без деяких id, з зайвими id, з регресіями й без) і будь-які результати.
  - Source: F8 AC-4 («кожен випадок, що був правильним у базовому прогоні, … а тепер ні»), Seam `regressions`,
    Decision Q7.
  - Broken by: регресія для id, якого немає в прогоні чи `ok` None; пропуск id, що став неправильним; повтор того
    самого коміту знімає регресію (база — прогін з регресією).
- **I2** — Випадок `ok` тоді й лише тоді, коли `right` у більшості оцінених прогонів (2·k > judged); без оцінених —
  `ok` None.
  - Domain: будь-яка кількість прогонів ≥ 1, будь-який розподіл правильних, неправильних і збоїв.
  - Source: Decision Q6 (звуження до оцінених прогонів), F8 AC-4 («випадок правильний, коли правильний у більшості
    прогонів»), Seam `CaseResult`.
  - Broken by: `k >= runs/2` (2/4 — ok), «хоч раз правильний», «останній прогін», збій як неправильний прогін.
- **I3** — `baseline` ніколи не повертає файл `-dirty` чи `-unjudged` і з решти повертає найновіший за назвою.
  - Domain: будь-яка тека (порожня, лише `-dirty`/`-unjudged`, змішана, з файлами не `.json` чи з іншою назвою).
  - Source: F8 AC-4 («найновіший раніший прогін без незакомічених змін»), Seam `baseline`, Decision Q6.
  - Broken by: сортування за часом зміни файлу; `-dirty` чи `-unjudged` як база.
- **I4** — Прогін зі збоєм кроку ніколи не правильний: `right(case, outcome)` false, коли `outcome.error` не None.
  - Domain: кожен вид, кожна форма очікуваного (зокрема `{"no_tool": true}` і `{"not_answer": true}`), кожен шлях
    збою (виняток з кроку, останній виклик не `"ok"`, `route`/`loop` без виклику).
  - Source: Seam `right`, Decision Q6; F8 AC-4 (провал і регресія — рішення моделі, не збій інфраструктури).
  - Broken by: `right`, що судить лише `got` («no_tool» від проковтнутого збою — правильно).

## Conversation delta
немає — прогін поза сервером, розмова не змінюється.

## Exit criterion
- `pytest` зелений: Seam 0–5, `test_I1…I4`; запечатані — зелені.
- Smoke (оператор): команда з рядка `docs/infra.md` (у фоні, `nohup`, лог `evals/local/eval-run.log`) на посіві — друкує підсумок по трьох видах, файл `evals/local/results/<…>.json` записано (з `base`,
  `regressions`, `unjudged`); `owner-twelve-thirty` — 3/3 (шлях годинника, без моделі: якір зв'язування); звіт Сонька
  називає кожен клас `error`, що траплявся; другий прогін друкує ім'я першого як базу, коли перший — без `-dirty` і
  `-unjudged`. Порогу правильних немає — прогін вимірює, не судить.
- Рядок правила в `docs/infra.md`.
- Без викладки (сервер модуль не імпортує).

## Deferred to later slices
- Випадки з трас (S4) — тригер: S4.
- Паралельний прогін — тригер: `wall_seconds` прогону понад 3600.
- Поріг частки збоїв, за якого прогін усе ж стає базою — тригер: два прогони поспіль `-unjudged`.
- Випадки `when`, де правильний розбір відмовлено розстановкою (`NAMED_OUTSIDE`, `NO_FREE_TIME` — чернетку не
  записано): провал показує `said`; окремий вид очікуваного — тригер: такий випадок з траси (S4).
- Вибір частини датасету — тригер: прохання оператора.

## Open items requiring human decision (if any)
- Немає.

## Critic notes (non-blocking)
- Раунд 1: REVISE — `run_tools` ковтає збої моделі, і збій ставав «no_tool» (B1): `WatchingAI` над `_traced`, `error`
  з підсумку викликів, `right` false на збої, Seam 0, I4. Нотатки: база під час збою (N1 → Q6, `-unjudged`); `base` і
  регресії у файлі (N2); списки на прогін (N3); якір smoke (N4); `dirty` з `evals` (N5); RUNS < 1 (N6); атомарний запис
  (N7); перцентиль — власна функція, бо `evaluation._percentile` приватна, а `evaluation` запечатано (N8, не
  прийнято); Q2 — чому перший виклик (N9).
- Раунд 2: REVISE — прогін з регресією ставав базою, і повтор того самого коміту давав код 0 (B1): Q7, регресії бази
  переносяться, I1. Нотатки: Seam 0 і I4 у критерії (N1); Q3 — `src` і `evals` (N2); `said` для `when` і Deferred
  (N3); Q8 — чому `_traced` (N4); код 3 на падіння (N5); рядок у запитах викладки (N6); `wall_seconds` і тривалість
  ~25–30 хв (N7); Seam 2 доповнено (N8); `format` 1 і `read_base` (N9); `MALFORMED` — рішення моделі (N10).
- Cold-reader 3: REVISE — `main()` без аргументів: тести або вгадують точки підміни, або пишуть фейкові прогони в
  справжню теку, і ті стають базою (B1): `eval_run.main(root, environ, make_client, git, clock, say)`, Seam 5.
  Нотатки: фонова форма команди (N1); тригер порогу збоїв (N2); `plan_id` і `GoogleWork` для `when` (N3); текст
  нерядкових аргументів для `"*"` (N4); Seam 4 — шлях показаної чернетки (N5); суфікс `-unjudged` розширює назву
  файлу F8 `<UTC-час>-<sha7>[-dirty].json` — читає її лише `baseline` (N6); джерело I2 — Q6 (N7); порада на код 3
  (N8). Третє заперечення — цикл не сходиться за правилом (`stage.py route`: park): контракт чекає «так» власника.
