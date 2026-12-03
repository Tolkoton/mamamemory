# 1737 — Брак тесту (overseer): test_I3 includes fillers separated from the rest by a free-standing «…» or «...» with spaces on both sides: «е-е … розказати Сему» and «розказати Сему … е-е» each give exactly «розказати Сему»

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-test-i3-includes-fillers-separated-from-the-rest-by-a-free-s-5f4e02ca

## Що сталося
Overseer прийняв юніт `rename-narrow-name|-|unit 1` (PASS, запит `20261202T230843Z-0b9918`) і знайшов брак тесту: Today _without_fillers keeps a free-standing ellipsis. «е-е … розказати Сему» gives «… розказати Сему», and «розказати Сему … е-е» gives «розказати Сему » with a trailing space. That space ends up in the title shown under S1's question. The contract's Seam 3 says the punctuation between the filler and the rest goes with it, and the I3 Domain lists «…» and «...», but no test tries the spaced form Де: `tests/test_rename_narrow_name.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-02T23:11:14Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «test_I3 includes fillers separated from the rest by a free-standing «…» or «...» with spaces on both sides: «е-е … розказати Сему» and «розказати Сему … е-е» each give exactly «розказати Сему»»: тест червоніє на тому, що описано вище (Today _without_fillers keeps a free-standing ellipsis. «е-е … розказати Сему» gives «… розказати Сему», and «розказати Сему … е-е» gives «розказати Сему » with a trailing space. That space ends up in the title shown under S1's question. The contract's Seam 3 says the punctuation between the filler and the rest goes with it, and the I3 Domain lists «…» and «...», but no test tries the spaced form), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
