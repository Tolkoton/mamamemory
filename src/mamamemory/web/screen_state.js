// screen_state.js — вид стану екрана розмови для `data-state` (e2e-seam-2): факти сторінки, подія за подією.
// Чисті функції без `document`: `app.js` лише емітить події й ставить `#mamamemory-shell.dataset.state`.

/** Види колонки «Вид» J-1 / J-2, які може мати екран розмови. */
export const KINDS = ["ideal", "processing", "question", "no-match", "error", "listening", "no-input", "offline", "empty"];

// Факт збою за подією, що його ставить (таблиця контракту).
const FAILURES = {
  offline: "offline",
  http_failed: "error",
  mic_refused: "error",
  not_heard: "no-input",
  transcribe_failed: "error",
};

/** Початкові факти сторінки. */
export function initialFacts() {
  return { phase: "silence", awaiting: false, pressing: false, failure: null, reply: null, questionLive: false };
}

/** Факти після події (таблиця переходів контракту); невідома подія — факти без змін. */
export function next(facts, event) {
  const type = event?.type;
  if (type === "voice") {
    const cleared = event.phase === "recording" ? { failure: null } : {};
    return { ...facts, phase: event.phase, ...cleared };
  }
  if (type === "request_start") return { ...facts, awaiting: true, failure: null };
  if (type === "execute_start") return { ...facts, pressing: true, failure: null };
  if (type === "request_end") return { ...facts, awaiting: false };
  if (type === "reply") {
    const reply = event.reply ?? null;
    return { ...facts, reply, questionLive: Boolean(reply?.question), failure: null, pressing: false };
  }
  if (type === "retire") return { ...facts, questionLive: false };
  if (Object.hasOwn(FAILURES, type)) {
    const ends = type === "offline" || type === "http_failed" ? { pressing: false } : {};
    return { ...facts, failure: FAILURES[type], ...ends };
  }
  return facts;
}

/** Вид стану для фактів; невідоме — `ideal`. */
export function kindOf(facts) {
  const phase = facts?.phase;
  if (phase === "recording") return "listening";
  if (phase === "transcribing" || phase === "ready") return "processing";
  if (facts?.awaiting === true) return "processing";
  const failure = facts?.failure;
  if (failure === "offline") return facts.questionLive === true ? "error" : "offline";
  if (failure === "error" || failure === "no-input") return failure;
  if (facts?.pressing === true) return "ideal";
  const reply = facts?.reply;
  const state = reply?.state;
  if (typeof state === "string" && KINDS.includes(state)) return state;
  if (reply?.question && facts.questionLive === true) return "question";
  return "ideal";
}
