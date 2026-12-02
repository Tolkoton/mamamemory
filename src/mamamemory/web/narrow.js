// narrow.js — rename-narrow-name (f11 S3a), Seam 5: десять хвилин вужчого питання на сторінці. Чистий модуль, без
// DOM: годинник, таймер і що робити, коли питання протухло, — параметрами. Сервер — джерело правди (Seam 4);
// сторінка лише сіріє вчасно, також після повернення з фону (P-BACKGROUND: таймер у фоні гальмується, тож
// перевірка ще й на `visibilitychange`). Не робить: «Скасувати» без інтернету сторінкою (f9 S7).

export const OFFLINE = "Немає інтернету. Спробуйте, коли з'явиться.";

/** Строк питання з `expires_in_s`: `shown` — нова відповідь сервера (без строку — строк знято); `check` —
 *  повернення з фону; `spoke` — 🔊 під цим питанням дійшов до сервера (`ok`), поки питання живе. */
export function createExpiry({ clock, setTimer, clearTimer, onExpire }) {
  let state = null;

  const clear = () => {
    if (state) clearTimer(state.timer);
    state = null;
  };
  const schedule = () => {
    clearTimer(state.timer);
    state.timer = setTimer(check, Math.max(0, state.deadline - clock()));
  };
  function check() {
    if (!state || clock() < state.deadline) return;
    const id = state.id;
    clear();
    onExpire(id);
  }
  return {
    shown(reply) {
      clear();
      const seconds = reply?.question?.expires_in_s;
      if (typeof seconds !== "number") return;
      state = { id: reply.question.id, ms: seconds * 1000, deadline: clock() + seconds * 1000, timer: null };
      schedule();
    },
    check,
    spoke(id, ok) {
      if (!ok || !state || state.id !== id || clock() >= state.deadline) return;
      state.deadline = clock() + state.ms;
      schedule();
    },
    live() {
      return state ? state.id : null;
    },
  };
}

/** Тіло POST /api/speak: під живим вужчим питанням — з його `question_id`. */
export function speakBody(text, part, questionId) {
  return questionId ? { text, part, question_id: questionId } : { text, part };
}

/** Надсилання без інтернету, поки вужче питання `replyTo` живе: питання лишається (AC-62). */
export function offlineUnder(expiry, replyTo, answer) {
  return Boolean(answer?.offline && replyTo && expiry.live() === replyTo.id);
}
