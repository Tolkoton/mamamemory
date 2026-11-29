# 1713 — Брак тесту (overseer): test_no_module_but_matching_carries_its_own_copy finds a whole-phrase normaliser by its shape: any function outside matching that returns ' '.join(re.sub(..., said.casefold()).split()). Checking only

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-test-no-module-but-matching-carries-its-own-copy-finds-a-who-a9325dec

## Що сталося
Overseer прийняв юніт `when-exits|-|unit 1` (PASS, запит `20261129T065042Z-195284`) і знайшов брак тесту: A new copy with a slightly different character class passes today's test, and the two normalisers drift apart again (the drift Seam 7 is there to prevent). Examples: r"[^\w\s']", or r"[^\w\s'ʼ]" without the ’. Де: `tests/test_one_normal.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-29T06:51:56Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «test_no_module_but_matching_carries_its_own_copy finds a whole-phrase normaliser by its shape: any function outside matching that returns ' '.join(re.sub(..., said.casefold()).split()). Checking only for the exact regex literal is not enough.»: тест червоніє на тому, що описано вище (A new copy with a slightly different character class passes today's test, and the two normalisers drift apart again (the drift Seam 7 is there to prevent). Examples: r"[^\w\s']", or r"[^\w\s'ʼ]" without the ’.), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника

## Стан 2026-11-29

Зроблено агентом у коміті `4fbe0c4`: `tests/test_one_normal.py` шукає копію нормалізації за формою (`" ".join(re.sub(…casefold()).split())`), не лише за точним шаблоном; тест `test_the_shape_check_sees_a_copy_with_another_class`. Цю пропозицію можна прибрати.
