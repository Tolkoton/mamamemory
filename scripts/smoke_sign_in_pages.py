"""Smoke sign-in-pages проти розгорнутої адреси (без входу): повернення з Google, що не закінчилось
входом, — сторінка застосунку з кнопкою, а cookie входу живе 400 днів. PASS — 3 з 3.

uv run python scripts/smoke_sign_in_pages.py https://mamamemory-2mfebgg56q-ey.a.run.app
"""

import sys

import requests

LOGIN_COOKIE_S = 34560000


def check(name: str, ok: bool, detail: str = "") -> bool:
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f" — {detail}" if detail and not ok else ""))
    return ok


def main(base: str) -> int:
    base = base.rstrip("/")
    results = []
    login = requests.get(f"{base}/auth/login", allow_redirects=False, timeout=60)
    cookie = login.headers.get("set-cookie", "")
    results.append(
        check(
            "mm_login на /auth/login — Max-Age=34560000",
            f"max-age={LOGIN_COOKIE_S}" in cookie.lower(),
            cookie,
        )
    )
    cancelled = requests.get(
        f"{base}/auth/callback",
        params={"error": "access_denied"},
        cookies={"mm_login": login.cookies.get("mm_login") or ""},
        allow_redirects=False,
        timeout=60,
    )
    results.append(
        check(
            "callback з error=access_denied і mm_login → 200 і «Вхід скасовано»",
            cancelled.status_code == 200 and "Вхід скасовано" in cancelled.text,
            f"{cancelled.status_code} {cancelled.text[:120]!r}",
        )
    )
    failed = requests.get(
        f"{base}/auth/callback", params={"code": "x", "state": "y"}, allow_redirects=False, timeout=60
    )
    results.append(
        check(
            "callback без mm_login і без сесії → 200 і «Вхід не вдався»",
            failed.status_code == 200 and "Вхід не вдався" in failed.text,
            f"{failed.status_code} {failed.text[:120]!r}",
        )
    )
    print("SMOKE PASSED" if all(results) else f"SMOKE FAILED: {sum(results)} of {len(results)}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
