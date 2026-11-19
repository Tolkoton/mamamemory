# Slice tools-all — F6 S7, driven by /feature-architect f6-tools — planning artifact

## Goal
Решта вмінь асистента — інструменти циклу під прапорцем `use_tools`: додати задачу, спланувати тиждень, нотатка до
справи, перекласти матеріал, що відомо про справу, «над чим працюю», «що я робила», «що ти вмієш». Разом з S1, S3, S4,
S6 інструменти покривають кожне значення `ROUTE_SCHEMA`, яке мама може сказати без питання на екрані (f6-tools S7).
Кожен з восьми нових інструментів кличе ту саму функцію, що й маршрутизація, з усією фразою мами — на них мама бачить
ту саму відповідь, що без прапорця. Вимірний сигнал: тести (той самий `Reply`, що дає `_dispatch` для того самого наміру); smoke на Flash —
кожна фраза корпусу кличе свій інструмент; прохід власника з прапорцем.

## Premise verified
- Функції вмінь беруть фразу мами цілою й самі її розбирають: `planning.start(session, text, …, week=…)`,
  `cases.add_note(session, text, message_id, …, deadline, clock)`, `cases.move_material(session, text, …, deadline,
  clock)`, `case_recall.recall(session, text, …)`, `cases.worklog.add(session, text, entry_id, …)`,
  `cases.worklog.answer(session, text, …)`, `assistant.guide_text(language)` — код (`assistant._dispatch`).
- Записи нотатки й «над чим працюю» мають ключ `message_id` (повтор не дублює) — код (`add_note`, `worklog.add`).
- Цикл повертає `None` на будь-який виняток інструмента, і тоді фраза йде маршрутизацією (S1, I2) — код.
- Flash (`gemini-3.8-flash`) обирає між ~15 оголошеннями — `unverified` на цих описах — smoke цього slice.

## Out of scope (deliberately)
- Відповіді на питання на екрані (`yes`, `no`, `not_needed`, `case_name`, `edit` під планом, уточнення) — лишаються
  шляхом `reply_to`, без циклу (f6-tools «Порядок маршрутизації» крок 1).
- `unsure` / `other` — інструменти не дають; фраза без інструмента йде маршрутизацією, як зараз (S1 Q1), зокрема
  двозначне «пані X просила …» → уточнення.
- Eval моделей і ввімкнення мамі — S8. Прибирання маршрутизатора — після S8 (не в F6).
- Нові вміння чи зміна відповідей вмінь.

## Seam (contract)
- `tools.ToolContext` += `clock: Callable[[], datetime] | None = None` (останнє поле); `handle_message` передає свій
  `clock`; інструменти беруть `context.clock or (lambda: context.now)`.
- Нові інструменти в `tools` (кожен без обов'язкових параметрів; `parameters_json_schema` = `{"type": "object",
  "properties": {}}`; `run` кличе функцію наміру з `context.text` цілою фразою й повертає `ToolResult(reply,
  reply.text)`), з тими самими аргументами, що `assistant._dispatch` для наміру, і `replace_asking=False`:
  - `tasks_add` → `planning.start(…, week=False)` (намір `new_task`);
  - `plan_week` → `planning.start(…, week=True)` (`plan_week`);
  - `case_note` → `cases.add_note(session, text, message_id or uuid4().hex, …, deadline, clock)` (`note`);
  - `case_move` → `cases.move_material(…, deadline, clock)` (`move`);
  - `case_recall` → `case_recall.recall(…)` (`recall`; він же пише `recall/last`, show-document);
  - `journal_working_on` → `cases.worklog.add(session, text, message_id or uuid4().hex, …)` (`working_on`);
  - `journal_ask` → `cases.worklog.answer(…)` (`work_question`);
  - `help` → `Reply(assistant.guide_text(access.language(session, store)))` (`help`); `assistant` імпортується
    всередині функції (`assistant` імпортує `tools` на рівні модуля — без циклу імпорту).
- Збій інструмента після часткового запису (виняток після збереження): цикл повертає `None`, фраза йде маршрутизацією
  ще раз (S1 I2). Прийнята різниця з «без прапорця» («Не вдалося…»): нотатка й журнал не дублюються (ключ
  `message_id`); `case_move`, що переклав і впав на описі, на повторі відповідає «Це вже в «Y».» — матеріал на місці.
- `TOOLS` = попередні (READ_TOOLS, tasks_delete, tasks_complete, calendar_delete, calendar_edit, tasks_edit,
  case_show_material) + `tasks_add, plan_week, case_note, case_move, case_recall, journal_working_on, journal_ask,
  help` у цьому порядку.
- Описи — англійською, з українськими прикладами фраз з тексту маршрутизатора (`_route_prompt`) і межами між
  сусідами: `tasks_add` ↔ `case_note` («додай задачу …» / «запиши до справи …, що …»); `case_recall` ↔ `journal_ask` ↔
  `calendar_list` («що ми знаємо про …» / «що я робила …» / «що в мене завтра?»); `case_move` ↔ `case_note`;
  `plan_week` ↔ `tasks_add`; `tasks_add` ↔ `tasks_list`. Опис `tasks_add` і `case_note`: фраза і про людину, і про дію
  («пані X просила …») — не викликати жодного (тоді уточнення маршрутизатора).
- `assistant.TOOLS_RULE` = «викликай інструмент, коли фраза просить одне з того, що вміють інструменти; коли фраза
  двозначна чи ні про що з цього — нічого не відповідай».
- Does NOT do: змін функцій вмінь, відповідей під питаннями, прапорця мамі.

## Decisions (with WHY)
- Q1: Інструмент передає функції всю фразу, без параметрів моделі. Чому: функції вже розбирають фразу (задачі,
  справа, матеріал) і їхні відповіді власник затвердив; параметри моделі дублювали б розбір і давали б іншу поведінку
  з прапорцем і без. Rejected: параметри (`title`, `case_name`) — найсильніше за: модель уже прочитала фразу, менше
  викликів; але два розбори розходяться, а S8 порівнює саме вибір наміру.
- Q2: Двозначне «про людину і дію» — без інструмента → маршрутизація → уточнення (`clarify`). Чому: уточнення —
  затверджена поведінка (clarify), і в циклі його немає. Rejected: окремий інструмент «спитати» — найсильніше за: усе в
  циклі; але це новий вид питання й новий шлях кнопок.
- Q3: `help` як інструмент, хоч є кнопка «Що я вмію». Чому: «що ти вмієш?» словами — значення `ROUTE_SCHEMA`. Rejected:
  лишити маршрутизації — найсильніше за: на одне оголошення менше; але S8 вимірює покриття всіх значень.

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: та сама відповідь** — для кожного з восьми інструментів: той самий фейковий стан і модель-фейк, відповідь
  `tool.run(context, {})` дорівнює відповіді `handle_message` без прапорця на ту саму фразу з тим самим наміром
  маршрутизатора (а не лише «повернув щось»); записи в сховищі однакові (нотатка, журнал, чернетка плану).
- **Seam 2: через цикл** — з прапорцем фейк моделі циклу кличе інструмент → `handle_message` повертає його `Reply`,
  маршрутизатор не викликається; `message_id` повідомлення доходить до нотатки й журналу (ключ запису); `clock` з
  `handle_message` доходить до `add_note` / `move_material`.
- **Seam 2a: збій після запису** — `cases.add_note` фейково падає після збереження матеріалу лише на першому виклику; `handle_message` з
  прапорцем → маршрутизація → у сховищі один матеріал з ключем `message_id`.
- **Seam 3: реєстр** — `TOOLS` у порядку Seam; кожне нове оголошення має порожні `properties` і не має `required`;
  `TOOLS_RULE` дослівно в системі циклу.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — Для кожного з восьми нових інструментів відповідь і записи такі самі, як у маршрутизації того самого наміру
  на ту саму фразу.
  - Domain: будь-яка фраза, будь-який стан акаунта (порожній, з чернеткою плану, зі справами й матеріалами, з
    журналом), будь-який заданий `message_id` (HTTP задає завжди, `app.py`); без `message_id` — рівні з точністю до
    створеного ключа матеріалу чи запису і `Question.id`.
  - Source: Seam («з тими самими аргументами, що `assistant._dispatch`»); Q1; f6-tools «їх не ламає».
  - Broken by: інструмент, що передає модельний параметр замість фрази; `replace_asking=True`; новий `uuid` замість
    `message_id`.
- **I2** — Без прапорця `use_tools` жоден новий інструмент не викликається і відповідь `handle_message` та сама, що до
  slice.
  - Domain: будь-яка фраза, будь-який `reply_to`.
  - Source: tools-loop I1.
  - Broken by: виклик інструментів поза циклом.

## Exit criterion
- `pytest` зелений: Seam 1–3, `test_I1_…`, `test_I2_…`; запечатані — зелені (supersede: тести, що фіксують `TOOLS` чи
  `TOOLS_RULE`); `node --test` зелений.
- Smoke `scripts/smoke_tools_all.py` (Сонько, Vertex `eu`, Flash, усі `TOOLS` оголошено, `run` записує виклик):
  «додай задачу купити хліб» → `tasks_add`; «сплануй мені тиждень» → `plan_week`; «запиши до пані Шмідт, що в неї
  алергія на пеніцилін» → `case_note`; «нотатку про Шмідт перенеси в Мюллер» → `case_move`; «що ми знаємо про пані
  Шмідт?» → `case_recall`; «зараз працюю над звітом для каси» → `journal_working_on`; «що я робила вчора?» →
  `journal_ask`; «що ти вмієш?» → `help`; «що в мене завтра?» → `calendar_list(tomorrow)`; «покажи мені сам документ»
  → `case_show_material`; «видали задачу купити ліки» → `tasks_delete`; «ну не знаю» → без інструмента; «пані Шмідт
  просила передзвонити» → без інструмента (Q2: далі маршрутизатор — уточнення). PASS — 13 з 13, жоден виклик не впав.
  Старі smoke, що чекали «без інструмента» для фраз, які тепер мають інструмент, — оновлено (`smoke_tools_loop.py`,
  `smoke_confirm_core.py`, `smoke_show_document.py`).
- Викладка Соньком; прохід власника — картка (фрази зі smoke на телефоні з прапорцем, відповіді ті самі, що були).

## Deferred to later slices
- Eval і ввімкнення мамі; прибирання маршрутизатора — S8 / після F6.
- Зайвий виклик циклу перед маршрутизацією для двозначних фраз — trigger: затримка в eval S8.

## Open items requiring human decision (if any)
- (немає)

## Critic notes (non-blocking)
- Раунд 2 (cold-reader): BLOCKING — I1 без `message_id`; «Domain» звужено (з точністю до ключа й `Question.id`).
  Нотатки: Seam 2a — збій лише першого виклику (виправлено); різниця `case_move` після збою — записано в escalations.md
  до S8; кривий аргумент від Flash → `_valid` → маршрутизація (дивитися першим, якщо smoke впаде).
- Раунд 1 (cold-reader): BLOCKING — smoke не перевіряв Q2; додано «пані Шмідт просила передзвонити» → без
  інструмента (13 з 13). Нотатки виправлено: імпорт `assistant` у функції; збій після запису (Seam, Seam 2a);
  `smoke_tools_loop.py` в оновлених; мета — про вісім нових інструментів.
