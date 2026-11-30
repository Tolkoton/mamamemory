"""Contract test of the slice plan-edit-more on the page: `message.js` `planYes(text)` gives, for every
phrase of the one table `tests/plan_yes_phrases.json`, what the table says — the table the server's test of
`planning.plan_yes` reads too (Dependencies, «Сказана згода»).

Written by the slice tester from the sealed contract `.engine/slices/plan-edit-more.md`, without the code.
Node runs `message.js` of the page as it is served; the table is passed to it as an argument, so no test file
under web/ reads outside its folder.
"""

import json
import shutil
import subprocess
from pathlib import Path

from tests.plan_edit_more_world import PHRASES, phrases

WEB = Path(__file__).resolve().parent.parent / "src" / "mamamemory" / "web"

SCRIPT = """
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const [messageJs, table] = process.argv.slice(1);
const message = await import(pathToFileURL(messageJs).href);
if (typeof message.planYes !== "function") {
  process.stdout.write(JSON.stringify({ missing: "planYes" }));
} else {
  const rows = JSON.parse(readFileSync(table, "utf8"));
  process.stdout.write(JSON.stringify({ said: rows.map((row) => [row.text, message.planYes(row.text)]) }));
}
"""


def test_seam4_plan_yes_on_the_page_follows_the_shared_phrase_table() -> None:
    node = shutil.which("node")
    assert node is not None, "node is needed to run message.js"
    done = subprocess.run(
        [node, "--input-type=module", "-e", SCRIPT, str(WEB / "message.js"), str(PHRASES)],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout)
    assert "missing" not in result, f"message.js has no {result.get('missing')}"
    table = phrases()
    assert any(row["yes"] for row in table) and any(not row["yes"] for row in table)
    expected = [[row["text"], row["yes"]] for row in table]
    assert result["said"] == expected, [s for s, e in zip(result["said"], expected, strict=True) if s != e]
