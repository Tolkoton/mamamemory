"""Ескіз 502: фраза за фразою — прогін 501 (чинний шлях) поруч із прогонами ескізу.

uv run python sketches/model-leads/compare.py <501.json> <ескіз-flash.json> <ескіз-hydrogen.json>
"""

import json
import sys
from pathlib import Path


def load(path: str) -> dict[tuple[str, int], dict]:
    rows = json.loads(Path(path).read_text(encoding="utf-8"))["turns"]
    return {(r["conversation"], r["n"]): r for r in rows}


def main(base_path: str, *sketch_paths: str) -> int:
    base = load(base_path)
    sketches = [load(p) for p in sketch_paths]
    names = [Path(p).name.split("-2026")[0].removeprefix("model-leads-") for p in sketch_paths]
    print("чинний | " + " | ".join(names) + " | розмова#n | фраза")
    for key in base:
        marks = [base[key]["ok"], *(s[key]["ok"] for s in sketches)]
        if len(set(marks)) > 1:
            cells = " | ".join("так" if m else "ні " for m in marks)
            print(f"{cells} | {key[0]}#{key[1]} | {base[key]['text'][:70]}")
    for name, sketch in zip(names, sketches):
        only_sketch = sum(1 for k in base if sketch[k]["ok"] and not base[k]["ok"])
        only_base = sum(1 for k in base if base[k]["ok"] and not sketch[k]["ok"])
        print(f"{name}: лише в ескізі {only_sketch}, лише в чинному {only_base}")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
