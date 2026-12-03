# 1738 — Брак тесту (overseer): AC-60 through the HTTP app: «перейменуй задачу купити бульбу» via app.say with the scripted rename {ask: new_title} → «Скажіть нову назву для «Купити бульбу».» with choices [«Скасувати»] and expires_i

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-ac-60-through-the-http-app-via-app-say-with-the-scripted-ren-335ec845

## Що сталося
Overseer прийняв юніт `rename-narrow-name|-|unit 1` (PASS, запит `20261202T230843Z-0b9918`) і знайшов брак тесту: AC-60 is tested only by calling the tool and actions.answer directly (b1, b10). The Exit criterion asks for it through the HTTP app. If the rename_name stage were serialized or answered wrongly at the route level (for example, labels() or reply_to accepted only for rename_text), today's tests would still pass Де: `tests/test_rename_narrow_name.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-12-02T23:11:14Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «AC-60 through the HTTP app: «перейменуй задачу купити бульбу» via app.say with the scripted rename {ask: new_title} → «Скажіть нову назву для «Купити бульбу».» with choices [«Скасувати»] and expires_in_s 600; then «купити картоплю» with reply_to → «Змінити назву «Купити бульбу» на «Купити картоплю»?», and no write»: тест червоніє на тому, що описано вище (AC-60 is tested only by calling the tool and actions.answer directly (b1, b10). The Exit criterion asks for it through the HTTP app. If the rename_name stage were serialized or answered wrongly at the route level (for example, labels() or reply_to accepted only for rename_text), today's tests would still pass), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
