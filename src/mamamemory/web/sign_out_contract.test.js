// Contract tests of web/help.js for the slice sign-out (Seam 3, I2), written by the slice tester from the
// sealed contract `.engine/slices/sign-out.md`, without the code. The window's question, its step function
// and the email the guide brings. `fetch` is a fake that records its calls, as in help_contract.test.js.
// Disputed readings live in sign_out_disputed.test.js.
import { test } from "node:test";
import assert from "node:assert/strict";

import { loadGuide, nextSignOut, signOutQuestion } from "./help.js";

const GUIDE = "Я допомагаю планувати й пам'ятати справи.\nНе зрозумію — перепитаю.";
const STATES = ["closed", "asking", "leaving"];
const EVENTS = ["open", "yes", "no", "outside", "popstate"];

function response(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => body,
    text: async () => JSON.stringify(body),
  };
}

function fakeFetch(answer) {
  const calls = [];
  const fn = async (url, options) => {
    calls.push({ url: String(url), options });
    return answer();
  };
  return { fn, calls };
}

// ------------------------------------------------------------------ signOutQuestion

test("sign_out_question_names_the_address", () => {
  assert.equal(
    signOutQuestion("mama@example.com"),
    "Вийти з акаунта mama@example.com? Ваші справи й файли залишаться; щоб повернутися, треба буде знову увійти через Google.",
  );
  assert.equal(
    signOutQuestion("olena.koval@gmail.com"),
    "Вийти з акаунта olena.koval@gmail.com? Ваші справи й файли залишаться; щоб повернутися, треба буде знову увійти через Google.",
  );
});

test("sign_out_question_without_an_address_null_or_empty_has_the_same_tail", () => {
  for (const none of [null, ""]) {
    assert.equal(
      signOutQuestion(none),
      "Вийти з акаунта? Ваші справи й файли залишаться; щоб повернутися, треба буде знову увійти через Google.",
      JSON.stringify(none),
    );
  }
});

// ------------------------------------------------------------------ nextSignOut, row by row of the Seam

test("next_sign_out_closed_open_asks_and_pushes_a_history_entry", () => {
  assert.deepEqual(nextSignOut("closed", "open"), { state: "asking", effect: "push" });
});

test("next_sign_out_asking_yes_leaves_and_posts", () => {
  assert.deepEqual(nextSignOut("asking", "yes"), { state: "leaving", effect: "post" });
});

test("next_sign_out_asking_no_or_outside_closes_and_goes_back", () => {
  assert.deepEqual(nextSignOut("asking", "no"), { state: "closed", effect: "back" });
  assert.deepEqual(nextSignOut("asking", "outside"), { state: "closed", effect: "back" });
});

test("next_sign_out_asking_popstate_closes_without_effect", () => {
  assert.deepEqual(nextSignOut("asking", "popstate"), { state: "closed", effect: "none" });
});

test("next_sign_out_leaving_popstate_closes_and_reloads", () => {
  assert.deepEqual(nextSignOut("leaving", "popstate"), { state: "closed", effect: "reload" });
});

test("next_sign_out_everything_else_keeps_the_state_without_effect", () => {
  const rest = [
    ["closed", "yes"],
    ["closed", "no"],
    ["closed", "outside"],
    ["closed", "popstate"],
    ["asking", "open"],
    ["leaving", "open"],
    ["leaving", "yes"],
    ["leaving", "no"],
    ["leaving", "outside"],
  ];
  for (const [state, event] of rest) {
    assert.deepEqual(nextSignOut(state, event), { state, effect: "none" }, `${state} + ${event}`);
  }
});

// ------------------------------------------------------------------ loadGuide: the email

test("load_guide_adds_the_email_only_when_the_body_carries_a_non_empty_string", async () => {
  const reply = { text: GUIDE, question: null, plan: null };
  const withEmail = fakeFetch(() => response(200, { reply, email: "mama@example.com" }));
  assert.deepEqual(await loadGuide(withEmail.fn), { text: GUIDE, email: "mama@example.com" });
  for (const body of [{ reply }, { reply, email: "" }, { reply, email: null }, { reply, email: 42 }]) {
    const fetch = fakeFetch(() => response(200, body));
    assert.deepEqual(await loadGuide(fetch.fn), { text: GUIDE }, JSON.stringify(body));
  }
});

// ------------------------------------------------------------------ I2

test("test_I2_the_window_never_signs_out_without_yes_for_any_sequence_of_events_from_closed", () => {
  // A hand-written walk: a refusal, a back, a repeated open, then «так» and Android's back while leaving.
  const walk = [
    ["open", "asking", "push"],
    ["open", "asking", "none"],
    ["outside", "closed", "back"],
    ["yes", "closed", "none"],
    ["open", "asking", "push"],
    ["popstate", "closed", "none"],
    ["open", "asking", "push"],
    ["no", "closed", "back"],
    ["open", "asking", "push"],
    ["yes", "leaving", "post"],
    ["yes", "leaving", "none"],
    ["outside", "leaving", "none"],
    ["popstate", "closed", "reload"],
  ];
  let state = "closed";
  for (const [event, expectedState, expectedEffect] of walk) {
    const step = nextSignOut(state, event);
    assert.deepEqual(step, { state: expectedState, effect: expectedEffect }, `${state} + ${event}`);
    state = step.state;
  }

  // Every sequence of up to five events from `closed`.
  let sequences = [[]];
  for (let length = 1; length <= 5; length += 1) {
    sequences = sequences.flatMap((seq) => EVENTS.map((event) => [...seq, event]));
    for (const seq of sequences) {
      let now = "closed";
      for (const event of seq) {
        const { state: next, effect } = nextSignOut(now, event);
        const where = `${seq.join(",")}: ${now} + ${event}`;
        assert.ok(STATES.includes(next), where);
        assert.equal(effect === "post", now === "asking" && event === "yes", where);
        if (now === "asking" && ["no", "outside", "popstate"].includes(event)) {
          assert.equal(next, "closed", where);
        }
        if (now === "leaving" && event === "popstate") {
          assert.equal(next, "closed", where);
        }
        now = next;
      }
    }
  }
});
