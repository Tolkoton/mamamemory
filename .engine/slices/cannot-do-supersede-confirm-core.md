# Supersede package: sealed tests that pin the whole tool register, changed by cannot-do

From: the builder of cannot-do (f11 S4). Sealed contract: `.engine/slices/cannot-do.md`. Its Seam:
«Signature: tool `cannot_do`, appended last to `tools.TOOLS` (the order the spike declared)». Every test below pins
the register exactly (equality of names, or «the last two are document_find, documents_list»), so the new tool fails
it. The builder did not edit any of them. As with rename-core's supersede (ledger rows of 2026-12-02 10:09–10:10):
keep every earlier pin, with `cannot_do` checked as the **last** tool (the contract names its place).

Run: `uv run pytest -q tests/<file>` on the cannot-do code.

## Tests of confirm-core
- `tests/test_confirm_core.py::test_tools_are_the_read_tools_and_the_proposing_tools_and_the_loop_gets_them` — the register now ends with `cannot_do`; keep the old pins over the register without it, and check `cannot_do` is last.
