"""Premise spike of slice loop-flash-all (2026-11-23): does Flash 3.8 `low`, with no `ask_which`
declared (as the server runs the loop), call `tasks_delete` with both names for «видали їх усі» after a
list of two, when the exchanges header says what «першу», «їх усі» mean — while «видали його» after the
same list still calls no tool?

Runs `scripts/spike_recent_turns.py` (its 23 cases, its judge) with the header replaced. VARIANT=current
runs the server's header as it is (the control: eval 2026-11-23 had list-then-all 1/3), VARIANT=all the
candidate.

    VARIANT=all RUNS=5 GCP_PROJECT=pocket-lawyer-431614 VERTEX_LOCATION=eu \
        uv run python .engine/artifacts/spikes/loop-flash-all-header-2026-11-23.py
"""

import importlib.util
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
CANDIDATE = (
    "Останні обміни розмови (найстаріший перший). «Це», «його», «той» — про задачу чи подію з "
    "найновішого обміну, де щось названо (її фраза так само, як твоя відповідь). «Першу», «другу», "
    "«останню» — за порядком у тому обміні; «їх усі», «усі», «обидві» — кожна, названа там: перша — "
    "title, решта — other_titles. Якщо в тому обміні названо кілька, а фраза не каже, котру, і не каже, "
    "що всі, чи в обмінах не названо нічого — фраза двозначна: не викликай інструмент."
)

os.environ["ASK"] = "0"
SCRIPT = REPO / "scripts" / "spike_recent_turns.py"
spec = importlib.util.spec_from_file_location("spike_recent_turns", SCRIPT)
assert spec is not None and spec.loader is not None
spike = importlib.util.module_from_spec(spec)
spec.loader.exec_module(spike)
variant = os.environ.get("VARIANT", "all")
if variant == "all":
    spike.__dict__["HEADER"] = CANDIDATE  # the module global `_system` reads for each case
print(f"variant={variant}")
print(f"header={spike.__dict__['HEADER']}")
sys.exit(spike.main())
