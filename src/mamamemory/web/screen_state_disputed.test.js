// Disputed contract test of web/screen_state.js (slice e2e-seam-2): it depends on the question Q1 to the contract
// and is sealed after the planner's answer. Written by the slice tester from the sealed contract
// `.engine/slices/e2e-seam-2.md`, without the code.
//
// Q1: «Errors: … `kindOf` на невідоме — `ideal`» does not say what «невідоме» is. Facts reached through `next`
// from `initialFacts()` are covered by the order of `kindOf` and by I1. Reading taken: «невідоме» is also facts
// `kindOf` is handed that no sequence of `next` reaches — an empty object, a `failure` or a `phase` the table does
// not know — and `kindOf` of them is `ideal`, not an exception and not another kind.
import { test } from "node:test";
import assert from "node:assert/strict";

import { initialFacts, kindOf } from "./screen_state.js";

test("q1_kind_of_facts_it_does_not_know_is_ideal", () => {
  const unknown = [
    {},
    { ...initialFacts(), failure: "timeout" },
    { ...initialFacts(), phase: "paused" },
    { ...initialFacts(), reply: undefined },
    { ...initialFacts(), failure: "partial", phase: "muted", reply: { text: "x" } },
  ];
  for (const facts of unknown) {
    assert.equal(kindOf(facts), "ideal", JSON.stringify(facts));
  }
});
