# Feature f12-model-leads — розмову веде модель, «так» тримає код — decomposition

Задача 504 (`tasks/done/504-model-leads-in-product/`), режим «конвеєр». Функція з одного slice-а. Цей артефакт
записано 2026-12-05, уже після збірки й викладки: декомпозиція тут одна й тривіальна, тож рішення окремо від
контракту не ухвалювалось. Усі рішення, критик і печатка — у контракті `.engine/slices/model-leads.md`
(запечатано, `.claude/state/contracts/model-leads.sha256`). Цей файл їх не повторює й нових не додає.

## Goal
Розмову в продукті веде одна модель (`gemini-4-hydrogen`, роздуми `low`) з інструментами, як в ескізі 502
(`.engine/sketches/model-leads.md`). Код тримає «так» людини перед кожним записом у Google Calendar і Tasks, а після
запису читає з Google, що справді записано. Мірило — `scripts/real_eval.py` на наборі задачі 501: було 33 з 61.

## Acceptance criteria (дослівно з задачі 504, слова власника 2026-12-03: «Я погоджуюсь зі всіма пропозиціями.»)
- AC1. Модель веде розмову з інструментами; код тримає «так» (п. 1).
- AC2. Підсумок після запису читається з Google (п. 2).
- AC3. Списки й план дня — картками (п. 3); екран без змін (п. 4).
- AC4. Старий шлях прибрано з продукту, коли новий дає не менше (п. 5).
- AC5. Не нижче 50 з 61 у кожному з трьох прогонів і на викладеній ревізії; жодного запису без «так» (п. 6, 7).

## Premises verified
- P1–P3 — у контракті slice-а, розділ «Premise verified» (прогін ескізу, round-trip історії, емулятор).

## Out of scope (deliberately)
- Видалення коду старого шляху — окремо: `tasks/proposed/1752-open-item-model-leads-old-path-removal.md`.
- Екран, нові випадки в набір, нові версії journeys — заборонені задачею.

## Звірка з цілями
- служить: G1, G3 (розуміння фраз мами), C2 (Google — джерело правди: підсумок з Google).
- зсуває: P1 (дешевизна понад швидкість) — репліка дорожча й повільніша; прийнято відповіддю власника 2026-12-03.

## Slices (the DAG)
- **S1 model-leads** — delivers: `mamamemory.lead.turn` / `lead.confirm`, `AI.lead_step`, модель `lead`,
  маршрут `assistant` → `lead.turn` (крім питань документів, дії, справи), `/api/plan/confirm` для планів `lead-…`,
  облік токенів у `real_eval` · contract: `.engine/slices/model-leads.md` (sealed) · depends on: — · block: loop ·
  **TRACER BULLET**

## Integration exit criterion
Виконано 2026-12-05. Смоук на walker-ревізії `mamamemory-walker-00029-zer` дав `SMOKE PASSED 56dc2de`
(`.engine/artifacts/smoke/model-leads-2026-12-05.txt`). Робоча ревізія `mamamemory-00079-krz` на 100% трафіку. Прогін
`real_eval` на коді викладеної ревізії дав 52 з 61 (`real-20261205T012741Z-56dc2de.json`).

## Deferred to later features
- Видалення старого шляху (див. вище); кешування контексту Vertex — trigger: середня ціна репліки понад $0.03.

## Open items requiring human decision (if any)
- (немає; відгук 005 закривається перевіркою власника на викладеній ревізії)
