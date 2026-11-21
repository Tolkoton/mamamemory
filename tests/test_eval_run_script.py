"""`scripts/eval_run.py::_git` (slice eval-run, Q3): the commit is `git rev-parse HEAD`, and the tree is
dirty only for uncommitted changes under `src/` or `evals/` — records and board cards change all the time, and
`evals/local/` is kept out of git. Builder's test of the wiring the contract tests inject (overseer test gap,
2026-11-21).
"""

import importlib.util
import subprocess
from pathlib import Path
from types import ModuleType

REPO = Path(__file__).resolve().parents[1]


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("eval_run_script", REPO / "scripts" / "eval_run.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


def _repo(root: Path) -> str:
    """A repository with `src/`, `evals/`, `.engine/`, `tasks/` committed and `evals/local/` ignored."""
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "eval@example.invalid")
    _git(root, "config", "user.name", "eval")
    for name in ("src/a.py", "evals/seed.jsonl", ".engine/PROGRESS.md", "tasks/README.md"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("x\n", encoding="utf-8")
    (root / ".gitignore").write_text("evals/local/\n", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "seed")
    return _git(root, "rev-parse", "HEAD")


def test_a_clean_tree_is_its_head_and_not_dirty(tmp_path: Path) -> None:
    head = _repo(tmp_path)
    assert _script()._git(tmp_path) == (head, False)


def test_records_board_cards_and_evals_local_do_not_make_the_tree_dirty(tmp_path: Path) -> None:
    head = _repo(tmp_path)
    (tmp_path / ".engine" / "PROGRESS.md").write_text("changed\n", encoding="utf-8")
    (tmp_path / "tasks" / "new-card.md").write_text("a card\n", encoding="utf-8")
    (tmp_path / "evals" / "local").mkdir()
    (tmp_path / "evals" / "local" / "drafts.jsonl").write_text("{}\n", encoding="utf-8")
    assert _script()._git(tmp_path) == (head, False)


def test_a_change_under_src_or_to_the_seed_makes_the_tree_dirty(tmp_path: Path) -> None:
    script = _script()
    for changed in ("src/a.py", "src/new.py", "evals/seed.jsonl", "evals/when.jsonl"):
        root = tmp_path / changed.replace("/", "-")
        root.mkdir()
        _repo(root)
        (root / changed).write_text("changed\n", encoding="utf-8")
        assert script._git(root)[1] is True, changed
