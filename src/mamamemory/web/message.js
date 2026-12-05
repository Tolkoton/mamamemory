// message.js — F3 S1: тіло повідомлення з `message_id` і кнопка «так» під «Створити справу?». Чистий модуль,
// без DOM: `fetch` і генератор id — параметрами. Не робить: показу (це app.js), голосу.

/** Кнопка «так» під відповіддю: план — POST /api/plan/confirm, «Створити справу?» — /api/case/confirm. */
export function yesButton(reply) {
  if (reply.plan) {
    return { url: "/api/plan/confirm", body: { plan_id: reply.plan.plan_id, fingerprint: reply.plan.fingerprint } };
  }
  if (reply.question && reply.question.kind === "case" && reply.text !== ASK_WHICH) {
    return { url: "/api/case/confirm", body: { material_id: reply.question.id } };
  }
  return null;
}

const ASK_WHICH = "У яку справу покласти?";

/** Кнопки відмови під питаннями справ (J-3 v3 S12, S14; відгук 011): під «Створити справу «X»?» — «ні», під «У яку
 *  справу покласти?» — «Не треба»; обидві — POST /api/case/answer: матеріал без справи, нічого не створено. */
export function caseButtons(reply) {
  if (!reply || !reply.question || reply.question.kind !== "case") return [];
  const [label, answer] = reply.text === ASK_WHICH ? ["Не треба", "не треба"] : ["ні", "ні"];
  return [{ label, url: "/api/case/answer", body: { material_id: reply.question.id, answer } }];
}

const YES_WORDS = new Set(["так", "да", "добре", "давай", "ок", "окей", "записуй", "запиши", "записуйте", "а"]);
const YES_CORE = new Set(["так", "да", "записуй", "запиши", "записуйте"]);

/** Згода словами (plan-edit-more), те саме правило, що `planning.plan_yes`: регістр, пунктуація й пробіли — геть
 *  (як `matching.normal`), кожне слово — з YES_WORDS, хоч одне — з YES_CORE. */
export function planYes(text) {
  const words = String(text ?? "")
    .toLowerCase()
    .replace(/[^\p{L}\p{N}_\s'ʼ’]/gu, " ")
    .split(/\s+/u)
    .filter(Boolean);
  return words.length > 0 && words.every((w) => YES_WORDS.has(w)) && words.some((w) => YES_CORE.has(w));
}

/** Відповідь на «ні» над живою пропозицією `proposal` (остання показана відповідь з `plan`): її питання, без `plan`,
 *  `state: "ideal"` — сторінка ставить нову пару «так» «ні» (plan-edit-more). */
export function revives(reply, proposal) {
  if (!reply || !proposal || !proposal.question || !reply.question) return false;
  const asked = reply.question;
  return asked.kind === "plan" && asked.id === proposal.question.id && !reply.plan && reply.state === "ideal";
}

/** Кнопки під уточненням (clarify): фраза варіанта → POST /api/clarify {clarify_id, option}. З `conversation`
 * (recent-turns) кнопки під питанням дії несуть id розмови. */
/** Кнопка «ні» під пропозицією плану (plan-edit-exits): те саме, що сказати «ні» — фраза «ні» з `reply_to`
 *  цієї пропозиції; `message_id` додає натиск. Без пропозиції — `null`. */
export function noButton(reply, conversation) {
  if (!reply || !reply.plan || !reply.question) return null;
  return { label: "ні", url: "/api/message", body: { text: "ні", reply_to: nextReplyTo(reply), conversation } };
}

export function clarifyButtons(reply, conversation, newId) {
  const asked = reply && reply.question;
  if (asked && (asked.kind === "when" || asked.kind === "which_task") && Array.isArray(reply.choices)) {
    // when-exits: кнопка — фраза з її підпису («Скасувати» → «скасувати») з `reply_to` цього питання; тіло —
    // фабрика, яку натиск кличе в ту мить: новий `message_id` на кожен натиск.
    const replyTo = nextReplyTo(reply);
    return reply.choices.map((label) => ({
      label,
      url: "/api/message",
      body: (makeId = newId) => ({
        text: label === "Скасувати" ? "скасувати" : label,
        reply_to: replyTo,
        message_id: makeId ? makeId() : undefined,
        conversation,
      }),
    }));
  }
  if (reply.question && reply.question.kind === "action" && Array.isArray(reply.choices)) {
    // Питання дії (F6 S3a): «так» / «ні» → POST /api/action/answer.
    return reply.choices.map((label) => ({
      label,
      url: "/api/action/answer",
      body: { action_id: reply.question.id, answer: label, ...(conversation ? { conversation } : {}) },
    }));
  }
  if (!reply.question || reply.question.kind !== "clarify" || !Array.isArray(reply.choices)) return [];
  return reply.choices.map((label, i) => ({
    label,
    url: "/api/clarify",
    body: { clarify_id: reply.question.id, option: i + 1 },
  }));
}

/** `reply_to` наступного повідомлення — питання останньої відповіді; відповідь без питання його скидає. */
export function nextReplyTo(reply) {
  if (!reply || !reply.question) return null;
  const { kind, id, fingerprint } = reply.question;
  return { kind, id, fingerprint };
}

/** Надсилає повідомлення з новим `message_id` (і id розмови, коли даний — recent-turns); обрив мережі — ще одна
 * спроба з тим самим тілом (і id). */
export async function sendMessage(fetchFn, newId, text, replyTo, conversation, shown) {
  const body = JSON.stringify({
    text,
    reply_to: replyTo,
    message_id: newId(),
    ...(conversation ? { conversation } : {}),
    ...(shown ? { shown } : {}),
  });
  const request = () =>
    fetchFn("/api/message", { method: "POST", headers: { "Content-Type": "application/json" }, body });
  try {
    return await request();
  } catch {
    return await request();
  }
}
