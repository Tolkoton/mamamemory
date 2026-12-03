// Builder's tests of reveal.js (slice basics-1127, Seam B, Q7): a new reply that fits between the bars is shown
// by its end (its 🔊 and buttons above the field), a taller one from its heading (J-1 v3 AC-10).
import { test } from "node:test";
import assert from "node:assert/strict";

import { revealBlock } from "./reveal.js";

test("a reply that fits between the bars is shown by its end", () => {
  assert.equal(revealBlock(200, 500), "end");
  assert.equal(revealBlock(500, 500), "end");
});

test("a reply taller than the space between the bars is shown from its heading", () => {
  assert.equal(revealBlock(501, 500), "start");
  assert.equal(revealBlock(1400, 500), "start");
});

test("no room at all (the keyboard took it): from the heading", () => {
  assert.equal(revealBlock(10, 0), "start");
});
