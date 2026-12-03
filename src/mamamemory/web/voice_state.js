// voice_state.js — S2: стани голосового вводу «тиша → запис → розпізнаю → текст готовий → надіслано» і поле внизу
// (basics-1127, J-1 v3): текст із клавіатури — подія `typed`; жодна подія голосу не прибирає набраного.
// Чистий модуль без DOM і мережі: `on(state, event)` повертає новий стан і дії, які виконує застосунок.
// Не робить: запису звуку (MediaRecorder — у застосунку), озвучення (F5).

const SILENCE = "silence";
const RECORDING = "recording";
const TRANSCRIBING = "transcribing";
const READY = "ready";

const CHECK = "Перевірте текст, виправте, якщо треба. ➤ — надіслати, 🎤 — сказати знову.";
const APPEND = "➤ — надіслати, 🎤 — дописати голосом.";

/** Початковий стан; `replyTo` — `reply_to` останньої відповіді асистента на екрані. */
export function initial(replyTo = null) {
  return { phase: SILENCE, draft: "", replyTo, before: "", edited: false, waiting: null, inflight: 0 };
}

/**
 * Події: {type: "mic"} | {type: "send"} | {type: "transcribed", status, body} | {type: "assistant_reply", reply}
 *        | {type: "typed", text} (увесь текст поля після правки з клавіатури)
 *        | {type: "waiting", label} / {type: "answered"} (запит до сервера почався / скінчився)
 *        | {type: "recording_failed", error} (мікрофон не дали чи він не запустився)
 *        | {type: "discard"} (натиск рядка картки в READY — неправлений розпізнаний текст відкинуто, redraw-all)
 *        | {type: "cancel"} («Скасувати» під вужчим питанням, J-2 13b: запис зупинено, розпізнаване й неправлене
 *          готове — відкинуто) | {type: "expired", id} (вужче питання протухло: `replyTo` знято, лише коли це воно).
 * Дії: {do: "start_recording"} | {do: "stop_and_transcribe"} | {do: "send_message", text, reply_to}
 *      | {do: "show_error", error} | {do: "show_draft", text} | {do: "stop_recording"}.
 * Повертає {state, actions}. Запит 1 (`transcribed`) ніколи не змінює `replyTo`. Набраного з клавіатури жодна
 * подія, крім ➤, не прибирає (I1).
 */
export function on(state, event) {
  switch (event.type) {
    case "mic":
      return onMic(state);
    case "send":
      return onSend(state);
    case "typed":
      return onTyped(state, event);
    case "waiting":
      return { state: { ...state, waiting: event.label, inflight: inflightOf(state) + 1 }, actions: [] };
    case "answered":
      return onAnswered(state);
    case "transcribed":
      return onTranscribed(state, event);
    case "recording_failed":
      return onRecordingFailed(state, event);
    case "discard":
      return onDiscard(state);
    case "cancel":
      return onCancel(state);
    case "expired":
      return { state: state.replyTo?.id === event.id ? { ...state, replyTo: null } : state, actions: [] };
    case "assistant_reply":
      return { state: { ...state, replyTo: event.reply?.question ?? null }, actions: [] };
    default:
      return { state, actions: [] };
  }
}

const beforeOf = (state) => state.before ?? "";
const inflightOf = (state) => state.inflight ?? 0;
const isBlank = (text) => !String(text ?? "").trim();

/** Два шматки тексту через один пробіл; пробіли на стику прибрано. */
function join(a, b) {
  const left = String(a ?? "").trimEnd();
  const right = String(b ?? "").trimStart();
  if (!left) return right;
  if (!right) return left;
  return `${left} ${right}`;
}

function onTyped(state, event) {
  const text = String(event.text ?? "");
  if (state.phase === READY) return { state: { ...state, draft: text, edited: true }, actions: [] };
  if (state.phase === RECORDING) return { state: { ...state, draft: text, before: text }, actions: [] };
  return { state: { ...state, draft: text }, actions: [] };
}

function onAnswered(state) {
  const inflight = Math.max(0, inflightOf(state) - 1);
  return { state: { ...state, inflight, waiting: inflight === 0 ? null : state.waiting }, actions: [] };
}

function onMic(state) {
  if (state.phase === SILENCE) {
    return { state: { ...state, phase: RECORDING, before: state.draft, edited: false }, actions: [{ do: "start_recording" }] };
  }
  if (state.phase === READY) {
    // J-1 S14: неправлений — прибрати лише щойно розпізнане; правлений — лишити й дописати сказане після нього.
    if (state.edited) {
      return { state: { ...state, phase: RECORDING, before: state.draft, edited: false }, actions: [{ do: "start_recording" }] };
    }
    const before = beforeOf(state);
    return {
      state: { ...state, phase: RECORDING, draft: before, before, edited: false },
      actions: [{ do: "show_draft", text: before }, { do: "start_recording" }],
    };
  }
  // J-1 v3 S7, AC-11: другий натиск 🎤 під час запису — те саме, що ➤ (відгук 002).
  if (state.phase === RECORDING) return onSend(state);
  return { state, actions: [] };
}

/** Натиск рядка картки, поки розпізнаний текст чекає ➤ (redraw-all): неправлений розпізнаний текст відкинуто,
 *  набраний чи правлений лишається (J-1 S14, J-2 1h). */
function onDiscard(state) {
  if (state.phase !== READY) return { state, actions: [] };
  if (state.edited) return { state: { ...state, phase: SILENCE, edited: false }, actions: [] };
  const before = beforeOf(state);
  return { state: { ...state, phase: SILENCE, draft: before }, actions: [{ do: "show_draft", text: before }] };
}

/** «Скасувати» під вужчим питанням (rename-narrow-name, J-2 13b): запис зупинено й відкинуто, розпізнавання,
 *  що триває, — відкинуто (його `transcribed` прийде в SILENCE й нічого не зробить), неправлений готовий текст —
 *  відкинуто; набране з клавіатури лишається. */
function onCancel(state) {
  if (state.phase === RECORDING) {
    return { state: { ...state, phase: SILENCE, draft: beforeOf(state) }, actions: [{ do: "stop_recording" }] };
  }
  if (state.phase === TRANSCRIBING) return { state: { ...state, phase: SILENCE }, actions: [] };
  return onDiscard(state);
}

function onRecordingFailed(state, event) {
  if (state.phase !== RECORDING) return { state, actions: [] };
  return { state: { ...state, phase: SILENCE }, actions: [{ do: "show_error", error: event.error }] };
}

function onSend(state) {
  if (state.phase === RECORDING) {
    return { state: { ...state, phase: TRANSCRIBING }, actions: [{ do: "stop_and_transcribe" }] };
  }
  if (state.phase !== READY && state.phase !== SILENCE) return { state, actions: [] };
  // J-1 S1/S2: ➤ сірий, поки поле порожнє, і під час «Думаю…».
  if (inflightOf(state) > 0 || isBlank(state.draft)) return { state, actions: [] };
  const action = { do: "send_message", text: state.draft.trim(), reply_to: state.replyTo };
  return { state: { ...state, phase: SILENCE, draft: "", before: "", edited: false }, actions: [action] };
}

function onTranscribed(state, event) {
  if (state.phase !== TRANSCRIBING) return { state, actions: [] };
  const ok = event.status >= 200 && event.status < 300;
  if (!ok) {
    const error = event.body?.error ?? "Не вдалося, спробуйте ще раз.";
    return { state: { ...state, phase: SILENCE }, actions: [{ do: "show_error", error }] };
  }
  const text = String(event.body?.text ?? "").trim();
  if (!text) return { state: { ...state, phase: SILENCE }, actions: [] };
  // J-1 S8: розпізнане — після тексту, що був у полі до запису; набране під час «Розпізнаю…» — після розпізнаного.
  const before = beforeOf(state);
  const draft = String(state.draft ?? "");
  const typedMeanwhile = draft !== before;
  const merged = draft.startsWith(before) ? join(join(before, text), draft.slice(before.length)) : join(draft, text);
  return {
    state: { ...state, phase: READY, draft: merged, edited: typedMeanwhile },
    actions: [{ do: "show_draft", text: merged }],
  };
}

/** Що показати на екрані для стану: підпис, чи мікрофон «червоний», чи ➤ і 🎤 щось зроблять. */
export function statusOf(state) {
  if (state.phase === RECORDING) {
    return { label: "Слухаю… Натисніть 🎤 чи ➤, коли закінчите.", recording: true, canSend: true, canMic: true };
  }
  if (state.phase === TRANSCRIBING) return { label: "Розпізнаю…", recording: false, canSend: false, canMic: false };
  if (inflightOf(state) > 0) return { label: state.waiting ?? "", recording: false, canSend: false, canMic: true };
  const canSend = !isBlank(state.draft);
  if (state.phase === READY && !state.edited) return { label: CHECK, recording: false, canSend, canMic: true };
  return { label: canSend ? APPEND : "", recording: false, canSend, canMic: true };
}
