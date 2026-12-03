"""Ескіз 502: прогін набору 501 на моделі, що веде розмову, тим самим суддею.

    GCP_PROJECT=pocket-lawyer-431614 uv run python sketches/model-leads/run.py gemini-3.8-flash
    GCP_PROJECT=pocket-lawyer-431614 uv run python sketches/model-leads/run.py gemini-4-hydrogen

Результат (з фразами, тому поза git): `evals/local/results/model-leads-<модель>-<час>.json`.
`compare.py` ставить його поруч із прогоном 501.
"""

import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from google import genai
from google.genai import types

sys.path.insert(0, str(Path(__file__).parent))
import lead  # noqa: E402

from mamamemory import real_eval  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
LIMIT_S = 30.0
"""Межа запиту сервера (REQUEST_TIMEOUT_S 60 − 2 × CALL_TIMEOUT_S 15): довша відповідь там обірвалась би."""


def client(timeout_s: float) -> genai.Client:
    return genai.Client(
        vertexai=True,
        project=os.environ.get("GCP_PROJECT", "pocket-lawyer-431614"),
        location=os.environ.get("VERTEX_LOCATION", "eu"),
        http_options=types.HttpOptions(timeout=int(timeout_s * 1000)),
    )


def percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(share * len(ordered)))]


def main(model: str) -> int:
    conversations = real_eval.load(ROOT / real_eval.DATASET)
    served, judging = client(120), client(real_eval.JUDGE_TIMEOUT_S)
    costs: dict[str, list[float]] = {}
    lock = threading.Lock()

    with ThreadPoolExecutor(max_workers=6) as pool:
        ready = {c.id: pool.submit(lead.play, c, served, model) for c in conversations}

        def play(conversation: real_eval.Conversation) -> list[real_eval.Played]:
            played, spent = ready[conversation.id].result()
            with lock:
                costs[conversation.id] = spent
            return played

        rows = real_eval.run(
            conversations, play, lambda p: real_eval.judge(judging, real_eval.JUDGE_MODEL, p), print
        )
    for row in rows:
        row["cost_usd"] = costs[row["conversation"]][row["n"] - 1]
    totals = real_eval.summary(rows)
    seconds = [row["seconds"] for row in rows]
    spent = [row["cost_usd"] for row in rows]
    slow = [row for row in rows if row["seconds"] > LIMIT_S]
    within = sum(1 for row in rows if row["ok"] and row["seconds"] <= LIMIT_S)
    print(real_eval.report(totals))
    print(f"Час відповіді: p50 {percentile(seconds, 0.5):.1f} с, p90 {percentile(seconds, 0.9):.1f} с, "
          f"найдовша {max(seconds):.1f} с")  # fmt: skip
    print(f"Довше {LIMIT_S:.0f} с (сервер обірвав би): {len(slow)}; правильних у межах {LIMIT_S:.0f} с: "
          f"{within} з {totals['total']}")  # fmt: skip
    print(f"Ціна репліки: середня ${sum(spent) / len(spent):.5f}, p90 ${percentile(spent, 0.9):.5f}, "
          f"усього ${sum(spent):.4f}")  # fmt: skip
    print(f"Помилки запиту: {sum(1 for row in rows if row['reply'] is None)}")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = ROOT / real_eval.RESULTS / f"model-leads-{model}-{stamp}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = {"model": model, "judge": real_eval.JUDGE_MODEL, "summary": totals, "turns": rows}
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"Результат: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
