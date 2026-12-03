// reveal.js — basics-1127 (J-1 v3 AC-10): як показати найновішу відповідь між прибитими рядками. Чистий, без DOM.

/** "end" — відповідь уміщається між рядками, видно її кінець з 🔊 і кнопками над полем; інакше "start" — від
 *  заголовка. `replyHeight`, `visibleHeight` — у пікселях. */
export function revealBlock(replyHeight, visibleHeight) {
  return visibleHeight > 0 && replyHeight <= visibleHeight ? "end" : "start";
}
