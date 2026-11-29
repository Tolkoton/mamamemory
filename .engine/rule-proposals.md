# Rule proposals

Candidates for the standing rules. Never loaded into the persistent context; the ones the owner approves are promoted into `.engine/rules.md`.

## RP-01b5eccd — 2026-11-29 — PROPOSED
- Rule: Технічні зауваження критиків і свіжих читачів (REVISE, третій поспіль, запобіжник четвертого кола) агент закриває сам: виправляє, кличе нового свіжого читача, печатає на PASS — без картки власникові. Власникові — лише поведінка, яку бачить мама, пороги й двері без вороття.
- Why: Власник 2026-11-28 після карток 1701, 1707, 1711: «Ясно, що я хочу, щоб ти закривав технічні зауваження. Ти є технічний чоловік тут у нас. Розумієш, це твоя робота. Чому ти постійно мене це питаєш?»
- From: lesson #01b5eccd (escalation, redraw-all, 2026-11-28)
- Overseer recommends: так — власник уже сказав це дослівно; правило знімає з нього карток-питань про технічне
- Status: PROPOSED (the owner decides: the question is in tasks/blocked/; only the owner's «так» lets `lesson_queue.py promote` through)

## RP-8330cadc — 2026-11-29 — PROPOSED
- Rule: Фейк моделі в тесті відповідає так, як справжня модель відповіла на ту саму підказку: відповідь фейка для фрази мами береться з прогону справжньої моделі (спайк чи eval), а не придумана.
- Why: Bug 001: тести when-exits давали parse_when на «не знаю» «без дня й години», а справжня модель при відомому дні повертала той самий день — питання про годину повторювалось без кінця на робочому сервісі, жоден тест цього не бачив.
- From: lesson #8330cadc (agent, 001-hour-question-loop, 2026-11-29)
- Overseer recommends: так — дешево (одна спайкова фраза на нову відповідь фейка), і ловить саме цей клас: тест зелений на вигаданій відповіді, а мама застрягає на справжній.
- Status: PROPOSED (the owner decides: the question is in tasks/blocked/; only the owner's «так» lets `lesson_queue.py promote` through)
