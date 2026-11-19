# Supersede package — show-document, changed by the sealed contract find-document

Seam find-document: «`OPEN_FAILED` (сервер і `web/documents.js`) = «Не вдалося відкрити документ. Спробуйте ще раз чи
спитайте «які в мене файли?».» (J-3 v2 S7, AC-13)» (J-3 v2 замінив старий текст «Не вдалося відкрити документ, спробуйте
ще раз.»).

- `src/mamamemory/web/documents_contract.test.js::open_failed_is_the_servers_text`
- `src/mamamemory/web/documents_contract.test.js::build_document_photo_error_and_another_answer_is_exactly_open_failed`
- `src/mamamemory/web/documents_contract.test.js::open_document_viewer_photo_error_is_open_failed_or_login_again`
- `src/mamamemory/web/documents_contract.test.js::open_document_pdf_with_head_not_ok_or_failing_opens_nothing_and_says_open_failed`

Requested: rewrite the listed tests to the new text; `node --test src/mamamemory/web/` green.
