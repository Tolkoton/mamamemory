"""Інструменти моделі розмови: свій `guide()` і списки `TOOLS` модулів (поки — «Працюю над», картка 15, і
Папки, картка 16).

Джерело: docs/architecture.md — 2.7 «Розмова» (таблиця інструментів, рядок `guide()`), «Спільні домовленості»
(«Інструмент для моделі»); docs/essence.md — E-16; основа — `help` у `src/mamamemory/tools.py` і `_shown` у
`src/mamamemory/lead.py` гілки `backup/before-rewrite-2026-12-17`. Опис `guide` — за карткою 13.
"""

from typing import Any

from mamamemory.folders import tools as folder_tools
from mamamemory.models.gemini import Ctx, Tool
from mamamemory.talk.turn import guide_item
from mamamemory.work import tools as work_tools

NO_ARGS: dict[str, Any] = {"type": "object", "properties": {}}


def _shown(ctx: Ctx, item: dict[str, Any], title: str) -> dict[str, Any]:
    """Елемент іде в `items` ходу, а моделі — лише що людині показано (старий `_shown`)."""
    ctx.items.append(item)
    return {"shown_to_user": title}


def _guide(ctx: Ctx, args: dict[str, Any]) -> dict[str, Any]:
    return _shown(ctx, guide_item(), "Що я вмію")


guide = Tool(
    "guide",
    "Розгорнути людині «Що я вмію» — що вміє застосунок. Для «що ти вмієш?», «як з тобою працювати?», «допоможи».",
    NO_ARGS,
    _guide,
)

OWN: list[Tool] = [guide]
TOOLS: list[Tool] = [*OWN, *work_tools.TOOLS, *folder_tools.TOOLS]
"""Усі інструменти моделі розмови: свої й `TOOLS` модулів (картки модулів дописують сюди свої списки)."""
BY_NAME: dict[str, Tool] = {tool.name: tool for tool in TOOLS}
