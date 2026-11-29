"""Builder's test of when-exits Seam 7: the whole-phrase normaliser lives once, in `matching`; `actions` and
`planning` import it and keep no copy of their own."""

import ast
from pathlib import Path

from mamamemory import actions, matching, planning

SRC = Path(__file__).resolve().parents[1] / "src" / "mamamemory"
PATTERN = "[^\\w\\s'ʼ’]"


def test_the_normaliser_reads_a_phrase_as_its_bare_words() -> None:
    assert matching.normal("  Так, видали! ") == "так видали"
    assert matching.normal("Скасувати.") == "скасувати"
    assert matching.normal("п'ятниця") == "п'ятниця"


def test_actions_and_planning_use_the_one_from_matching() -> None:
    for module in (actions, planning):
        assert vars(module)["matching"] is matching, module.__name__


def _is_normaliser(node: ast.AST) -> bool:
    """Any `" ".join(re.sub(…, <x>.casefold()).split())` — the shape of the normaliser, whatever its class."""
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "join"):
        return False
    return any(
        isinstance(inner, ast.Attribute) and inner.attr == "casefold" for inner in ast.walk(node)
    ) and any(isinstance(inner, ast.Attribute) and inner.attr == "sub" for inner in ast.walk(node))


def test_no_module_but_matching_carries_its_own_copy() -> None:
    copies = []
    for path in SRC.rglob("*.py"):
        if path.name == "matching.py":
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Constant) and node.value == PATTERN) or _is_normaliser(node):
                copies.append(f"{path.relative_to(SRC)}:{getattr(node, 'lineno', 0)}")
    assert not copies, f"a copy of the normaliser: {copies}"


def test_the_shape_check_sees_a_copy_with_another_class() -> None:
    copy = ast.parse("""" ".join(re.sub(r"[^\\w\\s']", " ", said.casefold()).split())""")
    assert any(_is_normaliser(node) for node in ast.walk(copy))
