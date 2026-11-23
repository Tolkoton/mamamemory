"""Premise spike 2 of slice loop-flash-all (2026-11-23): the eval's own loop cases with exchanges, on its
own inputs and judge (`eval_run.replay`, `eval_run.right`), RUNS times each, under the server's exchanges
header («current») and the candidate («all»). Spike 1 (spike_recent_turns' inputs) passed both 115/115,
while the eval of 2026-11-23 had list-then-all 1/3: this one measures each header on the inputs that failed.

    RUNS=10 GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu \
        uv run python .engine/artifacts/spikes/loop-flash-all-eval-2026-11-23.py
"""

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
}


def _client_maker() -> Callable[[Any], Any]:
    spec = importlib.util.spec_from_file_location("eval_run_script", REPO / "scripts" / "eval_run.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    maker: Callable[[Any], Any] = module.__dict__["_client"]
    return maker


def main() -> int:
    runs = int(os.environ.get("RUNS", "10"))
    cases = [
        case
        for case in dataset.load(dataset.seed_paths(REPO))
        if case.kind == "loop" and case.input.get("exchanges")
    ]
    config = eval_run._config(os.environ)
    make = _client_maker()
    ai = eval_run.WatchingAI(lambda: make(config), config)
    print(f"model={config.models['tools'].model} runs={runs} cases={[c.id for c in cases]}")
    totals: dict[str, tuple[int, int]] = {}
    for variant, header in HEADERS.items():
        recent.HEADER = header
        right = judged = 0
        for case in cases:
            outcomes = [eval_run.replay(case, ai, config) for _ in range(runs)]
            ok = [o for o in outcomes if o.error is None]
            k = sum(1 for o in ok if eval_run.right(case, o))
            right, judged = right + k, judged + len(ok)
            wrong = [o.got for o in ok if not eval_run.right(case, o)][:2]
            print(f"{variant:8} {case.id:20} {k}/{len(ok)} збоїв {runs - len(ok)} {wrong if wrong else ''}")
        totals[variant] = (right, judged)
    for variant, (right, judged) in totals.items():
        print(f"TOTAL {variant}: {right}/{judged}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
