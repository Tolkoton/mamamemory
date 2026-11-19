# 785 — Брак тесту (overseer): POST /auth/logout with a valid session of A, where the store raises on reading private/sign_out (SignOutReadFails from sign_out_world), asserts the answer is not a 303 to /auth/signed-out (it is the 5

Залежить від: —
Аудит потрібен: ні
Відкритий пункт: test-gap-post-auth-logout-with-a-valid-session-of-a-where-the-store-r-618aa10a

## Що сталося
Overseer прийняв юніт `-|-|unit 1` (PASS, запит `20261119T151953Z-98477d`) і знайшов брак тесту: A _logout whose _session_or_none catches every Exception: when the read fails it answers 303 «Ви вийшли.», removes the cookie on this phone and records nothing, so copies on other devices keep opening while she believes she signed out. I ran this mutant on a copy and tests/test_sign_out.py, _web.py and _disputed.py all pass (32 passed). Де: `tests/test_sign_out.py`. Вердикт — у ledger: `python3 .claude/hooks/journal.py show ledger`.

- Записано: 2026-11-19T15:25:39Z, overseer (overseer_verdict.py)
- Це пропозиція, а не задача в черзі: runner із `tasks/proposed/` нічого не бере. У роботу її ставить власник — файлом із цим номером в inbox.

## Що зробити
Дописати перевірку «POST /auth/logout with a valid session of A, where the store raises on reading private/sign_out (SignOutReadFails from sign_out_world), asserts the answer is not a 303 to /auth/signed-out (it is the 500 of every other failed read), sets no mm_session removal, and leaves no record. A second request with the same cookie, once the store works again, still opens / (nothing was revoked, and the page did not say «Ви вийшли.»).»: тест червоніє на тому, що описано вище (A _logout whose _session_or_none catches every Exception: when the read fails it answers 303 «Ви вийшли.», removes the cookie on this phone and records nothing, so copies on other devices keep opening while she believes she signed out. I ran this mutant on a copy and tests/test_sign_out.py, _web.py and _disputed.py all pass (32 passed).), і зелений на коді, як він є (покажи обидва прогони); код не міняти, якщо тест не знайде справжньої вади; швидкий набір тестів зелений.

## Готово, коли
Описане вище зроблено і перевірено, або на нього є відповідь власника.

## Питання до власника
