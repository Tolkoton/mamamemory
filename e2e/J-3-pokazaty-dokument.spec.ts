/**
 * J-3 «Показати документ», walked on a phone from the journey's text alone
 * (.engine/journeys/J-3-pokazaty-dokument.md, v2).
 *
 * Written by the slice tester in mode `journey`, blind to the code. It touches only what is public: the URL, the
 * visible text, the screen's `data-state`, the address the document comes from (`/api/files/…`, f6-tools S6), and the
 * browser's own microphone and network.
 *
 * The readings it takes are the questions of its hand-in. The file is sealed only after they are answered.
 *  Q1  The account is the walker's test account (walker@mamamemory.invalid) on a revision with WALKER_TOKEN (the
 *      mamamemory-walker service), its tools flag on. This journey only reads.
 *  Q2  Its cases and files are test data of that account, made by no step of the journey (adding a file has no
 *      journey): «пані Шмідт» — notes and one photo of analyses, of 13 листопада; «пан Вольф» — three documents
 *      with different short descriptions and different dates, one of them analyses; «Ремонт кухні» — notes only;
 *      «Робота» — the résumé (PDF) of 15 листопада, stored without a short description (added before descriptions);
 *      a photo of a car's interior of 7 листопада in no case; and no other file.
 *  Q3  The journeys share that one account, so no two journey tests run at the same time: one worker.
 *  Q4  The screen's state is the `data-state` of the outermost visible element that carries one (the conversation's
 *      shell, as e2e-seam defers it), the kind from the journey's column «Вид»: S1, S3, S4, S11 `ideal`; S2
 *      `processing`; S5, S8 `question`; S6 `empty`; S7, S9 `error`; S10 `offline`.
 *  Q7  The halves of AC-5 and AC-9 that need another account's case or résumé are the owner's walk; the spec
 *      asserts the walker's half: a case or a document this account does not have, and a list of its own files only.
 *  Q9  «Файл не відкривається» (3a, AC-13) is the document's own address failing when the phone fetches it: the
 *      spec answers `/api/files/…` with 500, and the conversation says so in S7's words.
 *  Voice: she says every phrase the way J-1 walks it (J-1 steps 2–4; S1 «розмова, 🎤 ➤ ＋», «говорить → S2»): 🎤,
 *      the browser's fake microphone, ➤, /api/transcribe answered with the phrase (200 {text}), then ➤ again once
 *      «Перевірте текст і натисніть ➤ ще раз.» is shown. The journey shows no text field (objection round 1,
 *      eval-switch; as J-4's in round 1 of sign-out-phrase): «nothing lies over the conversation» is asked of 🎤.
 *
 * The operator's run supplies BASE_URL (the revision under test) and E2E_STORAGE_STATE (the walker's login file).
 */
import { test, expect, devices, type Locator, type Page, type Route } from '@playwright/test';

const BASE_URL = process.env.BASE_URL ?? 'https://base-url-is-not-set.invalid';
const APP_HOST = new URL(BASE_URL).host;
const STORAGE_STATE = process.env.E2E_STORAGE_STATE;

const SECOND = 1_000;
const MINUTE = 60 * SECOND;
const TURN = 2 * MINUTE; // one answer of the real model, its fallback included
const API = /\/api\//;
const FILES = /\/api\/files\//;

// What she sees, word for word from the journey (J-3 «Розмова-приклад», «Стани», «Відхилення», «Приймання»).
const THINKING = 'Думаю…';
const FULL_SCREEN = 'Відкрити на весь екран';
const CLOSE = 'Закрити';
const FILES_HEADING = 'Справи й файли';
const NO_CASE = 'Без справи';
const NOTES_ONLY = 'лише записи';
const notesOnly = (name: string): string => `У справі «${name}» немає документів, лише записи.`;
const NO_SUCH_CASE = "Не знайшла такої справи. Скажіть ім'я чи назву інакше.";
const noDocument = (word: string): RegExp =>
  new RegExp(`Не знайшла документа «[^»]*${word}[^»]*»\\. Скажіть інакше чи спитайте «які в мене файли\\?»\\.`, 'iu');
const CANNOT_OPEN = 'Не вдалося відкрити документ. Спробуйте ще раз чи спитайте «які в мене файли?».';
const label = (name: string, date: string): RegExp => new RegExp(`${name}\\s*·\\s*${date}`, 'iu');

// The walker's cases and files (Q2).
const SCHMIDT = 'пані Шмідт';
const SCHMIDT_DATE = '13 листопада';
const WOLF = 'пан Вольф';
const KITCHEN = 'Ремонт кухні';
const WORK = 'Робота';
const CV_DATE = '15 листопада';
const CAR_DATE = '7 листопада';
const SEEDED_FILES = 6; // one of пані Шмідт, three of пан Вольф, the résumé, the photo in no case

// What she asks.
const ABOUT_SCHMIDT = 'Що ми знаємо про пані Шмідт?';
const THE_DOCUMENT = 'Покажи мені сам документ';
const MY_CV = 'Покажи моє резюме';
const MY_FILES = 'Які в мене файли?';

// J-1's words, for the way she speaks (Voice).
const LISTENING = 'Слухаю… Натисніть ➤, коли закінчите.';
const CHECK_TEXT = 'Перевірте текст і натисніть ➤ ще раз.';

const MEDIA = 'img, iframe, embed, object, canvas, video';
const ICON = /^[\p{Extended_Pictographic}️‍\s＋➤]+$/u;

// The phone: an iPhone 13's screen on Chromium (the persona's phone is Android, so its browser is Chrome).
const { defaultBrowserType: _phoneBrowser, ...PHONE_SCREEN } = devices['iPhone 13'];
const PHONE = { ...PHONE_SCREEN, locale: 'uk-UA', timezoneId: 'Europe/Berlin' };

test.use({
  ...PHONE,
  browserName: 'chromium',
  baseURL: BASE_URL,
  storageState: STORAGE_STATE,
  permissions: ['microphone'],
  launchOptions: { args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'] },
});
test.describe.configure({ timeout: 20 * MINUTE });

type Kind = 'ideal' | 'processing' | 'question' | 'empty' | 'error';
type Entry = { button: boolean; text: string };
type Served = { status: number; type: string };
type Section = { heading: string; rows: string[]; notesOnly: boolean };

// ------------------------------------------------------------------ what the spec reads

const flat = (text: string): string => text.replace(/\s+/g, ' ').trim();

/** The visible text of the screen, lines kept. */
async function screenText(page: Page): Promise<string> {
  return (await page.locator('body').innerText()).replace(/[ \t ]+/g, ' ');
}

function times(text: string, what: string | RegExp): number {
  if (typeof what === 'string') return flat(text).split(what).length - 1;
  return (flat(text).match(new RegExp(what.source, `${what.flags.replace('g', '')}g`)) ?? []).length;
}

/** The screen's text below her last message holding `phrase`, in one line. */
function below(text: string, phrase: string): string {
  const lines = text.split('\n').map(flat).filter(Boolean);
  const wanted = flat(phrase).toLowerCase();
  let at = -1;
  lines.forEach((line, index) => {
    if (line.toLowerCase().includes(wanted)) at = index;
  });
  return at < 0 ? '' : lines.slice(at + 1).join(' ');
}

/** The screen's state (Q4): the `data-state` of the outermost visible element that carries one. */
async function screenState(page: Page): Promise<string | null> {
  return page.evaluate(() => {
    for (const element of Array.from(document.querySelectorAll('[data-state]'))) {
      const box = element.getBoundingClientRect();
      if (box.width > 0 && box.height > 0 && getComputedStyle(element).visibility !== 'hidden') return element.getAttribute('data-state');
    }
    return null;
  });
}

async function expectState(page: Page, kind: Kind, why: string): Promise<void> {
  await expect.poll(() => screenState(page), { message: `the screen's data-state is ${kind} (${why})`, timeout: TURN }).toBe(kind);
}

/** Her messages: the texts drawn in the right half of the screen, outside buttons and fields. */
async function herMessages(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const width = document.documentElement.clientWidth;
    const found: string[] = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const text = (node.textContent ?? '').replace(/\s+/g, ' ').trim();
      const host = node.parentElement;
      if (!text || !host || host.closest('button, [role="button"], a, input, textarea, select, script, style, template, [hidden]')) continue;
      const range = document.createRange();
      range.selectNodeContents(node);
      const box = range.getBoundingClientRect();
      if (box.width > 0 && box.height > 0 && box.left > width * 0.1 && box.left + box.width / 2 > width / 2) found.push(text);
    }
    return found;
  });
}

async function herCount(page: Page, phrase: string): Promise<number> {
  const wanted = flat(phrase).toLowerCase();
  return (await herMessages(page)).filter((text) => text.toLowerCase() === wanted).length;
}

/** The latest card whose heading starts with `heading`: its texts in order, each marked whether it is a button. */
async function card(page: Page, heading: string): Promise<Entry[]> {
  return page.evaluate((heading) => {
    const norm = (text: string): string => text.replace(/\s+/g, ' ').trim();
    let title: Node | null = null;
    const all = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let node = all.nextNode(); node; node = all.nextNode()) if (norm(node.textContent ?? '').startsWith(heading)) title = node;
    let box = title?.parentElement ?? null;
    if (!title || !box) return [];
    while (box.parentElement && norm(box.parentElement.innerText).startsWith(heading)) box = box.parentElement;
    const entries: { button: boolean; text: string }[] = [];
    let last: Element | null = null;
    let reached = false;
    const inside = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
    for (let node = inside.nextNode(); node; node = inside.nextNode()) {
      reached = reached || node === title;
      const text = norm(node.textContent ?? '');
      const host = node.parentElement;
      if (!reached || !text || !host || host.closest('[hidden], script, style, template')) continue;
      if (host.getClientRects().length === 0 || getComputedStyle(host).visibility === 'hidden') continue;
      const press = host.closest('button, [role="button"], a');
      if (press && press === last) entries[entries.length - 1].text += ` ${text}`;
      else entries.push({ button: press !== null, text });
      last = press;
    }
    return entries;
  }, heading);
}

/** The card «Справи й файли» by sections: a heading that is not a button, its file rows that are. */
function sections(entries: Entry[]): Section[] {
  const found: Section[] = [];
  for (const { button, text } of entries.slice(1)) {
    if (ICON.test(text)) continue;
    if (button) {
      if (found.length === 0) found.push({ heading: '', rows: [], notesOnly: false });
      found[found.length - 1].rows.push(flat(text));
    } else if (text.toLowerCase().startsWith(NOTES_ONLY) && found.length > 0) {
      found[found.length - 1].notesOnly = true;
    } else if (text.toLowerCase().includes(NOTES_ONLY)) {
      found.push({ heading: text.split(/\s*[—·:,(-]\s*лише записи/iu)[0], rows: [], notesOnly: true });
    } else {
      found.push({ heading: text, rows: [], notesOnly: false });
    }
  }
  return found;
}

/** The file row's two parts: «що це за документ · дата». */
function rowParts(row: string): { what: string; date: string } {
  const at = row.lastIndexOf('·');
  return at < 0 ? { what: row, date: '' } : { what: flat(row.slice(0, at)), date: flat(row.slice(at + 1)) };
}

/** What the phone fetches from the document's address. */
function watchFiles(page: Page): Served[] {
  const served: Served[] = [];
  page.on('response', (response) => {
    if (FILES.test(new URL(response.url()).pathname)) served.push({ status: response.status(), type: response.headers()['content-type'] ?? '' });
  });
  return served;
}

async function mediaCount(page: Page): Promise<number> {
  return page.locator(MEDIA).filter({ visible: true }).count();
}

/** Whether a field on the screen holds `phrase` — the recognised text may be shown in one (J-1 S8). */
async function inField(page: Page, phrase: string): Promise<boolean> {
  return page.evaluate(
    (wanted) =>
      Array.from(document.querySelectorAll('input, textarea')).some((field) =>
        (field as HTMLInputElement).value.toLowerCase().includes(wanted),
      ),
    phrase.toLowerCase(),
  );
}

/**
 * Whether a press on 🎤 reaches it (nothing lies over the conversation). 🎤 is brought into view first, as her press
 * brings it: below the fold of the phone's screen a point is no point of the screen (objection round 2,
 * sign-out-phrase). In view, whatever lies over 🎤 — the document on the whole screen included — is what the point finds.
 */
async function micReachable(page: Page): Promise<boolean> {
  const mic = micButton(page);
  if ((await mic.count()) === 0) return false;
  await mic.scrollIntoViewIfNeeded();
  return mic.evaluate((button) => {
    const area = button.getBoundingClientRect();
    if (area.width === 0 || area.height === 0) return false;
    const top = document.elementFromPoint(area.x + area.width / 2, area.y + area.height / 2);
    return top !== null && (top === button || button.contains(top));
  });
}

// ------------------------------------------------------------------ what she presses

const sendButton = (page: Page): Locator => page.locator('button', { hasText: '➤' }).filter({ visible: true }).first();
const micButton = (page: Page): Locator => page.locator('button', { hasText: '🎤' }).filter({ visible: true }).first();
const named = (page: Page, name: string): Locator => page.getByRole('button', { name, exact: true }).filter({ visible: true });
const fileRows = (page: Page): Locator => page.getByRole('button').filter({ hasText: '·' }).filter({ visible: true });

/** S1: the conversation as it opens — 🎤 ➤ (the journey shows no text field). */
async function open(page: Page): Promise<void> {
  await page.goto('/');
  await expect(micButton(page), '🎤').toBeVisible();
  await expect(sendButton(page), '➤').toBeVisible();
  expect(new URL(page.url()).host, "the app's own screen").toBe(APP_HOST);
  await expectState(page, 'ideal', 'S1');
}

/** Holds the page's next POST to the app until the returned function is called; every other request passes. */
async function holdNextPost(page: Page): Promise<() => Promise<void>> {
  let release: () => void = () => undefined;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  let held = false;
  await page.route(API, async (route: Route): Promise<void> => {
    if (held || route.request().method() !== 'POST') return route.fallback();
    held = true;
    await gate;
    return route.fallback();
  });
  return async () => {
    release();
  };
}

/** Waits until the screen shows `what` (word for word, across its lines) and `ready` holds. */
async function onScreen(page: Page, what: string, message: string, ready: () => Promise<boolean> = async () => true): Promise<void> {
  await expect.poll(async () => flat(await screenText(page)).includes(what) && (await ready()), { message, timeout: MINUTE }).toBe(true);
}

/**
 * J-1 steps 2–3 (Voice): 🎤 — «Слухаю…», she speaks `phrase`, ➤ — the recognised text and «Перевірте текст…».
 * /api/transcribe answers with `phrase`.
 */
async function listen(page: Page, phrase: string): Promise<void> {
  const before = await screenText(page);
  await page.route(
    '**/api/transcribe',
    (route) => route.fulfill({ status: 200, contentType: 'application/json; charset=utf-8', body: JSON.stringify({ text: phrase }) }),
    { times: 1 },
  );
  await micButton(page).click();
  await onScreen(page, LISTENING, '🎤 listens (J-1 S7)');
  await page.waitForTimeout(2 * SECOND); // she speaks
  await sendButton(page).click();
  await onScreen(
    page,
    CHECK_TEXT,
    `the recognised «${phrase}» to check (J-1 S8)`,
    async () => times(await screenText(page), phrase) > times(before, phrase) || (await inField(page, phrase)),
  );
}

/** She says a phrase (Voice: 🎤, she speaks, ➤, ➤ again) — her phrase on the right; returns the screen as it was before. */
async function send(page: Page, phrase: string): Promise<string> {
  const before = await screenText(page);
  const mine = await herCount(page, phrase);
  await listen(page, phrase);
  await sendButton(page).click(); // ➤ again
  await expect
    .poll(() => herCount(page, phrase), { message: `her «${phrase}» on the right of the conversation`, timeout: MINUTE })
    .toBeGreaterThan(mine);
  return before;
}

/** Waits for one more `answer` on the screen than there was `before`, the app done thinking; returns the screen. */
async function answered(page: Page, before: string, answer: string | RegExp, what: string): Promise<string> {
  let now = '';
  await expect
    .poll(
      async () => {
        now = await screenText(page);
        return times(now, answer) > times(before, answer) && !now.includes(THINKING);
      },
      { message: what, timeout: TURN },
    )
    .toBe(true);
  return now;
}

async function ask(page: Page, phrase: string, answer: string | RegExp, what: string): Promise<string> {
  return answered(page, await send(page, phrase), answer, what);
}

/** A phrase whose answer the journey writes only in outline (a case told): waits until the app has answered. */
async function said(page: Page, phrase: string): Promise<string> {
  await send(page, phrase);
  const shown = flat((await screenText(page)).split(THINKING).join(''));
  let now = '';
  await expect
    .poll(
      async () => {
        now = await screenText(page);
        return !now.includes(THINKING) && flat(now) !== shown && (await screenState(page)) !== 'processing';
      },
      { message: `the app answers «${phrase}»`, timeout: TURN },
    )
    .toBe(true);
  return now;
}

/** Step 1: «Що ми знаємо про пані Шмідт?» — the case told from its materials. */
async function aboutSchmidt(page: Page): Promise<void> {
  const told = below(await said(page, ABOUT_SCHMIDT), ABOUT_SCHMIDT);
  expect(told, 'the case is told from its materials (Given: пані Шмідт, Q2)').not.toBe('');
  expect(told, 'the case is found').not.toContain('Не знайшла');
}

/** S3: a document of `kind` in the conversation, its case and date beside it, and «Відкрити на весь екран». */
async function expectDocument(
  page: Page,
  served: Served[],
  since: { served: number; media: number; screen: string },
  kind: 'image' | 'pdf',
  caption: RegExp,
  what: string,
): Promise<void> {
  // A PDF may come as the file itself or drawn as a picture of its page; a photo comes as a picture.
  const fits = (entry: Served): boolean =>
    entry.status === 200 && (entry.type.startsWith('image/') || (kind === 'pdf' && entry.type.includes('pdf')));
  await expect.poll(() => served.slice(since.served).some(fits), { message: `${what}: the phone gets the ${kind} from the app`, timeout: TURN }).toBe(true);
  await expect.poll(() => mediaCount(page), { message: `${what}: the document itself in the conversation`, timeout: MINUTE }).toBeGreaterThan(since.media);
  if (kind === 'image') {
    const shown = page.locator('img').filter({ visible: true }).last();
    await expect
      .poll(() => shown.evaluate((image) => (image as HTMLImageElement).naturalWidth), { message: `${what}: the photo is drawn`, timeout: MINUTE })
      .toBeGreaterThan(0);
  }
  await answered(page, since.screen, caption, `${what}: its case and date ${caption}`);
  await expect(named(page, FULL_SCREEN).last(), `${what}: «${FULL_SCREEN}»`).toBeVisible();
  await expectState(page, 'ideal', 'S3');
}

async function mark(page: Page, served: Served[]): Promise<{ served: number; media: number; screen: string }> {
  return { served: served.length, media: await mediaCount(page), screen: await screenText(page) };
}

/** S4: the document over the whole screen, «Закрити», the conversation under it. */
async function expectFullScreen(page: Page): Promise<void> {
  await expect(named(page, CLOSE).last(), `«${CLOSE}»`).toBeVisible();
  const largest = await page
    .locator(MEDIA)
    .filter({ visible: true })
    .evaluateAll((elements) =>
      Math.max(0, ...elements.map((element) => {
        const box = element.getBoundingClientRect();
        return Math.max(box.width / window.innerWidth, box.height / window.innerHeight);
      })),
    );
  expect(largest, 'the document fills the screen').toBeGreaterThanOrEqual(0.9);
  expect(await micReachable(page), 'the conversation is under the document').toBe(false);
  await expectState(page, 'ideal', 'S4');
}

/** S1 again: the conversation, nothing over it. */
async function expectConversation(page: Page, why: string): Promise<void> {
  await expect(page.getByRole('button', { name: CLOSE, exact: true }).filter({ visible: true }), why).toHaveCount(0);
  expect(new URL(page.url()).host, "the app's own screen").toBe(APP_HOST);
  await expect.poll(() => micReachable(page), { message: `${why}: the conversation, nothing over it` }).toBe(true);
  await expectState(page, 'ideal', 'S1');
}

/** Steps 8–9: «Які в мене файли?» — the card «Справи й файли» by sections. */
async function myFiles(page: Page): Promise<Section[]> {
  await ask(page, MY_FILES, FILES_HEADING, `the card «${FILES_HEADING}» (S11)`);
  await expectState(page, 'ideal', 'S11');
  return sections(await card(page, FILES_HEADING));
}

function section(found: Section[], heading: string): Section {
  const match = found.find((entry) => entry.heading.toLowerCase() === heading.toLowerCase());
  expect(match, `the section «${heading}», its heading not a button`).toBeTruthy();
  return match ?? { heading, rows: [], notesOnly: false };
}

// ------------------------------------------------------------------ the journey

test('J-3#AC-1 and J-3#AC-2, steps 1–5: after «Що ми знаємо про пані Шмідт?», «Покажи мені сам документ» — the photo in the conversation with «пані Шмідт · 13 листопада»; on the whole screen; «Закрити» and «назад» back to the conversation', async ({
  page,
}) => {
  const served = watchFiles(page);
  await open(page);
  await aboutSchmidt(page); // step 1

  const since = await mark(page, served);
  const release = await holdNextPost(page);
  await send(page, THE_DOCUMENT); // step 2
  await expect(page.getByText(THINKING)).toBeVisible();
  await expectState(page, 'processing', 'S2');
  await release();
  await expectDocument(page, served, since, 'image', label(SCHMIDT, SCHMIDT_DATE), 'J-3#AC-1, step 3'); // J-3#AC-1

  await named(page, FULL_SCREEN).last().click(); // step 4
  await expectFullScreen(page); // J-3#AC-2
  await named(page, CLOSE).last().click(); // step 5
  await expectConversation(page, 'J-3#AC-2: «Закрити» — back to the conversation');

  await named(page, FULL_SCREEN).last().click();
  await expectFullScreen(page);
  await page.goBack(); // S4: Android «назад»
  await expectConversation(page, 'S4, «назад» — back to the conversation');
});

test('J-3#AC-3, 2b: «Покажи документ пана Вольфа», three documents in the case — the case once, three different rows «опис · дата»; pressed, the one she chose', async ({
  page,
}) => {
  const served = watchFiles(page);
  await open(page);
  const phrase = 'Покажи документ пана Вольфа';
  const before = await screenText(page);
  const rowsBefore = await fileRows(page).count();
  await send(page, phrase);
  await expect.poll(() => fileRows(page).count(), { message: 'J-3#AC-3: the list of the case', timeout: TURN }).toBe(rowsBefore + 3);
  const now = await answered(page, before, new RegExp(WOLF, 'iu'), 'the case named over the list');
  await expectState(page, 'question', 'S5');
  expect(times(below(now, phrase), new RegExp(WOLF, 'iu')), 'J-3#AC-3: the case named once, over the list').toBe(1);

  const rows = (await fileRows(page).allInnerTexts()).slice(-3).map(flat);
  expect(new Set(rows).size, 'J-3#AC-3: the rows are different').toBe(3);
  for (const row of rows) {
    const { what, date } = rowParts(row);
    expect(what, `J-3#AC-3: «${row}» says what the document is`).not.toBe('');
    expect(date, `J-3#AC-3: «${row}» has its date`).toMatch(/^\d{1,2} \S+/u);
  }

  const chosen = rowParts(rows[1]);
  const since = await mark(page, served);
  await fileRows(page).nth(rowsBefore + 1).click(); // J-3#AC-3: she presses one
  await expect.poll(() => served.slice(since.served).some((entry) => entry.status === 200), { message: 'the document she chose', timeout: TURN }).toBe(true);
  await expect.poll(() => mediaCount(page), { message: 'J-3#AC-3: that document in the conversation', timeout: MINUTE }).toBeGreaterThan(since.media);
  await answered(page, since.screen, label(WOLF, chosen.date), `J-3#AC-3: the one she chose — «${WOLF} · ${chosen.date}»`);
  await expect(named(page, FULL_SCREEN).last()).toBeVisible();
  await expectState(page, 'ideal', 'S3');
});

test('J-3#AC-4 and J-3#AC-5, 2a: a case with notes only — «У справі «Ремонт кухні» немає документів, лише записи.»; a case not found — «Не знайшла такої справи. Скажіть ім\'я чи назву інакше.»', async ({
  page,
}) => {
  await open(page);
  await ask(page, `Покажи документ справи ${KITCHEN}`, notesOnly(KITCHEN), 'J-3#AC-4: no documents, only notes');
  await expectState(page, 'empty', 'S6');
  await ask(page, 'Покажи документ справи пані Цукерберг', NO_SUCH_CASE, 'J-3#AC-4: the case is not found');
  await expectState(page, 'empty', 'S6');
  // J-3#AC-5: the walker's half — a case this account does not have is «Не знайшла такої справи. …», and nothing tells
  // whether it exists anywhere. A case that does exist under another account is the owner's walk (Q7).
});

test('J-3#AC-6 and J-3#AC-10, steps 6–7, 2d, 2f: «Покажи моє резюме», the case never mentioned — the résumé, added before short descriptions, in the conversation with «Робота · 15 листопада»', async ({
  page,
}) => {
  const served = watchFiles(page);
  await open(page);
  const since = await mark(page, served);
  await send(page, MY_CV); // step 6
  await expectDocument(page, served, since, 'pdf', label(WORK, CV_DATE), 'J-3#AC-6 and J-3#AC-10, step 7');
});

test('J-3#AC-7, J-3#AC-10, J-3#AC-9, steps 8–9: «Які в мене файли?» — «Робота» with the résumé described and «15 листопада», «Без справи» with the photo of «7 листопада», a case of notes «лише записи», and no file of another account', async ({
  page,
}) => {
  await open(page);
  const found = await myFiles(page);
  const work = section(found, WORK); // J-3#AC-7
  const cv = work.rows.map(rowParts).find((row) => row.date.startsWith(CV_DATE));
  expect(cv, `J-3#AC-7: «${WORK}» — the résumé of ${CV_DATE}`).toBeTruthy();
  expect(cv?.what ?? '', 'J-3#AC-10: its description, not an empty line').not.toBe('');
  expect(['файл', 'фото'], 'J-3#AC-10: a description, not «файл · дата»').not.toContain((cv?.what ?? '').toLowerCase());
  expect(cv?.what ?? '', 'J-3#AC-7: the description is of the résumé').toMatch(/резюме|CV|Леськів/iu);

  const loose = section(found, NO_CASE); // J-3#AC-7, 2e
  expect(loose.rows.map(rowParts).some((row) => row.date.startsWith(CAR_DATE)), `J-3#AC-7: «${NO_CASE}» — the photo of ${CAR_DATE}`).toBe(true);
  expect(section(found, KITCHEN).notesOnly, `S11: «${KITCHEN}» — «${NOTES_ONLY}»`).toBe(true);
  for (const row of found.flatMap((entry) => entry.rows)) expect(rowParts(row).what, `S11: «${row}» says what the file is`).not.toBe('');

  // J-3#AC-9, the list's half: the walker's own files and nothing else (the owner's files share the database).
  expect(found.flatMap((entry) => entry.rows), 'J-3#AC-9: only the files of this account (Q2)').toHaveLength(SEEDED_FILES);
});

test('J-3#AC-11, 2e: on the card «Справи й файли» she presses the photo with no case — that very photo in the conversation, «Без справи · 7 листопада»', async ({ page }) => {
  const served = watchFiles(page);
  await open(page);
  const found = await myFiles(page);
  const photo = section(found, NO_CASE).rows.find((row) => rowParts(row).date.startsWith(CAR_DATE)) ?? '';
  expect(photo, `Given: the photo of ${CAR_DATE} in «${NO_CASE}»`).not.toBe('');
  const since = await mark(page, served);
  await fileRows(page).filter({ hasText: new RegExp(`·\\s*${CAR_DATE}`, 'u') }).last().click(); // J-3#AC-11
  await expectDocument(page, served, since, 'image', label(NO_CASE, CAR_DATE), 'J-3#AC-11: the file she pressed');
});

test('J-3#AC-8 and J-3#AC-9, 2d: «Покажи мій паспорт», no file like it — «Не знайшла документа «…». Скажіть інакше чи спитайте «які в мене файли?».»', async ({ page }) => {
  await open(page);
  await ask(page, 'Покажи мій паспорт', noDocument('паспорт'), 'J-3#AC-8');
  await expectState(page, 'empty', 'S6');
  // J-3#AC-9: the walker's half is this answer for a document the account does not have; «покажи моє резюме» on an
  // account whose résumé lies only in another account is the owner's walk (Q7).
});

test('J-3#AC-12, 2g: about пані Шмідт just now, analyses in her case and in пан Вольф\'s — «Покажи аналізи» shows hers', async ({ page }) => {
  const served = watchFiles(page);
  await open(page);
  await aboutSchmidt(page);
  const phrase = 'Покажи аналізи';
  const since = await mark(page, served);
  await send(page, phrase);
  await expectDocument(page, served, since, 'image', label(SCHMIDT, SCHMIDT_DATE), 'J-3#AC-12: the analyses of пані Шмідт');
  expect(below(await screenText(page), phrase), 'J-3#AC-12: not those of пан Вольф').not.toMatch(/Вольф/iu);
});

test('J-3#AC-13, 3a: the file does not open — «Не вдалося відкрити документ. Спробуйте ще раз чи спитайте «які в мене файли?».», and «Які в мене файли?» leads on', async ({
  page,
}) => {
  const broken = (route: Route): Promise<void> => route.fulfill({ status: 500, contentType: 'text/plain', body: '' });
  await page.route(FILES, broken); // Q9
  await open(page);
  await aboutSchmidt(page);
  await send(page, THE_DOCUMENT);
  await expect(page.getByText(CANNOT_OPEN).last(), 'J-3#AC-13').toBeVisible({ timeout: TURN });
  await expectState(page, 'error', 'S7');
  await page.unroute(FILES, broken);
  await myFiles(page); // 3a: the way on to another file
});
