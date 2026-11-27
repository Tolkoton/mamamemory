// Contract tests of the slice row-press on `message.js` (Seam 6): `sendMessage(…, shown)` — with a sixth argument
// the body of /api/message carries `shown`, without it there is no `shown` key.
// Written by the slice tester from the sealed contract `.engine/slices/row-press.md`, without the code.
import { test } from "node:test";
import assert from "node:assert/strict";

import { sendMessage } from "./message.js";

const SHOWN = [{ card_id: "c1", source: { kind: "tasks" } }];

function recording() {
  const bodies = [];
  const urls = [];
  const fetchFn = async (url, init) => {
    urls.push(url);
    bodies.push(JSON.parse(init.body));
    return { ok: true, json: async () => ({ text: "ok" }) };
  };
  return { bodies, urls, fetchFn };
}

test("send_message_with_a_sixth_argument_carries_shown", async () => {
  const { bodies, urls, fetchFn } = recording();
  await sendMessage(fetchFn, () => "id-1", "так", null, "conv-1", SHOWN);
  assert.equal(bodies.length, 1);
  assert.equal(urls[0], "/api/message");
  assert.deepEqual(bodies[0].shown, SHOWN);
  assert.equal(bodies[0].conversation, "conv-1");
  assert.equal(bodies[0].text, "так");
});

test("send_message_without_a_sixth_argument_has_no_shown_key", async () => {
  const { bodies, fetchFn } = recording();
  await sendMessage(fetchFn, () => "id-1", "так", null, "conv-1");
  await sendMessage(fetchFn, () => "id-2", "ні", null);
  assert.equal(bodies.length, 2);
  for (const body of bodies) assert.equal(Object.hasOwn(body, "shown"), false);
});
