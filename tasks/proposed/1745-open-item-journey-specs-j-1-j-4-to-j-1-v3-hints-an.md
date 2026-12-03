# 1745 — Journey specs J-1…J-4 to J-1 v3: hints and the text field

Залежить від: —
Аудит потрібен: ні

## Що сталося
e2e/J-1…J-4.spec.ts (sealed, the journey tester's) still expect «Слухаю… Натисніть ➤, коли закінчите.» and «Перевірте текст і натисніть ➤ ще раз.»; slice basics-1127 (task 503) shipped J-1 v3's «Слухаю… Натисніть 🎤 чи ➤, коли закінчите.», «Перевірте текст, виправте, якщо треба. ➤ — надіслати, 🎤 — сказати знову.» and the field #draft as a textarea. The next journey_e2e.py operator-run will be red on that alone.

- Записано: 2026-12-03T14:49:10Z, агент
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
testing.py request <slice> --tester journey for J-1…J-4 against J-1 v3 (and J-2…J-4 where they speak through 🎤), before the next operator-run.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
