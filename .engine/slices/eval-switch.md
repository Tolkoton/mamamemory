# Slice eval-switch — a corpus of mama's phrases and the numbers to choose the loop's model by (F6 S8) — planning artifact

## Goal
Корпус маминих фраз — рядок на кожен намір `ROUTE_SCHEMA` і кожен інструмент `tools.TOOLS` — і прогін на справжніх
моделях: для кожної моделі циклу — скільки фраз отримали правильний інструмент, скільки впали в дедлайн, скільки часу;
для маршрутизатора — скільки фраз отримали правильний намір (f6-tools S8; власник 2026-11-15: «беремо флеш, якщо він
кращий» — рішення за числами eval; P-TOOLS-UK «модель обирає правильний інструмент на маминих українських фразах» —
`unverified`, eval S8). Driven mode, frame — `.engine/architecture/feature/f6-tools.md`, S8. Вимірний сигнал: таблиця
прогону оператора; числа — у картці 776 (Hydrogen лишити чи відкотити) і в escalations.md.

## Premise verified
- Цикл інструментів: `ai.run_tools("tools", system, text, declared, context)`; системна підказка сервера —
  `assistant._with_memory` (пам'ять, останні репліки); інструменти з записом виклику замість Google і Firestore — так
  роблять `smoke_tools_all.py`, `smoke_sign_out_phrase.py` (обидва `SMOKE PASSED` 2026-11-19) — код.
- Маршрутизатор: `ai.generate_json("route", assistant._route_prompt(text, reply_to, titles, asked), assistant.route_schema(reply_to))`
  — код; відповіді на питання справи (`no`, `not_needed`, `case_name`) є лише під `reply_to` справи, `yes`/`edit` — під
  питанням плану (`route_schema`, `_route_prompt`).
- Межа одного виклику моделі на сервері — `CALL_TIMEOUT_S` = 15 с: клієнт `main._genai_client` з
  `HttpOptions(timeout=call_timeout_s·1000)` (`tests/test_model_call_timeout.py`; викладка — 15); поверх неї — дедлайн
  ланцюжка `request_timeout_s − 2·call_timeout_s` (30 с, `handle_message`), який `run_tools` перевіряє лише перед кроком.
  Виклик циклу, обірваний за 15 с, дає `None` і фолбек на маршрутизатор — код; виклики 15,9–23,7 с уже бачено
  (`~/sonko/done/2026-11-18-mamamemory-hydrogen-deploy.md`) — на сервері це фолбеки.
- Моделі сервера дає `load_config` (`smoke_sign_out_phrase.py`).

## Out of scope (deliberately)
- Вибір моделі циклу — за власником: картка 776 (Hydrogen зараз, після проходу на телефоні) отримує числа; правило f6
  («Flash, якщо правильних більше хоч на одну») порівнює лише Flash і Flash-Lite, а на сервері вже Hydrogen (перехід
  2026-11-18, model-hydrogen) — рядок-поправка у f6-tools S8 і escalations.md.
- Увімкнення `use_tools` для мами — потрібен її акаунт (ніде не записаний): картка власнику (поправка S8 — там само).
- Зміна підказок, інструментів, маршрутизатора.

## Seam (contract)
- `mamamemory.evaluation.Case` (frozen): `phrase: str`, `intent: str | None` (намір маршрутизатора, що справді
  обслуговує фразу; `None` — жоден намір її не обслуговує, як «видали задачу купити ліки» без плану: маршрутизатор тут
  завжди не має рації — мама почула б «Не зрозуміла»), `tool: str | None` (очікуваний інструмент циклу; `None` — цикл
  мовчить), `reply_to: str | None = None` (`None`, `"plan"`, `"case"`), `titles: tuple[str, ...] = ()` (задачі
  показаного плану, для `"plan"`), `asked: str = ""` (питання справи, для `"case"`). Цикл оцінюється лише для
  `reply_to is None` (так його кличе `handle_message`).
- `evaluation.CORPUS: tuple[Case, ...]` — українською, як мама: щонайменше один рядок на кожен намір `ROUTE_SCHEMA` і на
  кожне ім'я `tools.TOOLS`; `no`, `not_needed`, `case_name` — під `"case"`; `yes`, `edit` — під `"plan"`; контрасти:
  «як вийти з акаунта?» (`sign_out`, без інструмента), «нагадай вийти з дому о восьмій» (`new_task`, `tasks_add`), «ну не
  знаю» (`other`, без інструмента), «пані Шмідт просила передзвонити» (`unsure`, без інструмента).
- `evaluation.timed_out(got: str | None, seconds: float, limit_s: float) -> bool` — `got is None` і `seconds >=
  limit_s` (виклик обірвано межею клієнта; так сервер іде у фолбек).
- `evaluation.Run` (frozen): `case: Case`, `kind: Literal["loop", "route"]`, `model: str`, `got: str | None` (цикл —
  покликаний інструмент чи `None`; маршрутизатор — намір чи `None`), `seconds: float`, `timed_out: bool`.
- `evaluation.Score` (frozen): `kind`, `model`, `runs`, `right`, `total`, `plain_right`, `plain_total`, `timeouts`,
  `p50_s`, `p90_s`. Рахунок — по `(kind, model)`, у порядку першої появи:
  - `loop`: лише рядки з `case.reply_to is None` (інші пропущено, не рахуються ніде); `right` — `got == case.tool` і не
    `timed_out`; `plain_*` = `right`/`total`;
  - `route`: усі рядки; `right` — `case.intent is not None` і `got == case.intent`; `plain_*` — те саме лише на рядках
    з `reply_to is None` (ті самі фрази, що в циклу — рамка f6: «не гірше за чинну маршрутизацію на тих самих фразах»);
  - `timeouts` — рахованих рядків з `timed_out`; `p50_s`, `p90_s` — перцентилі `seconds` рахованих рядків за найближчим
    рангом; немає рядків — `0.0`; `runs` — кількість рахованих рядків.
- `evaluation.report(scores: list[Score]) -> str` — рядок на `Score`: `kind`, модель, `right/total`,
  `plain_right/plain_total`, `timeouts`, `p50_s`, `p90_s` (одна цифра після коми).
- `scripts/eval_tools.py` (оператор): моделі циклу — `EVAL_MODELS` (`id[:рівень]` через кому, обов'язково; рівень
  міркування — як моделі б викладали: Hydrogen і Flash `low`, Flash-Lite без); прогонів — `RUNS` (3); клієнт —
  `main._genai_client(config)` (межа 15 с, як на сервері); для кожної моделі й рядка з `reply_to is None` — цикл з
  `_with_memory`, інструменти з записом виклику, `timed_out` — `evaluation.timed_out(got, seconds, call_timeout_s)`;
  маршрутизатор — модель сервера (`load_config`), раз на рядок і прогін, `kind="route"`; друкує `evaluation.report` і
  рядки, де щось не так.
- Does NOT do: змін сервера (`assistant`, `tools`, `config`), запису в Google чи Firestore.

## Decisions (with WHY)
- Q1: Корпус і підрахунок — у `src` (`mamamemory.evaluation`), прогін — у `scripts`. Чому: корпус і числа — те, на чому
  тримається рішення власника; аудит ходить лише за `SOURCE_DIRS="src"`; прогін на справжніх моделях — справа
  оператора. Rejected: усе в скрипті (з тестами, як `tests/test_f1_measure_script.py`) — найсильніше за: у пакеті
  сервера немає модуля, якого сервер не імпортує; але корпус і підрахунок поза аудитом.
- Q2: Моделі — змінною оператора, не в коді. Чому: оператор вибирає, які моделі порівнювати в кожному прогоні, а
  ідентифікатори попереднього доступу (Hydrogen) змінюються. Rejected: список у скрипті — найсильніше за:
  відтворюваність; але кожна нова модель — зміна коду.
- Q3: Перцентилі за найближчим рангом. Чому: просто й однозначно на кількох десятках замірів. Rejected: інтерполяція —
  найсильніше за: гладше; але неоднозначність між бібліотеками, а точність тут не потрібна.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: покриття корпусу** — кожне ім'я `tools.TOOLS` є `tool` хоч одного рядка з `reply_to is None`; кожен намір
  `ROUTE_SCHEMA` є `intent` хоч одного рядка; `no`, `not_needed`, `case_name` — лише під `"case"` з непорожнім `asked`;
  щонайменше один `yes` і один `edit` — під `"plan"` з непорожнім `titles` (`yes` може бути й під `"case"`); рядок
  `"plan"` — з непорожнім `titles`, `"case"` — з непорожнім `asked`; `edit` під планом називає слово з `titles`; фрази
  — без повторів; контрасти Seam — є.
- **Seam 2: підрахунок** — на вигаданих `Run`: цикл двох моделей і маршрутизатор; правильні, хибні, `None`,
  `timed_out` (не правильний, навіть коли інструмент той); рядок циклу з `reply_to` — пропущено; маршрутизатор на рядку з
  `intent is None` — завжди хибний; `plain_*` маршрутизатора — лише рядки без `reply_to`; перцентилі на 1, 2, 10 замірах
  і на жодному; порядок — першої появи `(kind, model)`. `timed_out`: `None` і 15,0 с — так; `None` і 14,9 — ні;
  інструмент і 20 с — ні.
- **Seam 3: звіт** — рядок на `Score` з усіма числами; `(kind, model)` без рахованих рядків не з'являється.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — Для кожного `Score`: `0 ≤ right ≤ total = runs`, `0 ≤ plain_right ≤ plain_total ≤ total`, `timeouts ≤
  runs`, `p50_s ≤ p90_s`, обидва — серед `seconds` рахованих рядків (чи `0.0` без них).
  - Domain: будь-який набір `Run` (порожній, одна модель, кілька, обидва `kind`, усі `timed_out`, рядки циклу з
    `reply_to`, жодного рядка без `reply_to`, однакові секунди, `intent is None`).
  - Source: Seam (`Score`, `scores`).
  - Broken by: `timed_out` зарахований як правильний; рядки циклу з `reply_to` у `total`; перцентиль поза замірами;
    маршрутизатор правий на `intent is None`.

## Exit criterion
- `pytest` зелений: Seam 1–3, `test_I1_…`; запечатані — зелені.
- Прогін оператора (`EVAL_MODELS=<три моделі з рівнем> RUNS=3 uv run python scripts/eval_tools.py`) — таблиця; числа —
  у картці 776 і в escalations.md (OWNER-рішення лишається за власником). P-TOOLS-UK після прогону — «перевірено на
  написаних фразах»; на справжніх маминих — `unverified` (Deferred).
- Картка власнику: увімкнути `use_tools` мамі — який її акаунт (після рішення 776).

## Deferred to later slices
- Корпус зі справжніх маминих фраз (зараз — написані за журнеями) — trigger: власник дає 5–10 маминих фраз (картка F1).

## Open items requiring human decision (if any)
- Модель циклу (картка 776) і увімкнення для мами — власник.

## Critic notes (non-blocking)
- Раунд 1 (cold-reader): REVISE — межа виклику на сервері 15 с (клієнт), не 30: клієнт прогону — `main._genai_client`,
  `timed_out` — чиста функція в Seam 2. Нотатки: рівень міркування в `EVAL_MODELS` (N1); маршрутизатор — свій рядок
  (`kind`) (N2); `plain_*` на тих самих фразах (N3); `intent is None` — провал маршрутизатора (N4); `yes`/`edit`
  «щонайменше» (N5); I1 лише на рахованих рядках (N6); Q2 і Q1 — справжні причини (N7, N8); поправка S8 у f6 (N9);
  P-TOOLS-UK після прогону (N10).
