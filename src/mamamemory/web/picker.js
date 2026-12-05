// Feedback 014: Android may unload the page while the camera is open; the page then loads anew and the picked photo is
// gone. The pick is remembered before the picker opens and forgotten when a file (or a cancel) comes back; a page that
// loads with a pick still open says so, once.
export const LOST_TEXT = "Фото не дійшло: поки була відкрита камера, телефон перезапустив застосунок. Натисніть ＋ і спробуйте ще раз.";

const KEY = "mm_picking";
const FRESH_MS = 15 * 60_000;

export function markPicking(storage, now) {
  try { storage.setItem(KEY, String(now)); } catch { /* no storage — nothing to remember */ }
}

export function clearPicking(storage) {
  try { storage.removeItem(KEY); } catch { /* no storage */ }
}

export function lostOnLoad(storage, now) {
  let started;
  try {
    started = storage.getItem(KEY);
    storage.removeItem(KEY);
  } catch {
    return false;
  }
  const at = Number(started);
  return started !== null && Number.isFinite(at) && now - at >= 0 && now - at < FRESH_MS;
}
