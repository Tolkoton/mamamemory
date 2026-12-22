"""Інструменти папок для моделі розмови: поки — `folder_create(name)`.

Джерело: docs/architecture.md — 2.7 (таблиця інструментів: `folder_create(name)` — питання «Створити папку «…»?»,
Папки → Згода), 2.8, «Спільні домовленості» («Інструмент для моделі»: інструмент не створює папку — він повертає
питання Згоди), абзац під таблицею slice 3 (інструмент сам нічого не пише й Згоди не імпортує); docs/essence.md —
E-50; опис — з картки 16.

Нічого не пише; `gate` не імпортує: опис питання будує й зберігає Розмова через `gate/questions.py`.
"""

from typing import Any

from mamamemory.folders import named
from mamamemory.models.gemini import Ctx, Tool

CREATE = "folder_create"


def _create(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    name = str(args.get("name") or "").strip()
    if not name:
        return {"error": "немає назви папки"}
    if named(ctx.account, name) is not None:
        return {"error": f"папка «{name}» вже є"}
    return {"question": {"op": CREATE, "title": name}}


folder_create = Tool(
    CREATE,
    "Запропонувати нову папку: застосунок сам спитає «Створити папку «…»?» і створить лише після «так». "
    "Для «зроби папку», «створи папку», «заведи папку».",
    {
        "type": "object",
        "properties": {"name": {"type": "string", "description": "назва нової папки"}},
        "required": ["name"],
    },
    _create,
)

TOOLS: list[Tool] = [folder_create]
