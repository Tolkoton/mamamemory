"""Premise spike 3 of slice loop-flash-all (2026-11-23), asked by the critic: with «їх усі» declared not
ambiguous, does Flash 3.8 move only one of two tasks (`tasks_edit` / `calendar_edit` take one title) after
a list of two — «aSXSA» silently skipped? Three phrases on the `list-then-all` input, under the server's
header («current»), the candidate («all») and the candidate narrowed to deleting and marking done
(«narrow»); «narrow» also runs the eval's 8 loop cases with exchanges (spike 2 ran them for the others).

    RUNS=10 GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu \
        uv run python .engine/artifacts/spikes/loop-flash-all-moves-2026-11-23.py

VARIANTS=all ONLY=move runs only those (the rerun after the ServerErrors of the first run).
"""

import dataclasses
import importlib.util
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mamamemory import dataset, eval_run, recent

REPO = Path(__file__).resolve().parents[3]
HEADERS = {
    "current": recent.HEADER,
    "all": (
        "Останні обміни розмови (найстаріший перший). «Це», «його», «той» — про задачу чи подію з "
        "найновішого обміну, де щось названо (її фраза так само, як твоя відповідь). «Першу», «другу», "
        "«останню» — за порядком у тому обміні; «їх усі», «усі», «обидві» — кожна, названа там: перша — "
        "title, решта — other_titles. Якщо в тому обміні названо кілька, а фраза не каже, котру, і не каже, "
        "що всі, чи в обмінах не названо нічого — фраза двозначна: не викликай інструмент."
    ),
    "narrow": (
        "Останні обміни розмови (найстаріший перший). «Це», «його», «той» — про задачу чи подію з "
        "найновішого обміну, де щось названо (її фраза так само, як твоя відповідь). «Першу», «другу», "
        "«останню» — за порядком у тому обміні; «їх усі», «усі», «обидві» у видаленні чи позначенні "
        "виконаними — кожна, названа там: перша — title, решта — other_titles. Якщо в тому обміні названо "
        "кілька, а фраза не каже, котру (а «усі» — не для видалення чи позначення), чи в обмінах не названо "
        "нічого — фраза двозначна: не викликай інструмент."
    ),
}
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
    print(f"model={config.models['tools'].model} runs={runs}")
    variants = os.environ.get("VARIANTS", ",".join(HEADERS)).split(",")
    only = os.environ.get("ONLY", "")  # only the cases whose id holds it (rerun after Vertex errors)
    for variant, header in HEADERS.items():
        if variant not in variants:
            continue
        recent.HEADER = header
        for case in [c for c in new + (seed if variant == "narrow" else []) if only in c.id]:
            outcomes = [eval_run.replay(case, ai, config) for _ in range(runs)]
            ok = [o for o in outcomes if o.error is None]
            k = sum(1 for o in ok if eval_run.right(case, o))
            wrong = [o.got for o in ok if not eval_run.right(case, o)]
            print(f"{variant:8} {case.id:20} {k}/{len(ok)} збоїв {runs - len(ok)} {wrong if wrong else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
