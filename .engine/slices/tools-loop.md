# Slice tools-loop — F6 S1 (TRACER BULLET), driven by /feature-architect f6-tools — planning artifact

## Goal
Цикл інструментів Gemini (function calling) і перші два інструменти читання — `calendar_list` і `tasks_list` — під
прапорцем акаунта `use_tools`. З прапорцем фраза без питання на екрані йде спершу в цикл: модель викликає інструмент,
і мама бачить ту саму картку, що й зараз (J-1#AC-2, J-1#AC-3, J-1#AC-8); якщо модель не викликала жодного
інструмента — далі чинна маршрутизація, без змін поведінки. Без прапорця — усе як було. Вимірний сигнал: тести; smoke
на справжніх моделях (Flash-Lite і Flash) на фразах J-1; прохід власника на розгорнутій ревізії з прапорцем на його
акаунті.

## Premise verified
- P-TOOLS-SDK (google-genai 2.34.0, Vertex `eu`: `types.Tool(function_declarations=[FunctionDeclaration(name,
  description, parameters_json_schema)])`, `ToolConfig(function_calling_config=FunctionCallingConfig(mode=AUTO))`,
  `AutomaticFunctionCallingConfig(disable=True)`, відповідь `Part(function_response=FunctionResponse(id, name,
  response))`, контент моделі додається незмінним — thought signatures) — документація (`docs/tools-research.md` §1),
  `unverified` на наших моделях — smoke цього slice.
- `planning.schedule.show(session, text, …)` бере період з тексту (`period`): «сьогодні» → today, «завтра» →
  tomorrow, «цей тиждень» → week, «наступний тиждень» → next_week; `schedule.tasks` — список задач (agenda-card,
  tasks-list) — код.
- Дедлайн запиту — `handle_message` (`request_timeout_s − 2 × call_timeout_s`) — код.

## Out of scope (deliberately)
- інструменти змін і видалень (S3), документи (S5), решта вмінь як інструменти (S6), eval і вибір моделі (S7);
- зміна відповідей на питання на екрані (`reply_to`) — з прапорцем і без ідуть як зараз;
- ввімкнення прапорця мамі.

## Seam (contract)
- `config.DEFAULT_MODELS["tools"] = ModelChoice("gemini-3.5-flash-lite")`, `thinking_level` — найнижчий, що
  приймає модель (як інші виклики Flash-Lite); eval S7 може змінити.
- Новий модуль `mamamemory.tools`:
  - `ToolContext` (frozen): `session, text, now, deadline, store, calendar, ai, config, message_id, pending_action`
    (`pending_action` — `None` у цьому slice).
  - `ToolResult(reply: Reply | None, summary: str)` (frozen): `reply` — коли є, показується мамі як є і цикл
    закінчується; `summary` — текст для моделі.
  - `Tool(name, description, parameters_json_schema: dict, run: Callable[[ToolContext, dict], ToolResult])` (frozen).
  - `calendar_list`: `parameters_json_schema` = `{period: enum ["today","tomorrow","week","next_week"]}` (обов'язкове); `run` →
    `schedule.show` з текстом «сьогодні» / «завтра» / «цей тиждень» / «наступний тиждень» → `ToolResult(reply, reply.text)`.
  - `tasks_list`: без параметрів; `run` → `schedule.tasks` → `ToolResult(reply, reply.text)`.
  - `READ_TOOLS = [calendar_list, tasks_list]`. Назви й описи — англійською, з українськими прикладами фраз; опис
    `calendar_list` каже, що «які плани?» без періоду — `today`; `tasks_list` — «які в мене задачі?», «що в списку
    справ?».
- `AI.run_tools(task_type, system, user_text, tools, context, *, max_steps=4) -> Reply | None`:
  кожен крок — `generate_content` з оголошеннями `tools`, режимом `AUTO`, automatic function calling вимкнено, без
  `response_json_schema`; виклики функцій виконуються по черзі (`tool.run(context, args)`); перший `ToolResult` з
  `reply` — повертається одразу; інакше відповіді функцій (з `id` і `name` виклику) додаються одним `Content` і крок
  повторюється. Повертає `None`, коли: модель відповіла текстом без виклику; невідома назва функції; аргументи не за
  схемою (невідоме значення enum, бракує обов'язкового); `max_steps` вичерпано; `context.deadline` минув; будь-який
  виняток моделі чи інструмента (у журнал — лише назва інструмента й тип помилки, C1).
- `assistant.handle_message`: прапорець — `store.get(account, "settings/use_tools")` з `{"on": true}`; помилка читання —
  як без прапорця; з прапорцем і коли **вхідний** `reply_to` (з запиту, до будь-якої обробки) — `None` — спершу `ai.run_tools("tools", system, text, READ_TOOLS, context)`; не `None` — це відповідь; `None` —
  далі як зараз (маршрутизація). `system` — українською: роль асистента, «зараз» і зона календаря, правило «викликай
  інструмент, лише коли фраза про календар чи список задач; інакше нічого не відповідай».
  Вхідний `reply_to` не `None` (зокрема відмовлена коротка відповідь чи уточнення) — шлях як зараз, без циклу.
- Does NOT do: змін, видалень, документів; змін шляху з `reply_to`; прапорця мамі.

## Decisions (with WHY)
- Q1: «Модель не викликала інструмент» → чинна маршрутизація, а не відповідь моделі текстом. Чому: у S1 інструментів
  лише два; решта вмінь (додати задачу, справи) мусить працювати як зараз (F6 «їх не ламає»). Rejected: показувати текст
  моделі — найсильніше за: природніше; але «додай задачу» дістала б балачку замість задачі.
- Q2: Інструменти читання термінальні — їхня `Reply` (картка) показується як є, без переписування моделлю. Чому: картка
  й 🔊 уже такі, як власник затвердив (agenda-card); модель не вигадає подій. Rejected: модель переказує результат —
  найсильніше за: гнучкість; але другий виклик моделі й ризик вигадки.
- Q3: Прапорець під акаунтом, не глобальний. Чому: власник пробує сам, мама — після eval (f6-tools).

## Hardest seams (test-confidence points — distinct from the contract Seam above)
- **Seam 1: цикл** — фейковий клієнт моделі: виклик `calendar_list(period="week")` → картка тижня, рівно один виклик
  моделі; текст без виклику → `None`; невідома функція / `period="month"` → `None`; два кроки (перший виклик повертає
  `ToolResult` без `reply`) → друга відповідь моделі отримує відповідь функції з тим самим `id` і `name`, і контент моделі
  першого кроку незмінним; `max_steps` → `None`; дедлайн → `None`; виняток інструмента → `None`, у журналі лише назва й
  тип.
- **Seam 2: прапорець** — без `settings/use_tools` і коли читання прапорця падає — модель інструментів не викликається,
  відповідь та сама, що зараз; з прапорцем і `reply_to` — теж, зокрема відмовлена коротка відповідь («що в мене
  завтра?» під питанням важливості — `dismiss_asking` і маршрутизація, як зараз); з прапорцем без `reply_to`: інструмент → картка; `None` → маршрутизація, як зараз.
- **Seam 3: інструменти** — `calendar_list` для кожного з чотирьох `period` дає той самий `Reply`, що `schedule.show` з
  відповідною фразою; `tasks_list` — той самий, що `schedule.tasks`.

## Invariants (rules that hold for every input in the stated domain)
- **I1** — Без прапорця `use_tools` відповідь `handle_message` не залежить від цього slice: модель інструментів не
  викликається.
  - Domain: будь-яка фраза, будь-який `reply_to`, будь-який стан акаунта без `settings/use_tools`, з `{"on": false}`
    чи з помилкою читання.
  - Source: f6-tools Build parameters («вмикається прапорцем `use_tools`»); Seam.
  - Broken by: цикл інструментів для мами до eval.
- **I2** — `run_tools` повертає або `Reply` інструмента, або `None`; ніколи не виняток і ніколи не текст моделі.
  - Domain: будь-яка відповідь моделі (текст, виклики, невідомі функції, кривий JSON аргументів, порожня), будь-який
    виняток моделі чи інструмента, будь-який дедлайн.
  - Source: Seam (`AI.run_tools`); Q1.
  - Broken by: мама бачить «Internal Server Error» чи балачку моделі замість задачі.

## Exit criterion
- `pytest` зелений: Seam 1–3, `test_I1_…`, `test_I2_…`; усі запечатані — зелені.
- Smoke `scripts/smoke_tools_loop.py` (Сонько, справжні моделі `eu`, фейковий календар без входу в Google): для
  Flash-Lite і для Flash — «що в мене на цей тиждень?» → `calendar_list(week)`, «що в мене завтра?» →
  `calendar_list(tomorrow)`, «які плани?» → `calendar_list(today)`, «які в мене задачі?» → `tasks_list`, «що в списку
  справ?» → `tasks_list`, «додай задачу купити хліб» → без інструмента (`None`), «що ми знаємо про пані Шмідт?» → без
  інструмента; виводить, скільки з 7 правильно для кожної моделі (не поріг — число для S7). PASS — коли Flash-Lite чи
  Flash має 7 з 7 і жоден виклик не впав винятком (кожна фраза J-1#AC-2, AC-3, AC-8 мусить пройти — не поріг якості).
- Викладка Соньком; Сонько ставить `settings/use_tools {"on": true}` на акаунт власника; прохід власника — картка
  (J-1 на телефоні з прапорцем).

## Deferred to later slices
- Інструменти змін (S3), документи (S5), решта (S6), eval і вмикання мамі (S7).
- `assistant.answer_pending` і крок 3 порядку маршрутизації (не відповідь — питання знімається, фраза в цикл) — S3;
  trigger: план S3.
- Зайвий виклик моделі на кожну фразу без інструмента під прапорцем — trigger: число затримки в eval S7.

## Open items requiring human decision (if any)
- (немає — f6-tools)

## Critic notes (non-blocking)
- (порожньо)
