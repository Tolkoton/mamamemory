"""Smoke sign-out проти розгорнутої адреси (без входу): `POST /auth/logout` веде на «Ви вийшли.», кнопка
сторінки — вхід з вибором акаунта, а `/auth/login?again=1` просить Google вибір акаунта. PASS — 4 з 4.

uv run python scripts/smoke_sign_out.py https://mamamemory-2mfebgg56q-ey.a.run.app
"""

import sys
from urllib.parse import parse_qs, urlparse

import requests


def check(name: str, ok: bool, detail: str = "") -> bool:
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f" — {detail}" if detail and not ok else ""))
    return ok


def main(base: str) -> int:
    base = base.rstrip("/")
    results = []
    logout = requests.post(f"{base}/auth/logout", allow_redirects=False, timeout=60)
    results.append(
        check(
            "POST /auth/logout без сесії → 303 на /auth/signed-out, без Set-Cookie",
            logout.status_code == 303
            and logout.headers.get("location", "").endswith("/auth/signed-out")
            and "set-cookie" not in logout.headers,
            f"{logout.status_code} {logout.headers.get('location')} {logout.headers.get('set-cookie')}",
        )
    )
    page = requests.get(f"{base}/auth/signed-out", allow_redirects=False, timeout=60)
    results.append(
        check(
            "GET /auth/signed-out → 200, «Ви вийшли.», кнопка на /auth/login?again=1",
            page.status_code == 200 and "Ви вийшли." in page.text and "/auth/login?again=1" in page.text,
            f"{page.status_code} {page.text[:160]!r}",
        )
    )
    again = requests.get(f"{base}/auth/login?again=1", allow_redirects=False, timeout=60)
    prompt = parse_qs(urlparse(again.headers.get("location", "")).query).get("prompt", [""])[0]
    results.append(
        check(
            "/auth/login?again=1 → prompt=select_account consent", prompt == "select_account consent", prompt
        )
    )
    plain = requests.get(f"{base}/auth/login", allow_redirects=False, timeout=60)
    prompt = parse_qs(urlparse(plain.headers.get("location", "")).query).get("prompt", [""])[0]
    results.append(check("/auth/login → prompt=consent, як було", prompt == "consent", prompt))
    print("SMOKE PASSED" if all(results) else f"SMOKE FAILED: {sum(results)} of {len(results)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
