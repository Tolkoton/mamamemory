// help.js — кнопка «Що я вмію» (calm-open): гайд з `GET /api/guide`. Повертає лише текст — показ гайду не чіпає
// очікуваного питання (`reply_to`).

/** `{text}` — гайд; `"login"` — сесії немає (401); `null` — інша відповідь чи мережа впала. */
export async function loadGuide(fetchFn) {
  try {
    const response = await fetchFn("/api/guide");
    if (response.status === 401) return "login";
    if (!response.ok) return null;
    const body = await response.json();
    const guide = { text: body.reply.text };
    if (typeof body.email === "string" && body.email) guide.email = body.email;
    return guide;
  } catch {
    return null;
  }
}

/** Кнопка «Що я вмію» перемикає один блок гайду (add-simply): прихований — відкрити, показаний — сховати. */
export function nextGuide(shown) {
  return shown ? "close" : "open";
}

const SIGN_OUT_TAIL = "Ваші справи й файли залишаться; щоб повернутися, треба буде знову увійти через Google.";

/** Питання вікна виходу (sign-out) з адресою акаунта; без адреси — без неї. */
export function signOutQuestion(email) {
  const address = typeof email === "string" ? email.trim() : "";
  return address ? `Вийти з акаунта ${address}? ${SIGN_OUT_TAIL}` : `Вийти з акаунта? ${SIGN_OUT_TAIL}`;
}

// Крок вікна за станом і подією; чого тут немає — той самий стан без дії (sign-out, I2).
const SIGN_OUT_STEPS = {
  "closed open": ["asking", "push"],
  "asking yes": ["leaving", "post"],
  "asking no": ["closed", "back"],
  "asking outside": ["closed", "back"],
  "asking popstate": ["closed", "none"],
  "leaving popstate": ["closed", "reload"],
};

/** Крок вікна виходу (sign-out): `{state, effect}` за станом `closed | asking | leaving` і подією. */
export function nextSignOut(state, event) {
  const step = SIGN_OUT_STEPS[`${state} ${event}`];
  return step ? { state: step[0], effect: step[1] } : { state, effect: "none" };
}
