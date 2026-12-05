# Відгук 001 — 🎤 ➤ ＋ зникають, коли розмова довга
Цитата: 2026-11-27, сесія Claude Code session_01HA8WxjJvddadCBycPQNMsu, повідомлення власника агентові: «Так, значить, пару нюансів, які я вже викупив. Значить, по-перше, сам мікрофон пропадає, тобто він має завжди бути видимий внизу. Якось запінити його, бо текст текстом, а мікрофон має бути. Ну, ті три основні кнопки. І наступне... А, мама хоче чоловічий голос. І що ще? Що ти хочеш? То можна сказати, що ти хочеш. Що там ще мало бути? А, і коли натискаєш мікрофон другий раз, бажано, щоб подача тексту, ну, типу, щоб коли людина закінчила розмову і натиснула на мікрофон, щоб це спрацювало як кінець транскрипції.»
Спостереження: кнопки 🎤 ➤ ＋ стоять у кінці сторінки під розмовою; коли розмова довша за екран, вони їдуть угору з текстом, і мама не бачить мікрофона. Власник: три кнопки мають бути завжди видимі внизу екрана («запінити»).
Journey: J-1
Крок: 2
Клас: стан
Обсяг: усі
Severity: 3 (частота — кожна розмова, довша за екран, тобто майже кожна; вплив — головна кнопка 🎤 зникає; стійкість — щоразу, доки не прокрутити вниз)
J до: v2
Тест: src/mamamemory/web/controls_pinned.test.js
Корпус: —
Картка: .engine/journeys/walks/j-1.md

Стан: закрито
Виправлено: ba8f75c · Cloud Run `mamamemory-00077-5v2` (робочий, 100% трафіку); walker `mamamemory-walker-00028-cud` (тег basics-ba8f75c)
Перевірено: 2026-12-03, Сонько — оператор власника: /home/lao/sonko/done/2026-12-03-mamamemory-basics-1127-deploy-2.md (4 passed), .engine/artifacts/basics-1127/
Випадок: scripts/check_basics_1127.spec.ts
## Ті самі місця
| Стан | Та сама вада? | Доказ |
|---|---|---|
| J-1 S1 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-1 S2 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-1 S3 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-1 S4 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-1 S5 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-1 S6 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-1 S12 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-1 S7 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-1 S8 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-1 S9 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-1 S10 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-1 S11 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-2 S1 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-2 S2 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-2 S3 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-2 S4 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-2 S5 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-2 S6 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-2 S7 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-2 S8 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-2 S9 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-2 S11 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-2 S13 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-2 S10 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-2 S15 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-2 S16 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-2 S14 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-3 S1 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-3 S2 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-3 S3 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-3 S4 | ні | документ на весь екран — `#viewer` `position: fixed; inset: 0` поверх усього (index.html:28) за задумом J-3 S4; вихід — «✕», не 🎤 |
| J-3 S5 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-3 S6 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-3 S11 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-3 S8 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-3 S9 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-3 S10 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-3 S7 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-4 S1 | так | сторінка розмови: `.controls` (index.html:69) іде в потоці `<main>` після `#conversation`, без `position: sticky/fixed` (index.html:43) — довша за екран розмова відсуває 🎤 ➤ ＋ за край |
| J-4 S2 | ні | екрани Google, не застосунку (J-4 S2) |
| J-4 S3 | ні | окрема сторінка входу чи виходу з самою кнопкою «Увійти», без 🎤 (http/app.py:51-63, :757) |
| J-4 S4 | ні | окрема сторінка входу чи виходу з самою кнопкою «Увійти», без 🎤 (http/app.py:51-63, :757) |
| J-4 S5 | ні | вікно «Вийти з акаунта …?» поверх розмови (`#sign-out-window` fixed, index.html:34), лише натиском за задумом J-4 S5 |
| J-4 S6 | ні | окрема сторінка входу чи виходу з самою кнопкою «Увійти», без 🎤 (http/app.py:51-63, :757) |
| J-4 S7 | ні | окрема сторінка входу чи виходу з самою кнопкою «Увійти», без 🎤 (http/app.py:51-63, :757) |
| J-4 S8 | ні | окрема сторінка входу чи виходу з самою кнопкою «Увійти», без 🎤 (http/app.py:51-63, :757) |
| J-1 S13 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-1 S14 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-2 S17 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-2 S18 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-3 S12 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-3 S13 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-3 S14 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-5 S1 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-5 S2 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-5 S3 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-5 S4 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-5 S5 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-5 S6 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-5 S7 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-5 S8 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-5 S9 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-5 S10 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-5 S11 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-5 S12 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-5 S13 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-6 S1 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-6 S2 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-6 S3 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-6 S4 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-6 S5 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-6 S6 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-6 S7 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-6 S8 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-6 S9 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-6 S10 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |
| J-6 S11 | так | та сама сторінка розмови (index.html): до ba8f75c `.controls` ішли в потоці під `#conversation`, без sticky — у довгій розмові 🎤 ➤ ＋ їхали вгору; стан додано в journey пізніше, сторінка та сама |

## Що зроблено
1) J-1 v3: S1 «🎤 ➤ ＋ (завжди внизу екрана …)», крок 1, AC-10 — нова видима поведінка, на печатку власникові.
2) Зроблено: поле й 🎤 ➤ ＋ прибито внизу, «Що я вмію» — угорі, найновіша відповідь — між ними; рядок картки задач більше не ширший за екран (через нього прибитий низ виїжджав з виду). slice basics-1127 (задача 503), коміт `ba8f75c`, викладено 2026-12-03: робочий `mamamemory-00077-5v2`; перевірка `scripts/check_basics_1127.spec.ts` на тегу `basics-ba8f75c` — 4 passed (`~/sonko/done/2026-12-03-mamamemory-basics-1127-deploy-2.md`), знімки `.engine/artifacts/basics-1127/`.
- 2026-12-05: закрито за перевіркою Сонька 2026-12-03 на `mamamemory-00077-5v2` (`scripts/check_basics_1127.spec.ts`, 4 passed); тест на клас — `src/mamamemory/web/controls_pinned.test.js`. Картки прогулянки J-1 ще немає: `owner_walk.py walk-card j-1` чекає, доки щось на J-1 пройде `testing.py journey-close` на викладеній ревізії.
