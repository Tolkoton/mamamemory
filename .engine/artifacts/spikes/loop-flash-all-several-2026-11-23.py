"""Premise spike 4 of slice loop-flash-all (2026-11-23). Spike 3: the candidate header («all») made Vertex
answer ServerError on «перенеси їх усі» / «перенеси обидві» in 23 of 40 calls (the server's header: 0 of 20),
and the header narrowed to deleting and marking broke «видали його» after a list (6/10). Two more candidates:
«sev» — the server's header as it is, and the rule for «їх усі» in the description of the three tools that
take other_titles; «all2» — the candidate header with moving several named as ambiguous. Each on the eval's
8 loop cases with exchanges and the three phrases of spike 3.

    RUNS=10 GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu \
        uv run python .engine/artifacts/spikes/loop-flash-all-several-2026-11-23.py
"""

import dataclasses
import importlib.util
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mamamemory import dataset, eval_run, recent, tools

REPO = Path(__file__).resolve().parents[3]
CURRENT = recent.HEADER
ALL2 = (
    "Останні обміни розмови (найстаріший перший). «Це», «його», «той» — про задачу чи подію з "
    "найновішого обміну, де щось названо (її фраза так само, як твоя відповідь). «Першу», «другу», "
    "«останню» — за порядком у тому обміні; «їх усі», «усі», «обидві» — кожна, названа там: перша — "
    "title, решта — other_titles (кілька за раз уміють лише видалення й позначення виконаною; перенести "
    "чи змінити кілька за раз — фраза двозначна). Якщо в тому обміні названо кілька, а фраза не каже, "
    "котру, і не каже, що всі, чи в обмінах не названо нічого — фраза двозначна: не викликай інструмент."
)
ALL_OF_LIST = (
    " After a list in the recent exchanges, «їх усі», «усі», «обидві» mean every task named in it: "
    "the first goes to title, the rest to other_titles."
)
SEVERAL_TOOLS = ("tasks_delete", "tasks_complete", "calendar_delete")

BOTH = {"*": ["мило", "asxsa"]}
NEW: list[tuple[str, str, dict[str, Any]]] = [
    ("move-all", "перенеси їх усі на п'ятницю", {"no_tool": True}),
    ("move-both", "перенеси обидві на завтра", {"no_tool": True}),
    ("mark-all", "познач їх усі виконаними", {"tool": "tasks_complete", "args_contain": BOTH}),
]


def _client_maker() -> Callable[[Any], Any]:
    spec = importlib.util.spec_from_file_location("eval_run_script", REPO / "scripts" / "eval_run.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    maker: Callable[[Any], Any] = module.__dict__["_client"]
    return maker


def _with_rule(listed: list[tools.Tool]) -> list[tools.Tool]:
    return [
        dataclasses.replace(t, description=t.description + ALL_OF_LIST) if t.name in SEVERAL_TOOLS else t
        for t in listed
    ]


def main() -> int:
    runs = int(os.environ.get("RUNS", "10"))
    seed = [
        c for c in dataset.load(dataset.seed_paths(REPO)) if c.kind == "loop" and c.input.get("exchanges")
    ]
    base = next(c for c in seed if c.id == "list-then-all")
    new = [dataclasses.replace(base, id=name, phrase=text, expect=expect) for name, text, expect in NEW]
    config = eval_run._config(os.environ)
    make = _client_maker()
    ai = eval_run.WatchingAI(lambda: make(config), config)
    served = list(tools.TOOLS)
    print(f"model={config.models['tools'].model} runs={runs}")
    for variant in os.environ.get("VARIANTS", "sev,all2").split(","):
        recent.HEADER = ALL2 if variant == "all2" else CURRENT
        tools.TOOLS = _with_rule(served) if variant == "sev" else served
        for case in new + seed:
            outcomes = [eval_run.replay(case, ai, config) for _ in range(runs)]
            ok = [o for o in outcomes if o.error is None]
            k = sum(1 for o in ok if eval_run.right(case, o))
            wrong = [o.got for o in ok if not eval_run.right(case, o)]
            errors = sorted({str(o.error) for o in outcomes if o.error is not None})
            print(
                f"{variant:6} {case.id:20} {k}/{len(ok)} збоїв {runs - len(ok)} {errors or ''} {wrong or ''}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
