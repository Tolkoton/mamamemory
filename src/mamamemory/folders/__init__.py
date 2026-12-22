"""Папки й документи. Тут — одне спільне правило для `create.py` і `tools.py`: назва папки унікальна без різниці
регістру (docs/architecture.md 3.1 «Ідентифікатори»; основа — `_case_for` у `src/mamamemory/cases/__init__.py`
гілки `backup/before-rewrite-2026-12-17`). `tools.py` не імпортує `create.py` (тримає import-linter), тому
правило лежить тут, а не в `create.py`."""

from mamamemory.store.account import CASES, Account, Case, read_case


def named(account: Account, name: str) -> Case | None:
    """Папка з такою назвою без різниці регістру й пробілів по краях — або None (`Account.list` і `read_case`)."""
    wanted = name.strip().casefold()
    for case_id, data in account.list(CASES):
        case = read_case(case_id, data)
        if case.name.strip().casefold() == wanted:
            return case
    return None
