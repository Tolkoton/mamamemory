# Supersede package — find-document, changed by the sealed contract model-hydrogen

Seam model-hydrogen: «`config.DEFAULT_MODELS["find_document"] = ModelChoice("gemini-4-hydrogen", "low")`»;
`summarize_document` — як був (Flash-Lite).

- `tests/test_find_document.py::test_models_find_document_is_flash_low_and_summarize_document_is_flash_lite`

Requested: rewrite the listed test to the new contract; `uv run pytest -q` green.
