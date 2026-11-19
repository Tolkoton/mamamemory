"""Тестовий вхід walker-а (walker-mode, overseer BLOCK).

Будь-який метод, крім POST з правильним токеном, — 404 неіснуючого маршруту, зокрема нестандартні (TRACE,
PROPFIND), не 405."""

from tests.walker_mode_world import TOKEN, Rig


def test_unusual_methods_on_walker_login_are_the_missing_route_404() -> None:
    client = Rig(TOKEN).client()
    missing = client.request("GET", "/no-such-route")
    for method in ("TRACE", "PROPFIND", "FOO", "GET", "HEAD"):
        resp = client.request(method, "/walker/login")
        assert resp.status_code == 404, method
        if method != "HEAD":
            assert resp.json() == missing.json(), method
