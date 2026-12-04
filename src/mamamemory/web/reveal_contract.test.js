// Contract tests of web/reveal.js (slice basics-1127, Seam B, Q7), written by the slice tester from the sealed
// contract `.engine/slices/basics-1127.md`, without the code.
import { test } from "node:test";
import assert from "node:assert/strict";

import { revealBlock } from "./reveal.js";

test("reply_that_fits_is_shown_by_its_end", () => {
  assert.equal(revealBlock(120, 600), "end");
  assert.equal(revealBlock(599, 600), "end");
});

test("reply_taller_than_the_space_is_shown_from_its_heading", () => {
  assert.equal(revealBlock(601, 600), "start");
  assert.equal(revealBlock(2400, 600), "start");
});
