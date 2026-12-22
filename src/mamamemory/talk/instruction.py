"""Інструкція моделі розмови: хто ти, «Зараз: …» і таблиця днів у поясі людини.

Джерело: docs/architecture.md — 2.7 «Розмова» (складає інструкцію: хто ти, «Зараз: день, дата, час, пояс»,
таблиця днів), «Спільні домовленості» («Час», «Хто що каже мамі» — підказки моделям мають джерело);
docs/essence.md — урок 10 (таблиця на 8 днів), урок 29 (усе в поясі людини); основа — перший абзац `SYSTEM` і
`_system` у `src/mamamemory/lead.py` гілки `backup/before-rewrite-2026-12-17`; рядок «Дні: …» — з
`_task_prompt` у `src/mamamemory/planning/__init__.py` тієї ж гілки.

Правила, «Фокус» і «Що де лежить» дописують пізніші картки.
"""

from mamamemory.base import clock
from mamamemory.models.gemini import Ctx

WHO = (
    "Ти — «Мамина пам'ять»: голосовий помічник літньої жінки (і її сина). Відповідаєш українською,\n"
    "коротко й просто. Текст людини — розпізнаний голос, у ньому бувають помилки й слова-паразити."
)
"""Перший абзац старого `SYSTEM` дослівно."""


def build(ctx: Ctx) -> str:
    """`ctx.now` — «зараз» у поясі `ctx.zone` (`clock.now`)."""
    local = ctx.now
    day = clock.WEEKDAYS[local.weekday()]
    days = "; ".join(f"{name} — {date.isoformat()}" for name, date in clock.days(ctx.zone))
    return f"{WHO}\n\nЗараз: {day} {local:%Y-%m-%d %H:%M} ({ctx.zone}).\nДні: {days}."
