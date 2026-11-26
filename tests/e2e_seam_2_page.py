"""Test helpers of the slice e2e-seam-2 on the web side: reading the text of `app.js` for where an event of
the screen's table is emitted, where a function is called and where a text is written.

Written by the slice tester from the sealed contract `.engine/slices/e2e-seam-2.md` («Hardest seams», Seam
2: «тест тексту `app.js` … як `tests/test_action_ui_web.py`»), without the code. A point «emits» an event when
its text calls `emit({… type: "<event>" …})` (or `emit(<a constant holding such an object>)`), or calls a
function of `app.js` whose own text does, directly or through another such function — as in
`test_action_ui_web.py`, a call through a function counts as the call. Comments are not code; the insides of
strings are not code either, except where a text is looked for.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from tests.test_one_message_web import _code_only, _enclosing_openers, _matching

WEB = Path(__file__).resolve().parents[1] / "src" / "mamamemory" / "web"
NAME = r"[A-Za-z_$][\w$]*"
DECLARED = re.compile(rf"\b(?:async\s+)?function\s*\*?\s*({NAME})\s*\(")
EXPRESSION = re.compile(rf"\b(?:const|let|var)\s+({NAME})\s*=\s*(?:async\s+)?function\b[^(]*\(")
ARROW = re.compile(rf"\b(?:const|let|var)\s+({NAME})\s*=\s*(?:async\s*)?(?:\([^()]*\)|{NAME})\s*=>\s*")
OBJECT = re.compile(rf"\b(?:const|let|var)\s+({NAME})\s*=\s*\{{")
KEYWORDS = {"if", "for", "while", "switch", "catch", "with", "return", "typeof", "await"}


def _no_comments(source: str) -> str:
    """The source with its comments blanked to spaces and its strings kept (positions are kept)."""
    out = list(source)
    i, n = 0, len(source)
    while i < n:
        ch = source[i]
        if source.startswith("//", i):
            end = source.find("\n", i)
            end = n if end < 0 else end
            out[i:end] = " " * (end - i)
            i = end
        elif source.startswith("/*", i):
            end = source.find("*/", i + 2)
            end = n if end < 0 else end + 2
            out[i:end] = [c if c == "\n" else " " for c in source[i:end]]
            i = end
        elif ch in "\"'`":
            j = i + 1
            while j < n and source[j] != ch:
                j += 2 if source[j] == "\\" else 1
            i = j + 1
        else:
            i += 1
    return "".join(out)


def _expression_end(code: str, start: int) -> int:
    """Where an expression that starts at `start` ends: a `;`, `,` or closing bracket at its own depth."""
    depth = 0
    for k in range(start, len(code)):
        c = code[k]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            if depth == 0:
                return k
            depth -= 1
        elif c in ";," and depth == 0:
            return k
    return len(code)


@dataclass(frozen=True)
class Function:
    name: str
    start: int
    end: int
    top_level: bool
    defined: int


HUBS = ("dispatch", "show", "message")
"""The screen's hubs (top level): a call of one of them is not followed when a point is read. The voice's
`dispatch` can send a message, and a message is shown — through them every point would reach every event."""
NOT_CALLS = KEYWORDS | {"function", "new", "catch", "else"}


@dataclass
class Page:
    """The text of one page script."""

    source: str
    code: str = field(init=False)
    text: str = field(init=False)
    functions: list[Function] = field(init=False)
    constants: dict[str, str] = field(init=False)
    _parents: dict[Function, Function | None] = field(init=False)
    _cache: dict[tuple[tuple[str, str], frozenset[Function]], set[Function]] = field(init=False)

    def __post_init__(self) -> None:
        self.code = _code_only(self.source)
        self.text = _no_comments(self.source)
        self.functions = self._find_functions()
        self.constants = self._find_event_constants()
        self._parents = {f: self._innermost(f.defined, but=f) for f in self.functions}
        self._cache = {}

    @classmethod
    def app(cls) -> "Page":
        return cls((WEB / "app.js").read_text(encoding="utf-8"))

    # --- what the text holds

    def _depth(self, at: int) -> int:
        return len([o for o in _enclosing_openers(self.code, 0, at) if self.code[o] == "{"])

    def _find_functions(self) -> list[Function]:
        found: list[Function] = []
        for pattern in (DECLARED, EXPRESSION):
            for match in pattern.finditer(self.code):
                close = _matching(self.code, match.end() - 1)
                brace = self.code.find("{", close)
                if close < 0 or brace < 0 or self.code[close + 1 : brace].strip():
                    continue
                end = _matching(self.code, brace)
                if end > brace:
                    top = self._depth(match.start()) == 0
                    found.append(Function(match.group(1), brace, end, top, match.start()))
        for match in ARROW.finditer(self.code):
            at = match.end()
            end = _matching(self.code, at) if self.code[at] == "{" else _expression_end(self.code, at)
            if end > at:
                found.append(
                    Function(match.group(1), at, end, self._depth(match.start()) == 0, match.start())
                )
        return sorted(found, key=lambda f: f.start)

    def _find_event_constants(self) -> dict[str, str]:
        """`const NAME = { type: "<event>", … }` → NAME: event."""
        found: dict[str, str] = {}
        for match in OBJECT.finditer(self.code):
            brace = match.end() - 1
            end = _matching(self.code, brace)
            kind = re.search(r"""\btype\s*:\s*["']([\w-]+)["']""", self.text[brace:end])
            if end > brace and kind:
                found[match.group(1)] = kind.group(1)
        return found

    def named(self, name: str) -> list[Function]:
        return [f for f in self.functions if f.name == name]

    def body(self, name: str, *, top_level: bool = False) -> Function:
        found = [f for f in self.named(name) if f.top_level or not top_level]
        assert found, f"app.js has no {'top-level ' if top_level else ''}function {name}"
        return found[0]

    def hubs(self, *names: str) -> frozenset[Function]:
        return frozenset(f for f in self.functions if f.top_level and f.name in (names or HUBS))

    # --- which function a call calls: the nearest one of that name in scope

    def _chain(self, at: int) -> list[Function]:
        """The functions whose body holds `at`, innermost first."""
        return sorted((f for f in self.functions if f.start <= at < f.end), key=lambda f: f.end - f.start)

    def _innermost(self, at: int, but: Function | None = None) -> Function | None:
        chain = [f for f in self._chain(at) if f != but]
        return chain[0] if chain else None

    def _resolve(self, name: str, at: int) -> Function | None:
        chain = self._chain(at)
        best: tuple[int, Function] | None = None
        for f in self.named(name):
            parent = self._parents[f]
            rank = len(chain) if parent is None else (chain.index(parent) if parent in chain else -1)
            if rank >= 0 and (best is None or rank < best[0]):
                best = (rank, f)
        return None if best is None else best[1]

    def _callees(self, start: int, end: int) -> list[tuple[int, Function]]:
        found = []
        for m in re.finditer(rf"(?<![\w$.])({NAME})\s*\(", self.code[start:end]):
            at = start + m.start()
            if m.group(1) in NOT_CALLS or re.search(r"function\s*\*?\s*$", self.code[max(0, at - 12) : at]):
                continue
            callee = self._resolve(m.group(1), at)
            if callee is not None:
                found.append((at, callee))
        return found

    # --- direct hits: an emitted event, a call, a written text

    def _emits(self, event: str, start: int, end: int) -> list[int]:
        hits = [
            start + m.start()
            for m in re.finditer(
                rf"""\bemit\s*\(\s*\{{[^{{}}]*?\btype\s*:\s*["']{re.escape(event)}["']""",
                self.text[start:end],
            )
        ]
        for constant, kind in self.constants.items():
            if kind == event:
                pattern = rf"\bemit\s*\(\s*{re.escape(constant)}\s*[,)]"
                hits += [start + m.start() for m in re.finditer(pattern, self.code[start:end])]
        return [h for h in hits if self.code[h : h + 4] == "emit"]

    def _calls(self, name: str, start: int, end: int) -> list[int]:
        return [
            start + m.start()
            for m in re.finditer(rf"(?<![\w$.]){re.escape(name)}\s*\(", self.code[start:end])
            if not re.search(
                r"function\s*\*?\s*$", self.code[max(0, start + m.start() - 12) : start + m.start()]
            )
        ]

    def _writes(self, words: str, start: int, end: int) -> list[int]:
        return [start + m.start() for m in re.finditer(re.escape(words), self.text[start:end])]

    def _direct(self, target: tuple[str, str], start: int, end: int) -> list[int]:
        kind, what = target
        if kind == "emit":
            return self._emits(what, start, end)
        if kind == "call":
            return self._calls(what, start, end)
        return self._writes(what, start, end)

    def reaching(self, target: tuple[str, str], opaque: frozenset[Function]) -> set[Function]:
        """The functions whose text reaches `target`, directly or through calls of other such functions; a
        call of an `opaque` function is not followed."""
        key = (target, opaque)
        if key not in self._cache:
            found = {f for f in self.functions if self._direct(target, f.start, f.end)}
            callees = {f: self._callees(f.start, f.end) for f in self.functions}
            grown = True
            while grown:
                grown = False
                for f in self.functions:
                    if f not in found and any(c in found and c not in opaque for _, c in callees[f]):
                        found.add(f)
                        grown = True
            self._cache[key] = found
        return self._cache[key]

    def hits(
        self, target: tuple[str, str], start: int, end: int, opaque: frozenset[Function] | None = None
    ) -> list[int]:
        """Where the text between `start` and `end` reaches `target`, in order; calls of the hubs (or of
        `opaque`) are not followed."""
        shut = self.hubs() if opaque is None else opaque
        reaching = self.reaching(target, shut)
        found = self._direct(target, start, end)
        found += [at for at, callee in self._callees(start, end) if callee in reaching and callee not in shut]
        return sorted(set(found))

    def first(
        self, target: tuple[str, str], function: Function, opaque: frozenset[Function] | None = None
    ) -> int:
        found = self.hits(target, function.start, function.end, opaque)
        return found[0] if found else -1

    # --- the blocks around a place

    def _is_function_body(self, brace: int) -> bool:
        before = self.code[:brace].rstrip()
        if before.endswith("=>"):
            return True
        if not before.endswith(")"):
            return False
        depth, k = 0, len(before) - 1
        while k >= 0:
            if before[k] == ")":
                depth += 1
            elif before[k] == "(":
                depth -= 1
                if depth == 0:
                    break
            k -= 1
        head = re.search(rf"(?:\bfunction\s*\*?\s*(?:{NAME})?|({NAME}))\s*$", before[:k])
        if head is None:
            return False
        return head.group(1) is None or head.group(1) not in KEYWORDS

    def reaches_from(
        self, target: tuple[str, str], at: int, opaque: frozenset[Function] | None = None
    ) -> bool:
        """From the place `at`, the blocks around it up to its function reach `target`."""
        openers = [o for o in _enclosing_openers(self.code, 0, at) if self.code[o] == "{"]
        for brace in reversed(openers):
            end = _matching(self.code, brace)
            if self.hits(target, brace, end, opaque):
                return True
            if self._is_function_body(brace):
                return False
        return False

    def catch_blocks(self, function: Function) -> list[tuple[int, int]]:
        """The `catch (…) { … }` blocks and the arguments of `.catch(…)` inside a function."""
        found = []
        for m in re.finditer(r"\bcatch\b", self.code[function.start : function.end]):
            at = function.start + m.end()
            rest = self.code[at:]
            stripped = len(rest) - len(rest.lstrip())
            opener = at + stripped
            if self.code[opener] == "(" and self.code[function.start + m.start() - 1] == ".":
                found.append((opener, _matching(self.code, opener)))
                continue
            if self.code[opener] == "(":
                opener = self.code.find("{", _matching(self.code, opener))
            if self.code[opener] == "{":
                found.append((opener, _matching(self.code, opener)))
        return found

    def property_value(self, key: str) -> tuple[int, int]:
        """The span of the value given to `key` (`key: value` or `….key = value`); a function's name stands
        for its body."""
        match = re.search(rf"(?<![\w$]){re.escape(key)}\s*(?::|=(?!=))\s*", self.code)
        assert match, f"app.js gives no {key}"
        at = match.end()
        if re.match(rf"{NAME}\s*[,;)}}\n]", self.code[at:]) and not self.code.startswith("function", at):
            name = re.match(NAME, self.code[at:])
            assert name is not None
            function = self.body(name.group(0))
            return function.start, function.end
        arrow = self.code.find("=>", at)
        if arrow >= 0 and not self.code[at:arrow].count("\n") > 0:
            body = arrow + 2 + (len(self.code[arrow + 2 :]) - len(self.code[arrow + 2 :].lstrip()))
            end = _matching(self.code, body) if self.code[body] == "{" else _expression_end(self.code, body)
            return at, end
        return at, _expression_end(self.code, at)
