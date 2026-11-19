# Supersede package — access-shell / open-sign-in, changed by the sealed contract sign-in-pages (F7 S1)

Seam sign-in-pages: «`_callback` → за таблицею, перший рядок згори, що підходить (кнопка завжди на `/auth/login`)» — повернення
з Google, що не закінчилось входом, — сторінка входу 200 з кнопкою, не 302 на `/auth/login` і не 400 текстом:
`error=access_denied` → `"cancelled"`; інший `error` чи немає `code` → `"failed"`; `mm_login` немає, сесії немає → `"failed"`;
`LoginTooSlow` → `"slow"`; state не збігся → `"failed"`, `mm_login` лишається; `MissingScopes` → `"scopes"`. «Глобальний
обробник `OAuthStateMismatch → 400` у `_add_error_handling` прибирається». Exit criterion sign-in-pages, supersede — дослівно
цей список.

- `tests/test_auth_callback.py::test_callback_state_other_than_login_cookie_is_400` → 200 `"failed"`, сесії немає, обміну
  немає, `mm_login` лишається
- `tests/test_auth_callback.py::test_callback_second_tab_overwrites_login_cookie_so_first_callback_is_400` → 200 `"failed"`,
  сесії немає, `mm_login` другої вкладки лишається
- `tests/test_auth_callback.py::test_callback_without_login_cookie_redirects_to_login` → 200 `"failed"`, сесії немає
- `tests/test_auth_callback.py::test_callback_with_login_cookie_expired_by_injected_now_redirects_to_login` → 200 `"slow"`
  (cookie є, годинник за `login_max_age_s`), сесії немає
- `tests/test_auth_callback.py::test_callback_with_error_and_no_code_redirects_to_login` → 200 `"cancelled"`
  (`error=access_denied`), сесії немає
- `tests/test_auth_callback.py::test_callback_missing_scopes_redirects_to_login` → 200 `"scopes"`, сесії немає
- `tests/test_error_log.py::test_error_through_the_one_handler_writes_one_stdout_line_without_token_cookie_or_email` — на
  чужий state тепер 200 `"failed"` (не 400); рядок журналу один, `kind` `OAuthStateMismatch`, `status` 200, без токена,
  cookie й адреси

Requested: rewrite the listed tests to the new contract (texts from `http.SIGN_IN_PAGES`); everything else they check
(no session, no exchange, the log line has no secrets) stays; `uv run pytest -q` green once sign-in-pages is built.
