"""Disputed integration test of the feature f7-sign-in: the reading of J-4#AC-10 that depends on question Q1
to the contract (the files of a new account B).

Written by the slice tester (mode block) from `.engine/architecture/feature/f7-sign-in.md` and the public
signatures, without the code. The list «які в мене файли?» exists only as the tool `documents_list` of the
tool loop, which runs under the account's flag `settings/use_tools` (f6-tools: «за замовчуванням вимкнено»);
f7 says nothing of the flag. The reading taken: B's files are listed under B's own flag, on as it is on A
(the owner's account); a B without the flag is not asked for a files list here.
"""

from tests.f7_sign_in_world import AGAIN, DAY, SUB_A, SUB_B, T0, F7App


def test_Q1_AC10_account_b_with_its_tools_flag_lists_only_its_own_cases_and_files() -> None:
    app = F7App()
    for sub in (SUB_A, SUB_B):
        app.flag_on(sub)
    app.put_case(SUB_A, "c-a", "пані Шмідт", "лікарка, аналізи")
    app.put_file(SUB_A, "p-a1", "c-a", "аналіз крові пані Шмідт", T0 - 3 * DAY)
    app.put_file(SUB_A, "p-a2", None, "рецепт на окуляри", T0 - 2 * DAY)
    app.put_case(SUB_B, "c-b", "пан Вольф", "сусід, ключі")
    app.put_file(SUB_B, "p-b1", "c-b", "договір оренди пана Вольфа", T0 - DAY)
    http = app.browser()
    app.sign_in(http, "a")
    app.ai.loop_call = "documents_list"
    mine = app.message(http, "які в мене файли?", "msg-a-files")
    assert "аналіз крові пані Шмідт" in str(mine.get("card")), mine
    app.tick()
    assert app.logout(http).status_code == 303

    app.tick()
    app.sign_in(http, "b", AGAIN)
    files = app.message(http, "які в мене файли?", "msg-b-files")
    card = files.get("card")
    assert card is not None, files
    shown = str(card) + files["text"] + str(files.get("documents")) + str(files.get("choices"))
    assert "пан Вольф" in shown and "договір оренди пана Вольфа" in shown, files
    for of_a in ("пані Шмідт", "аналіз крові", "рецепт на окуляри", "p-a1", "p-a2"):
        assert of_a not in shown, (of_a, files)
    assert [d["material_id"] for d in files.get("documents") or []] == ["p-b1"], files.get("documents")
