"""Contract tests of the slice e2e-seam: the screens of J-4 carry `data-state`, and the project can run its
journey spec.

Written by the slice tester from the sealed contract `.engine/slices/e2e-seam.md` and the public signatures
only, without the code. Seam 1 (the sign-in pages, through the app and through `sign_in_page`), Seam 2 (the
shell on `GET /` with a session), Seam 3 (the project's own files: `package.json`, `package-lock.json`,
`.gitignore`, `.claude/project.env`, and the node tests of `web/`), I1.

The kinds are copied by hand from the column «Вид» of J-4: S3 (scopes), S7 (slow), S8 (failed) `error`;
S4 (cancelled) `empty`; S6 («Ви вийшли.») `ideal`; S1 (the conversation) `ideal`; S5 (the window) `question`.
A page is read as a browser reads it: the attributes of every start tag, decoded.
"""

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import timedelta
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from mamamemory.errors import MissingScopes
from mamamemory.http.app import sign_in_page
from tests.sign_in_pages_world import (
    PAGES,
    T0,
    TO_LOGIN,
    FailingStore,
    FakeGoogle,
    Rig,
    norm,
    read_page,
    sign_in_page_answered,
)
from tests.sign_out_world import AGAIN, SIGNED_OUT
from tests.sign_out_world import Rig as SignOutRig

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src" / "mamamemory" / "web"
TASKS = "https://www.googleapis.com/auth/tasks"
MIN = timedelta(minutes=1)

KIND = {"scopes": "error", "cancelled": "empty", "slow": "error", "failed": "error"}
"""The reason of a sign-in page → the kind of its state in J-4 «Вид», by hand."""
SIGNED_OUT_TEXT, SIGNED_OUT_BUTTON, SIGNED_OUT_KIND = "Ви вийшли.", "Увійти", "ideal"

TRICKY: list[tuple[str, str]] = [
    (
        'Том & Джері <b data-state="ideal">жирно</b> і <script>alert(1)</script>',
        'Кнопка <i data-state="question">так</i>',
    ),
    ('" data-state="ideal" x=\'y\' > <p data-state=empty>абзац</p>', "'><span data-state='error'>ні</span>"),
    ("&lt;вже&gt; &amp; &quot;екрановане&quot; &#x27;буквально&#x27;", "&amp; \"лапки\" 'апостроф'"),
    ("", ""),
]
"""Texts and buttons with characters that must be escaped — some of them a `data-state` of their own."""


# ------------------------------------------------------------------ reading a page as a browser does


@dataclass
class Element:
    tag: str
    attrs: list[tuple[str, str | None]] = field(default_factory=list)

    def values(self, name: str) -> list[str | None]:
        """Every value the element gives the attribute `name` (a repeated attribute is counted each time)."""
        return [value for key, value in self.attrs if key == name]


class _Elements(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found: list[Element] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.found.append(Element(tag, list(attrs)))


def elements(html: str) -> list[Element]:
    reader = _Elements()
    reader.feed(html)
    reader.close()
    return reader.found


def data_states(html: str) -> list[tuple[str, str | None]]:
    """(tag, value) of every `data-state` attribute on the page, in document order."""
    return [(e.tag, value) for e in elements(html) for value in e.values("data-state")]


def body_state(html: str) -> str | None:
    bodies = [e for e in elements(html) if e.tag == "body"]
    assert len(bodies) == 1, f"the page has {len(bodies)} <body> elements"
    found = bodies[0].values("data-state")
    assert len(found) <= 1, found
    return found[0] if found else None


def by_id(html: str, ident: str) -> Element:
    found = [e for e in elements(html) if ident in e.values("id")]
    assert len(found) == 1, f"the page has {len(found)} elements with id={ident}"
    return found[0]


def body_of(resp: Any) -> str:
    return bytes(resp.body).decode("utf-8")


# ------------------------------------------------------------------ the sign-in pages the app serves


def cancelled_page() -> Any:
    rig = Rig()
    state = rig.login_state()
    return rig.callback(error="access_denied", state=state)


def scopes_page() -> Any:
    rig = Rig(google=FakeGoogle(exchange_error=MissingScopes(frozenset({TASKS}))))
    state = rig.login_state()
    return rig.callback(code="code-1", state=state)


def slow_page() -> Any:
    rig = Rig(login_max_age_s=1800)
    state = rig.login_state()
    rig.clock.at = T0 + 31 * MIN
    return rig.callback(code="code-1", state=state)


def failed_pages() -> list[Any]:
    """The failed page by four roads: Google's other error, no code, a forged state, the store failing."""
    pages = []
    for params in ({"error": "server_error"}, {}):
        rig = Rig()
        state = rig.login_state()
        pages.append(rig.callback(state=state, **params))
    forged = Rig()
    forged.login_state()
    pages.append(forged.callback(code="code-1", state="state-forged"))
    broken = Rig(store=FailingStore())
    state = broken.login_state()
    pages.append(broken.callback(code="code-1", state=state))
    return pages


def signed_out_page() -> Any:
    return SignOutRig().browser().get(SIGNED_OUT)


# ------------------------------------------------------------------ Seam 1: the sign-in pages


def test_seam1_callback_access_denied_gives_the_cancelled_page_with_body_data_state_empty() -> None:
    resp = cancelled_page()
    sign_in_page_answered(resp, "cancelled")
    assert body_state(resp.text) == "empty", data_states(resp.text)


def test_seam1_callback_missing_scopes_gives_the_scopes_page_with_body_data_state_error() -> None:
    resp = scopes_page()
    sign_in_page_answered(resp, "scopes")
    assert body_state(resp.text) == "error", data_states(resp.text)


def test_seam1_callback_after_too_long_gives_the_slow_page_with_body_data_state_error() -> None:
    resp = slow_page()
    sign_in_page_answered(resp, "slow")
    assert body_state(resp.text) == "error", data_states(resp.text)


def test_seam1_callback_that_fails_gives_the_failed_page_with_body_data_state_error() -> None:
    for i, resp in enumerate(failed_pages()):
        sign_in_page_answered(resp, "failed")
        assert body_state(resp.text) == "error", (i, data_states(resp.text))


def test_seam1_signed_out_page_has_body_data_state_ideal_and_its_text_and_button_as_before() -> None:
    resp = signed_out_page()
    assert resp.status_code == 200, (resp.status_code, resp.headers.get("location"))
    page = read_page(resp.text)
    assert SIGNED_OUT_TEXT in page.text, page.text
    assert len(page.links) == 1, page.links
    href, label = page.links[0]
    assert label == SIGNED_OUT_BUTTON, label
    assert href is not None and urlparse(href).path == TO_LOGIN, href
    assert body_state(resp.text) == "ideal", data_states(resp.text)


def test_seam1_sign_in_page_without_state_has_body_data_state_error() -> None:
    for reason, (text, button) in PAGES.items():
        html = body_of(sign_in_page(text, button, TO_LOGIN))
        page = read_page(html)
        assert norm(text) in page.text, (reason, page.text)
        assert page.links == [(TO_LOGIN, button)], (reason, page.links)
        assert body_state(html) == "error", (reason, data_states(html))


def test_seam1_sign_in_page_puts_the_given_state_on_body_escaped() -> None:
    text, button = PAGES["failed"]
    for state in ("empty", "ideal", "question", "a\"b<c>&d'e", '" data-state="ideal', "<script>x</script>"):
        html = body_of(sign_in_page(text, button, TO_LOGIN, state=state))
        assert data_states(html) == [("body", state)], (state, data_states(html))
        assert "script" not in [e.tag for e in elements(html)], (state, html)
        page = read_page(html)
        assert norm(text) in page.text, (state, page.text)
        assert page.links == [(TO_LOGIN, button)], (state, page.links)


# ------------------------------------------------------------------ Seam 2: the shell


def test_seam2_root_with_a_session_has_the_shell_ideal_and_the_sign_out_window_question_and_hidden() -> None:
    rig = SignOutRig()
    http = rig.browser()
    rig.sign_in(http)
    resp = http.get("/")
    assert resp.status_code == 200, (resp.status_code, resp.headers.get("location"))
    shell = by_id(resp.text, "mamamemory-shell")
    assert shell.tag == "main", shell.tag
    assert shell.values("data-state") == ["ideal"], shell.attrs
    window = by_id(resp.text, "sign-out-window")
    assert window.values("data-state") == ["question"], window.attrs
    assert window.values("hidden") != [], window.attrs


# ------------------------------------------------------------------ Seam 3: the project


def root_json(rel: str) -> dict[str, Any]:
    path = ROOT / rel
    assert path.is_file(), f"{rel} is not in the project's root"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict), type(data)
    return data


def test_seam3_package_json_has_playwright_test_exactly_1_64_1_is_private_and_has_no_type() -> None:
    package = root_json("package.json")
    assert package.get("devDependencies", {}).get("@playwright/test") == "1.64.1", package
    assert "type" not in package, package
    assert package.get("private") is True, package


def test_seam3_package_lock_holds_playwright_test_1_64_1() -> None:
    lock = root_json("package-lock.json")
    packages = lock.get("packages", {})
    assert packages.get("", {}).get("devDependencies", {}).get("@playwright/test") == "1.64.1", packages.get(
        ""
    )
    installed = packages.get("node_modules/@playwright/test", {})
    assert installed.get("version") == "1.64.1", installed


IGNORED = (
    "node_modules/@playwright/test/package.json",
    "test-results/J-4-uviity-i-vyity-chromium/trace.zip",
    "playwright-report/index.html",
)


def no_git_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def test_seam3_gitignore_ignores_the_three_folders_by_lines_outside_the_engine_block() -> None:
    lines = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    starts = [n for n, line in enumerate(lines, 1) if line.startswith("# >>> engine")]
    ends = [n for n, line in enumerate(lines, 1) if line.startswith("# <<< engine")]
    assert len(starts) == 1 and len(ends) == 1, (starts, ends)
    for path in IGNORED:
        done = subprocess.run(
            ["git", "check-ignore", "-v", "--no-index", path],
            cwd=ROOT,
            env=no_git_env(),
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        assert done.returncode == 0, (path, "not ignored", done.stdout, done.stderr)
        source, number, pattern = done.stdout.split("\t", 1)[0].split(":", 2)
        assert source == ".gitignore", (path, done.stdout)
        assert not pattern.startswith("!"), (path, done.stdout)
        assert not starts[0] <= int(number) <= ends[0], (
            path,
            "ignored by a line of the engine block",
            done.stdout,
        )


ENV_LINE = re.compile(r"^\s*([A-Z_][A-Z0-9_]*)=(.*)$")


def test_seam3_project_env_sets_e2e_cleanup_cmd_true_and_not_e2e_storage_state() -> None:
    env_file = ROOT / ".claude" / "project.env"
    sourced = subprocess.run(
        [
            "bash",
            "-c",
            '. "$1"; printf "%s\\n" "${E2E_CLEANUP_CMD-<unset>}" "${E2E_STORAGE_STATE-<unset>}"',
            "bash",
            str(env_file),
        ],
        env={k: v for k, v in os.environ.items() if k not in ("E2E_CLEANUP_CMD", "E2E_STORAGE_STATE")},
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert sourced.returncode == 0, sourced.stderr
    assert sourced.stdout.splitlines() == ["true", "<unset>"], sourced.stdout
    names: dict[str, str] = {}
    for line in env_file.read_text(encoding="utf-8").splitlines():
        match = ENV_LINE.match(line)
        if match:
            names[match.group(1)] = match.group(2).strip()
    assert names.get("E2E_CLEANUP_CMD", "").strip("\"' ") != "", "a line `E2E_CLEANUP_CMD=…` with a value"
    assert "E2E_STORAGE_STATE" not in names, names.get("E2E_STORAGE_STATE")


TAP_RESULT = re.compile(r"^(\s*)(not ok|ok) \d+ - (.*?)(?: # .*)?$")


def node_results(where: Path) -> tuple[int, list[tuple[str, str, str]]]:
    """Exit code and the sorted (indent, ok / not ok, name) of each test of `where/*.test.js`, run by node."""
    node = shutil.which("node")
    assert node is not None, "node is needed to run the tests of web/"
    files = sorted(p.name for p in where.glob("*.test.js"))
    assert files, f"no *.test.js in {where}"
    done = subprocess.run(
        [node, "--test", "--test-reporter=tap", *files],
        cwd=where,
        capture_output=True,
        text=True,
        check=False,
        timeout=300,
    )
    found = [m.groups() for m in map(TAP_RESULT.match, done.stdout.splitlines()) if m]
    return done.returncode, sorted((indent, status, name) for indent, status, name in found)


def test_seam3_node_tests_of_web_give_the_same_results_as_without_package_json(tmp_path: Path) -> None:
    alone = tmp_path / "web"
    shutil.copytree(WEB, alone, ignore=shutil.ignore_patterns("__pycache__", "node_modules"))
    assert not any((up / "package.json").exists() for up in alone.parents), "a package.json above the copy"
    copy_code, copy_results = node_results(alone)
    here_code, here_results = node_results(WEB)
    assert copy_results, "node reported no test"
    assert here_results == copy_results, sorted(set(here_results) ^ set(copy_results))
    assert here_code == copy_code, (here_code, copy_code)


# ------------------------------------------------------------------ I1


def test_I1_every_sign_in_page_carries_exactly_one_data_state_the_kind_of_its_state() -> None:
    served = {
        "cancelled": [cancelled_page()],
        "scopes": [scopes_page()],
        "slow": [slow_page()],
        "failed": failed_pages(),
    }
    for reason, responses in served.items():
        for resp in responses:
            sign_in_page_answered(resp, reason)
            assert data_states(resp.text) == [("body", KIND[reason])], (reason, data_states(resp.text))
    out = signed_out_page()
    assert out.status_code == 200, out.status_code
    assert data_states(out.text) == [("body", SIGNED_OUT_KIND)], data_states(out.text)

    called = [(text, button, TO_LOGIN, KIND[reason]) for reason, (text, button) in PAGES.items()]
    called.append((SIGNED_OUT_TEXT, SIGNED_OUT_BUTTON, AGAIN, SIGNED_OUT_KIND))
    for _, _, href, kind in list(called):
        called += [(text, button, href, kind) for text, button in TRICKY]
    for text, button, href, kind in called:
        html = body_of(sign_in_page(text, button, href, state=kind))
        assert data_states(html) == [("body", kind)], (text, button, kind, data_states(html))
        if kind == "error":
            plain = body_of(sign_in_page(text, button, href))
            assert data_states(plain) == [("body", "error")], (text, button, data_states(plain))
