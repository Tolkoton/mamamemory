#!/usr/bin/env python3
"""redundant_tests.py — the deterministic sensor of tests that may be redundant (board 217).

    python3 .claude/hooks/redundant_tests.py measure    [--root DIR] [--junit FILE] [--json]
    python3 .claude/hooks/redundant_tests.py candidates [--root DIR] [--junit FILE] [--coverage FILE] [--json]

No model, nothing written: it reads the project and prints.

measure     what the tests cost: non-blank lines of tests against lines of code (the tracked files with the
            project's CODE_EXTENSIONS; a test file is one under a `tests`/`test` directory or named
            test_*.py / *_test.py, code is the rest under SOURCE_DIRS less SIMPLIFY_EXCLUDE); with --junit
            (pytest --junitxml) the seconds of every test file, the ten slowest; without it, in the engine,
            the suite times of the last full run (.claude/state/health/tests-full.json).
candidates  the tests a deterministic sign marks. Python test functions only (`test_…`, in a module or a
            `Test*` class). The signs:
              duplicate_body   the same decorators and the same body as an earlier test, and every name it
                               reads bound alike in its file — the same import, or a definition of the same
                               text whose own names are bound alike (a class's non-test members count as part
                               of the body: other fixtures, other test);
              same_checks      two or more checks, exactly the same sequence of them, as an earlier test
                               of the same file, the body otherwise different: a lead to merge the two into one
                               parametrized test, never a removal;
              no_check         no assert, no raise, no `pytest.raises`/`expect`/`assert*`/`check*` call and no
                               call of a helper of the tests that checks (followed through helpers);
              cannot_fail      every check a tautology (`assert True`, `assert x == x`) and no other call;
              missing_symbol   a name the test imports from, or reads off, a module of the project, which that
                               module no longer defines (a module with `__getattr__` or `import *` is skipped);
              no_unique_coverage  with --coverage (coverage.py JSON with --show-contexts, one context per
                               test): the test covers no line no other test covers.
            A test in a file a contract sealed (.claude/state/testing/seals/*.json) is still listed, with
            `sealed: true` — «запечатаний, змінює тільки власник»: a reference, never something to remove.
            A test that only one sign marks is a lead for the simplifier's lens `tests`, not a verdict.

Every candidate has a signal id (`S-…`), the way simplify_signals.py makes them, so the simplifier can cite it.
Standard library only; Python 3.11+.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SEALS_REL = Path(".claude/state/testing/seals")
HEALTH_REL = Path(".claude/state/health/tests-full.json")
CHECK_PREFIXES = ("assert", "check", "expect", "verify", "fail")
RAISES_NAMES = {"raises", "warns", "assertRaises", "assertRaisesRegex", "assertWarns", "fail", "xfail", "skip"}
SEALED_NOTE = "запечатаний, змінює тільки власник"
KINDS = ("duplicate_body", "same_checks", "no_check", "cannot_fail", "missing_symbol", "no_unique_coverage")


@dataclass
class Test:
    file: str
    name: str
    line: int
    cls: str
    node: Any                  # the function; None for the file itself (a stale import at its top)
    context: str = ""          # a class's non-test members, dumped: part of what the body means

    @property
    def ident(self) -> str:
        return f"{self.file}::{self.cls + '::' if self.cls else ''}{self.name}"


@dataclass
class Project:
    root: Path
    env: dict[str, str]
    files: list[str]
    tests: list[Test] = field(default_factory=list)
    trees: dict[str, ast.Module] = field(default_factory=dict)


# ------------------------------------------------------------------ the project


def parse_env(root: Path) -> dict[str, str]:
    path = root / ".claude" / "project.env"
    text = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    return {m[1]: m[2].strip().strip("\"'") for m in re.finditer(r"^\s*([A-Z_][A-Z0-9_]*)\s*=\s*(.*?)\s*$", text, re.MULTILINE)}


def words(value: str) -> list[str]:
    return [w.strip("/") for w in re.split(r"[\s,]+", value) if w.strip("/")]


def tracked(root: Path) -> list[str]:
    out = subprocess.run(["git", "-C", str(root), "ls-files"], capture_output=True, text=True, check=False)
    return [line for line in out.stdout.splitlines() if (root / line).is_file()]


def is_test_file(rel: str) -> bool:
    parts = rel.split("/")
    name = parts[-1]
    if any(p.startswith(".") for p in parts[:-1]):   # .engine/artifacts, .claude/…: records, not the suite
        return False
    return any(p in ("tests", "test") for p in parts[:-1]) or bool(re.fullmatch(r"test_.+\.py|.+_test\.py", name))


def under(rel: str, dirs: list[str]) -> bool:
    return any(rel == d or rel.startswith(d + "/") for d in dirs)


def extensions(env: dict[str, str]) -> set[str]:
    return {e.lstrip(".").lower() for e in words(env.get("CODE_EXTENSIONS", ""))} or {"py", "sh"}


def code_and_tests(project: Project) -> tuple[list[str], list[str]]:
    exts = extensions(project.env)
    src, exclude = words(project.env.get("SOURCE_DIRS", "")), words(project.env.get("SIMPLIFY_EXCLUDE", ""))
    ours = [f for f in project.files if Path(f).suffix.lstrip(".").lower() in exts and not under(f, exclude)]
    tests = [f for f in ours if is_test_file(f)]
    code = [f for f in ours if not is_test_file(f) and (not src or under(f, src))]
    return code, tests


def load(root: Path) -> Project:
    project = Project(root, parse_env(root), tracked(root))
    for rel in code_and_tests(project)[1]:
        if not rel.endswith(".py"):
            continue
        try:
            tree = ast.parse((root / rel).read_text(encoding="utf-8", errors="replace"))
        except (SyntaxError, ValueError):
            continue
        project.trees[rel] = tree
        project.tests += tests_of(rel, tree)
    return project


def is_test_name(name: str) -> bool:
    return name.startswith("test_")


def tests_of(rel: str, tree: ast.Module) -> list[Test]:
    found: list[Test] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and is_test_name(node.name):
            found.append(Test(rel, node.name, node.lineno, "", node))
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            members = [m for m in node.body if not (isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and is_test_name(m.name))]
            context = "".join(ast.dump(m) for m in members) + "".join(ast.dump(b) for b in node.bases)
            found += [Test(rel, m.name, m.lineno, node.name, m, context) for m in node.body
                      if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and is_test_name(m.name)]
    return found


# ------------------------------------------------------------------ what a check is


def call_name(node: ast.Call) -> str:
    func = node.func
    return func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""


def is_check_call(node: ast.Call, helpers: set[str]) -> bool:
    name = call_name(node)
    return name in helpers or name in RAISES_NAMES or name.lower().startswith(CHECK_PREFIXES)


def own_body(node: ast.AST) -> list[ast.AST]:
    """Every node of a function's body, its nested functions and classes left out."""
    out: list[ast.AST] = []
    stack = list(ast.iter_child_nodes(node))
    while stack:
        child = stack.pop()
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        out.append(child)
        stack.extend(ast.iter_child_nodes(child))
    return out


def has_check(node: ast.AST, helpers: set[str]) -> bool:
    return any(isinstance(n, (ast.Assert, ast.Raise)) or (isinstance(n, ast.Call) and is_check_call(n, helpers))
               for n in own_body(node))


def checking_helpers(project: Project) -> set[str]:
    """The names of functions in the test files that check, directly or through another such function."""
    defs: dict[str, list[ast.AST]] = defaultdict(list)
    for tree in project.trees.values():
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not is_test_name(node.name):
                defs[node.name].append(node)
    helpers: set[str] = set()
    while True:
        more = {name for name, nodes in defs.items() if name not in helpers and any(has_check(n, helpers) for n in nodes)}
        if not more:
            return helpers
        helpers |= more


def checks(node: ast.AST) -> list[str]:
    """The test's own checks — asserts and `assert…`/`check…`/`expect…` calls; a helper that checks is set-up
    here, since two tests that differ by their set-up are two cases."""
    found = [n for n in own_body(node) if isinstance(n, ast.Assert) or (isinstance(n, ast.Call) and is_check_call(n, set()))]
    return [ast.dump(n) for n in sorted(found, key=lambda n: (n.lineno, n.col_offset))]


def tautology(node: ast.Assert) -> bool:
    test = node.test
    if isinstance(test, ast.Constant):
        return bool(test.value)
    return (isinstance(test, ast.Compare) and len(test.comparators) == 1 and isinstance(test.ops[0], (ast.Eq, ast.Is, ast.LtE, ast.GtE))
            and ast.dump(test.left) == ast.dump(test.comparators[0]))


def cannot_fail(test: Test, helpers: set[str]) -> bool:
    body = own_body(test.node)
    asserts = [n for n in body if isinstance(n, ast.Assert)]
    inside = {id(n) for a in asserts for n in ast.walk(a)}
    others = [n for n in body if isinstance(n, (ast.Call, ast.Raise, ast.Await, ast.Subscript, ast.Attribute, ast.BinOp)) and id(n) not in inside]
    return not others and not test.node.decorator_list and all(tautology(a) for a in asserts) and not any(
        isinstance(n, ast.Call) and is_check_call(n, helpers) and id(n) not in inside for n in body)


# ------------------------------------------------------------------ the signs


def top_bindings(tree: ast.Module) -> dict[str, list[ast.AST]]:
    """What each name of a test file is bound to at its top level: the import or the definition."""
    found: dict[str, list[ast.AST]] = defaultdict(list)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node in tree.body:
            found[node.name].append(node)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                found[(alias.asname or alias.name).split(".")[0]].append(node)
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                for name in (n for n in ast.walk(target) if isinstance(n, ast.Name)):
                    found[name.id].append(node)
    return found


def binding_of(name: str, bindings: dict[str, list[ast.AST]], seen: set[str]) -> str:
    """Where a name comes from, by content: the import (module and name), or the definition's text and,
    through it, where ITS names come from. Two files that bind a name alike give the same string."""
    if name in seen:
        return name
    seen.add(name)
    parts = []
    for node in bindings.get(name, []):
        if isinstance(node, ast.ImportFrom):
            source = next(a.name for a in node.names if (a.asname or a.name).split(".")[0] == name)
            parts.append(f"from {'.' * node.level}{node.module}:{source}")
        elif isinstance(node, ast.Import):
            parts.append("import " + next(a.name for a in node.names if (a.asname or a.name).split(".")[0] == name))
        else:
            parts.append(ast.dump(node) + "".join(binding_of(n, bindings, seen) for n in free_names(node)))
    return f"{name}=({'|'.join(parts)})"


def free_names(node: ast.AST) -> list[str]:
    return sorted({n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)})


def body_key(test: Test, bindings: dict[str, list[ast.AST]]) -> str:
    """The test's decorators, arguments and body, its docstring left out — and what every name it reads
    from its file is bound to (board 217, the overseer's BLOCK): the same text over another module's
    REVISION is another test."""
    body = test.node.body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
        body = body[1:]   # the docstring says what it means, not what it does
    seen: set[str] = set()
    names = "".join(binding_of(n, bindings, seen) for n in free_names(test.node))
    return hashlib.sha1((test.context + "".join(ast.dump(d) for d in test.node.decorator_list) + "".join(ast.dump(s) for s in body)
                         + ast.dump(test.node.args) + names).encode()).hexdigest()


def duplicates(tests: list[Test], sealed: set[str], trees: dict[str, ast.Module]) -> list[tuple[str, Test, str]]:
    """Of a pair, the later one is the candidate — and a sealed test always comes first: it stays."""
    out: list[tuple[str, Test, str]] = []
    first: dict[str, Test] = {}
    first_checks: dict[tuple[str, tuple[str, ...]], Test] = {}
    bindings = {rel: top_bindings(tree) for rel, tree in trees.items()}
    for test in sorted(tests, key=lambda t: t.file not in sealed):   # stable: the file order otherwise
        key = body_key(test, bindings[test.file])
        if key in first:
            out.append(("duplicate_body", test, f"the same body as {first[key].ident}"))
            continue
        first[key] = test
        found = tuple(checks(test.node))
        if len(found) >= 2:
            twin = first_checks.setdefault((test.file, found), test)
            if twin is not test:
                out.append(("same_checks", test, (f"the same {len(found)} checks as {twin.ident} after another input: "
                                                  "a case for one parametrized test, not a removal")))
    return out


def weak(tests: list[Test], helpers: set[str]) -> list[tuple[str, Test, str]]:
    out: list[tuple[str, Test, str]] = []
    for test in tests:
        if cannot_fail(test, helpers):
            out.append(("cannot_fail", test, "every check is a tautology and nothing else is called"))
        elif not has_check(test.node, helpers):
            out.append(("no_check", test, "no assert, no raise and no checking call: only an exception can fail it"))
    return out


# ------------------------------------------------------------------ missing symbols


def module_names(project: Project) -> dict[str, str]:
    """A dotted module name for every Python file of the code: relative to a source dir, and for a
    `src`-like dir relative to the root as well."""
    code = code_and_tests(project)[0]
    names: dict[str, str] = {}
    for rel in (f for f in code if f.endswith(".py")):
        for base in [d for d in words(project.env.get("SOURCE_DIRS", "")) if under(rel, [d])] or [""]:
            inner = rel[len(base) + 1:] if base else rel
            dotted = inner[:-3].replace("/", ".").removesuffix(".__init__")
            names.setdefault(dotted, rel)
    return names


def defined(tree: ast.Module) -> set[str] | None:
    """The names a module defines at its top level; None when that cannot be known."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name == "__getattr__" and node in tree.body:
                return None
            names.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            if any(a.name == "*" for a in node.names):
                return None
            names |= {(a.asname or a.name).split(".")[0] for a in node.names}
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
    return names


def module_aliases(tree: ast.Module, modules: dict[str, str]) -> dict[str, str]:
    """The names in a test file bound to a project module: `import m as a`, `a = importlib.import_module("m")`."""
    aliases: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            aliases |= {(a.asname or a.name): a.name for a in node.names if a.name in modules and (a.asname or "." not in a.name)}
        elif (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
              and isinstance(node.value, ast.Call) and call_name(node.value) == "import_module" and node.value.args
              and isinstance(node.value.args[0], ast.Constant) and node.value.args[0].value in modules):
            aliases[node.targets[0].id] = node.value.args[0].value
    return aliases


def stale_names(node: ast.AST, aliases: dict[str, str], modules: dict[str, str], known: dict[str, set[str] | None]) -> list[str]:
    found: list[str] = []
    for n in ast.walk(node):
        if isinstance(n, ast.ImportFrom) and n.module in modules and not n.level:
            have = known.get(n.module)
            found += [f"{n.module}.{a.name}" for a in n.names
                      if have is not None and a.name not in have and f"{n.module}.{a.name}" not in modules]
        elif (isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load) and isinstance(n.value, ast.Name)
              and n.value.id in aliases):
            have = known.get(aliases[n.value.id])
            if have is not None and n.attr not in have and f"{aliases[n.value.id]}.{n.attr}" not in modules:
                found.append(f"{aliases[n.value.id]}.{n.attr}")
    return sorted(set(found))


def missing(project: Project) -> list[tuple[str, Test, str]]:
    modules = module_names(project)
    known: dict[str, set[str] | None] = {}
    for dotted, rel in modules.items():
        try:
            known[dotted] = defined(ast.parse((project.root / rel).read_text(encoding="utf-8", errors="replace")))
        except (SyntaxError, ValueError, OSError):
            known[dotted] = None
    out: list[tuple[str, Test, str]] = []
    for test in project.tests:
        tree = project.trees[test.file]
        aliases = module_aliases(tree, modules)
        names = stale_names(test.node, aliases, modules, known)
        if names:
            out.append(("missing_symbol", test, "uses what the code no longer defines: " + ", ".join(names)))
    for rel, tree in project.trees.items():   # an import at the top of the file: one candidate, the whole file
        for node in (s for s in tree.body if isinstance(s, ast.ImportFrom)):
            names = stale_names(node, module_aliases(tree, modules), modules, known)
            if names:
                out.append(("missing_symbol", Test(rel, "<module>", node.lineno, "", None),
                            "the file imports what the code no longer defines: " + ", ".join(names)))
    return out


# ------------------------------------------------------------------ coverage and times


def context_test(context: str) -> str:
    """`tests/test_a.py::TestX::test_y|run` or `tests.test_a.TestX.test_y` → `tests/test_a.py::test_y`, its params dropped."""
    context = context.split("|")[0].split("[")[0]
    if "::" in context:
        parts = context.split("::")
        return f"{parts[0]}::{parts[-1]}"
    parts = context.split(".")
    return f"{'/'.join(parts[:-1])}.py::{parts[-1]}" if len(parts) > 1 else context


def no_unique_coverage(project: Project, coverage: Path) -> list[tuple[str, Test, str]]:
    data = json.loads(coverage.read_text(encoding="utf-8"))
    unique: dict[str, int] = defaultdict(int)
    seen: set[str] = set()
    for info in data.get("files", {}).values():
        for contexts in (info.get("contexts") or {}).values():
            owners = {c.split("|")[0].split("[")[0] for c in contexts if c}   # pytest-cov: `file::Class::test|run`
            seen |= owners
            if len(owners) == 1:
                unique[next(iter(owners))] += 1
    by_ident = {t.ident: t for t in project.tests}
    return [("no_unique_coverage", by_ident[k], "covers no line that no other test covers") for k in sorted(seen) if k in by_ident and not unique[k]]


def junit_seconds(path: Path | None) -> dict[str, float]:
    """`file::name` (params summed) → seconds, from pytest --junitxml."""
    times: dict[str, float] = defaultdict(float)
    if path is None:
        return times
    for case in ET.parse(path).getroot().iter("testcase"):
        key = context_test(f"{case.get('classname', '')}.{case.get('name', '')}")
        file, _, name = key.partition("::")
        parts = file[:-3].split("/")
        while len(parts) > 1 and not parts[-1].startswith("test"):   # a Test* class in the classname
            parts = parts[:-1]
        times[f"{'/'.join(parts)}.py::{name}"] += float(case.get("time") or 0)
    return times


# ------------------------------------------------------------------ the result


def sealed_files(root: Path) -> set[str]:
    files: set[str] = set()
    for path in (root / SEALS_REL).glob("*.json"):
        try:
            files |= set(json.loads(path.read_text(encoding="utf-8")).get("files", {}))
        except (OSError, ValueError, AttributeError):
            continue
    return files


def candidates(root: Path, junit: Path | None = None, coverage: Path | None = None) -> dict[str, Any]:
    project = load(root)
    helpers, sealed, times = checking_helpers(project), sealed_files(root), junit_seconds(junit)
    found = duplicates(project.tests, sealed, project.trees) + weak(project.tests, helpers) + missing(project)
    if coverage is not None:
        found += no_unique_coverage(project, coverage)
    rows: list[dict[str, Any]] = []
    for kind, test, detail in found:
        ident = hashlib.sha1(f"redundant_tests|{kind}|{test.ident}|{detail}".encode()).hexdigest()[:8]
        row = {"id": f"S-{ident}", "tool": "redundant_tests", "kind": kind, "file": test.file, "line": test.line,
               "test": test.ident, "message": f"{kind}: {test.ident} — {detail}", "sealed": test.file in sealed}
        if row["sealed"]:
            row["note"] = SEALED_NOTE
        if times:
            row["seconds"] = round(sum(v for k, v in times.items() if k.startswith(test.file + "::")) if test.name == "<module>"
                                   else times.get(f"{test.file}::{test.name}", 0.0), 3)
        rows.append(row)
    counts = {k: sum(r["kind"] == k for r in rows) for k in KINDS}
    return {"root": str(root), "tests": len(project.tests), "helpers_that_check": len(helpers), "counts": counts,
            "sealed": sum(1 for r in rows if r["sealed"]), "candidates": rows,
            "seconds": {k: round(sum(r.get("seconds", 0.0) for r in rows if r["kind"] == k), 2) for k in KINDS} if times else None,
            "coverage": bool(coverage)}


def lines(root: Path, files: list[str]) -> int:
    return sum(sum(1 for line in (root / f).read_text(encoding="utf-8", errors="replace").splitlines() if line.strip()) for f in files)


def measure(root: Path, junit: Path | None = None) -> dict[str, Any]:
    project = Project(root, parse_env(root), tracked(root))
    code, tests = code_and_tests(project)
    code_lines, test_lines = lines(root, code), lines(root, tests)
    result: dict[str, Any] = {"root": str(root), "code_files": len(code), "code_lines": code_lines, "test_files": len(tests),
                              "test_lines": test_lines, "ratio": round(test_lines / code_lines, 2) if code_lines else None}
    if junit is not None:
        per_file: dict[str, float] = defaultdict(float)
        for key, seconds in junit_seconds(junit).items():
            per_file[key.split("::")[0]] += seconds
        result["seconds_total"] = round(sum(per_file.values()), 1)
        result["slowest"] = sorted(((f, round(s, 1)) for f, s in per_file.items()), key=lambda x: -x[1])[:10]
    elif (root / HEALTH_REL).is_file():
        record = json.loads((root / HEALTH_REL).read_text(encoding="utf-8"))
        suites = record.get("suite_seconds", {})
        result |= {"health_record": record.get("recorded_utc"), "seconds_wall": record.get("seconds"), "jobs": record.get("jobs"),
                   "seconds_total": round(sum(suites.values()), 1),
                   "slowest": sorted(suites.items(), key=lambda x: -x[1])[:10]}
    return result


def text(result: dict[str, Any]) -> str:
    if "candidates" not in result:
        out = [f"{k}: {v}" for k, v in result.items() if k != "slowest"]
        out += [f"  {s:8.1f} s  {f}" for f, s in result.get("slowest", [])]
        return "\n".join(out)
    out = [f"{result['tests']} test(s); candidates: " + ", ".join(f"{k} {v}" for k, v in result["counts"].items())
           + f"; sealed among them {result['sealed']}"]
    if result["seconds"]:
        out.append("seconds: " + ", ".join(f"{k} {v}" for k, v in result["seconds"].items()))
    out += [f"{r['id']}  {r['message']}" + (f"  [{SEALED_NOTE}]" if r["sealed"] else "") for r in result["candidates"]]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("command", choices=("measure", "candidates"))
    parser.add_argument("--root", type=Path, default=None)
    parser.add_argument("--junit", type=Path, default=None, help="pytest --junitxml: the seconds of every test")
    parser.add_argument("--coverage", type=Path, default=None, help="coverage.py JSON with --show-contexts (candidates only)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    root = (args.root or Path(subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                                             check=False).stdout.strip() or ".")).resolve()
    result = measure(root, args.junit) if args.command == "measure" else candidates(root, args.junit, args.coverage)
    print(json.dumps(result, indent=1, ensure_ascii=False) if args.json else text(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
