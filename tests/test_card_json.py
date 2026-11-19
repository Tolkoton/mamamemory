"""JSON картки «Справи й файли» (find-document, overseer test gap).

Рядок файла несе `material_id` — сторінка робить з нього кнопку (J-3 v2 AC-11); рядок без файла
(«лише записи») — без ключа, як і старі картки."""

from mamamemory.http.app import _reply_json
from mamamemory.replies import Card, CardItem, CardSection, Question, Reply


def test_card_rows_of_files_carry_material_id_and_other_rows_have_no_key() -> None:
    card = Card(
        "Справи й файли",
        [
            CardSection("Робота", [CardItem(None, "Резюме · 15 листопада", material_id="cv")]),
            CardSection("пані Шмідт", [CardItem(None, "лише записи")]),
        ],
    )
    data = _reply_json(Reply("Справи й файли.", Question("document_choose", "a" * 32, None), card=card))
    rows = [item for section in data["card"]["sections"] for item in section["items"]]
    assert rows[0]["material_id"] == "cv"
    assert "material_id" not in rows[1]
