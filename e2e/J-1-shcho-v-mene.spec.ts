/**
 * J-1 «Що в мене є», walked on a phone from the journey's text alone (.engine/journeys/J-1-shcho-v-mene.md, v1).
 *
 * Written by the slice tester in mode `journey`, blind to the code. It touches only what is public: the URL, the
 * visible text, the screen's `data-state`, and the browser's own microphone, speaker and network.
 *
 * The readings it takes are the questions of its hand-in. The file is sealed only after they are answered.
 *  Q1  The account is the walker's test account (walker@mamamemory.invalid) on a revision with WALKER_TOKEN (the
 *      mamamemory-walker service), its tools flag on. Its Calendar and Tasks are the emulator a fresh revision seeds
 *      (walker-seed: «Лікар» today 23:00–23:30, «Перукар» tomorrow 15:00–16:00, the tasks «Купити ліки» and
 *      «Подзвонити нотаріусу»). Before it writes anything, a test reads the account's address in the window
 *      «Вийти з акаунта …?» and closes it with «ні»; on any other account it stops red before a write.
 *  Q2  What she cannot make in the app is test data of that account (J-2, J-3). What she can make, the test makes
 *      the way she would: a task with «Додай задачу «…»», a week plan with «Сплануй мені тиждень», whose answer
 *      asks her something.
 *  Q3  The journeys share that one account, and a new phrase takes down the question pending for it (J-2 2b), so no
 *      two journey tests run at the same time: the project's Playwright configuration runs one worker.
 *  Q4  The screen's state is the `data-state` of the outermost visible element that carries one (the conversation's
 *      shell, as e2e-seam defers it), and it is the kind from the journey's column «Вид»: S1, S3 `ideal`; S2, S8
 *      `processing`; S4 `empty`; S5, S6, S10 `error`; S7 `listening`; S9 `no-input`; S11 `offline`; S12 `partial`.
 *  Q5  The records a test makes carry no `[e2e]` prefix: they live in the walker's emulator, which the next
 *      revision seeds anew, and a prefix would change the very names the journeys match.
 *  Q6  «Чує вміст картки» (AC-4): the page starts sound on 🔊 — a media element's play(), Web Audio's start(), or
 *      speechSynthesis.speak() — and the same button, now ⏹, stops it.
 *  Q7  The halves of AC-5 that need a fault the walker's emulator cannot make — the calendar not answering, Google's
 *      sign-in gone stale — are the owner's walk; the spec walks «немає інтернету» on the phone itself.
 *
 *  Voice: she says every phrase as the journey walks it (steps 2–4; step 6 «Так само голосом»): 🎤, the browser's
 *      fake microphone, ➤, /api/transcribe answered with the phrase (200 {text}), then ➤ again once «Перевірте текст
 *      і натисніть ➤ ще раз.» is shown. The journey shows no text field — S1 is «розмова, 🎤 ➤ ＋, «Що я вмію»»
 *      (objection round 1, eval-switch; as J-4's in round 1 of sign-out-phrase).
 *
 * The operator's run supplies BASE_URL (the revision under test) and E2E_STORAGE_STATE (the walker's login file).
 * «нічого не сказала» is the server's own answer to an empty recording.
 */
import { test, expect, devices, type Locator, type Page, type Route } from '@playwright/test';

const BASE_URL = process.env.BASE_URL ?? 'https://base-url-is-not-set.invalid';
const APP_HOST = new URL(BASE_URL).host;
const STORAGE_STATE = process.env.E2E_STORAGE_STATE;
const TEST_ACCOUNT_EMAIL = 'walker@mamamemory.invalid'; // Q1

const SECOND = 1_000;
const MINUTE = 60 * SECOND;
const TURN = 2 * MINUTE; // one answer of the real model, its fallback included
const API = /\/api\//;

// What she sees, word for word from the journey (J-1 «Розмова-приклад», «Стани», «Відхилення»).
const THINKING = 'Думаю…';
const LISTENING = 'Слухаю… Натисніть ➤, коли закінчите.';
const RECOGNISING = 'Розпізнаю…';
const CHECK_TEXT = 'Перевірте текст і натисніть ➤ ще раз.';
const NOT_HEARD = 'Не почула. Натисніть 🎤 і скажіть ще раз.';
const MIC_REFUSED = 'Не вдалося ввімкнути мікрофон. Попросіть допомогти дозволити мікрофон.';
const OFFLINE = "Немає інтернету. Спробуйте, коли з'явиться.";
const WEEK = 'На цей тиждень';
const TODAY = 'На сьогодні';
const TASKS_HEADING = 'Задачі в списку';
const NO_TASKS = 'Відкритих задач немає.';
const UNTIMED = 'Задачі без часу';
const WHAT_I_CAN = 'Що я вмію';

// What she asks.
const WEEK_QUESTION = 'Що в мене на цей тиждень?';
const TODAY_QUESTION = 'що в мене сьогодні?';
const NO_PERIOD = 'які плани?'; // 4a
const TASKS_QUESTION = 'Які в мене задачі?';
const OTHER_WORDS = ['що в списку справ?', 'покажи задачі']; // 4b

// The walker's calendar (walker-seed): «Лікар» today at 23:00, a task nobody's test touches.
const SEEDED_EVENT = 'Лікар';
const SEEDED_TIME = '23:00';
const SEEDED_TASK = 'Подзвонити нотаріусу';
// The tasks this file makes (Q2, Q5): one with today's date, one without a date.
const DATED_TASK = 'Оплатити світло';
const UNDATED_TASK = 'Полити квіти';

const MONTHS = ['січня', 'лютого', 'березня', 'квітня', 'травня', 'червня', 'липня', 'серпня', 'вересня', 'жовтня', 'листопада', 'грудня'];
const WEEKDAY = /(Понеділок|Вівторок|Середа|Четвер|П['’]ятниця|Субота|Неділя),? \d{1,2} \S+/i;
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
  launchOptions: {
    args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', '--autoplay-policy=no-user-gesture-required'],
  },
});
test.describe.configure({ timeout: 25 * MINUTE });

type Kind = 'ideal' | 'processing' | 'empty' | 'error' | 'partial' | 'listening' | 'no-input' | 'offline';
type Entry = { button: boolean; text: string };
type Task = { title: string; due: string };

// ------------------------------------------------------------------ what the spec reads

const flat = (text: string): string => text.replace(/\s+/g, ' ').trim();
const escape = (text: string): string => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/** The visible text of the screen, lines kept. */
async function screenText(page: Page): Promise<string> {
  return (await page.locator('body').innerText()).replace(/[ \t ]+/g, ' ');
}

function times(text: string, what: string | RegExp): number {
  if (typeof what === 'string') return flat(text).split(what).length - 1;
  return (flat(text).match(new RegExp(what.source, `${what.flags.replace('g', '')}g`)) ?? []).length;
}

/** The lines of the screen below her last message holding `phrase`. */
function linesAfter(text: string, phrase: string): string[] {
  const lines = text.split('\n').map(flat).filter(Boolean);
  const wanted = flat(phrase).toLowerCase();
  let at = -1;
  lines.forEach((line, index) => {
    if (line.toLowerCase().includes(wanted)) at = index;
  });
  return at < 0 ? [] : lines.slice(at + 1);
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

/** Whether the last text starting with `upper` ends above the last text starting with `lower`. */
async function above(page: Page, upper: string, lower: string): Promise<boolean> {
  return page.evaluate(
    ([upper, lower]) => {
      const norm = (text: string): string => text.replace(/\s+/g, ' ').trim().toLowerCase();
      let top: DOMRect | null = null;
      let bottom: DOMRect | null = null;
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        const text = norm(node.textContent ?? '');
        const range = document.createRange();
        range.selectNodeContents(node);
        if (text.startsWith(norm(upper))) top = range.getBoundingClientRect();
        if (text.startsWith(norm(lower))) bottom = range.getBoundingClientRect();
      }
      return top !== null && bottom !== null && top.bottom <= bottom.top + 1;
    },
    [upper, lower],
  );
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

const DUE = /^до \d{1,2} \S+$/;
const DUE_AT_END = /^(.*\S)\s+(до \d{1,2} \S+)$/;

/** The rows of a tasks card: a title, and «до <день> <місяць>» beside a task with a date. */
function taskRows(entries: Entry[]): Task[] {
  const rows: Task[] = [];
  for (const { text } of entries.slice(1)) {
    if (ICON.test(text)) continue;
    if (DUE.test(text) && rows.length > 0) {
      rows[rows.length - 1].due = text;
      continue;
    }
    const split = text.match(DUE_AT_END);
    rows.push(split ? { title: split[1], due: split[2] } : { title: text, due: '' });
  }
  return rows;
}

/** Today in her time zone, as the app writes a date: «19 листопада». */
function berlinToday(): { day: number; month: string; text: string } {
  const parts = new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Berlin', day: 'numeric', month: 'numeric' }).formatToParts(new Date());
  const day = Number(parts.find((part) => part.type === 'day')?.value ?? '0');
  const month = MONTHS[Number(parts.find((part) => part.type === 'month')?.value ?? '0') - 1] ?? '';
  return { day, month, text: `${day} ${month}` };
}

/** «до <день> <місяць>» for `date`; the month may be cut short, as the journey's picture shows («до 20 лист»). */
function dueOn(due: string, date: { day: number; month: string }): boolean {
  const found = due.match(/^до (\d{1,2}) (\S+?)\.?$/);
  return found !== null && Number(found[1]) === date.day && found[2].length >= 3 && date.month.startsWith(found[2]);
}

// ------------------------------------------------------------------ what she presses

const sendButton = (page: Page): Locator => page.locator('button', { hasText: '➤' }).filter({ visible: true }).first();
const micButton = (page: Page): Locator => page.locator('button', { hasText: '🎤' }).filter({ visible: true }).first();
const addButton = (page: Page): Locator => page.locator('button', { hasText: '＋' }).filter({ visible: true }).first();
const speaker = (page: Page, icon: string): Locator => page.locator('button', { hasText: icon }).filter({ visible: true }).last();
const named = (page: Page, name: string): Locator => page.getByRole('button', { name, exact: true }).filter({ visible: true });

/** Whether a field on the screen holds `phrase` — the recognised text may be shown in one (S8). */
async function inField(page: Page, phrase: string): Promise<boolean> {
  return page.evaluate(
    (wanted) =>
      Array.from(document.querySelectorAll('input, textarea')).some((field) =>
        (field as HTMLInputElement).value.toLowerCase().includes(wanted),
      ),
    phrase.toLowerCase(),
  );
}

/** Step 1, S1: the conversation as it opens — 🎤 ➤ (the journey shows no text field). */
async function expectOpened(page: Page): Promise<void> {
  await expect(micButton(page), '🎤').toBeVisible();
  await expect(sendButton(page), '➤').toBeVisible();
  expect(new URL(page.url()).host, "the app's own screen").toBe(APP_HOST);
  await expectState(page, 'ideal', 'S1');
}

async function open(page: Page): Promise<void> {
  await page.goto('/');
  await expectOpened(page);
}

/** She closes the app and opens it again. */
async function reopen(page: Page): Promise<Page> {
  const context = page.context();
  await page.close();
  const again = await context.newPage();
  await open(again);
  return again;
}

/** Q1: the window «Вийти з акаунта …?» names the walker, and «ні» closes it; nothing is written before this. */
async function mustBeWalker(page: Page): Promise<void> {
  const question = /Вийти з акаунта (\S+@[^\s?]+)\?/;
  const signOut = named(page, 'Вийти').first();
  if (!(await signOut.isVisible())) await page.getByText(WHAT_I_CAN, { exact: true }).filter({ visible: true }).first().click();
  await signOut.click();
  const box = page
    .locator('*')
    .filter({ hasText: question })
    .filter({ has: page.getByRole('button', { name: 'ні', exact: true }) })
    .last();
  await expect(box, 'the window «Вийти з акаунта …?»').toBeVisible();
  expect(flat(await box.innerText()).match(question)?.[1], 'the walk writes only into the test account (Q1)').toBe(TEST_ACCOUNT_EMAIL);
  await box.getByRole('button', { name: 'ні', exact: true }).click();
  await expect(page.getByText(question)).toBeHidden();
  await open(page);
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
 * Steps 2–3 (Voice): 🎤 — «Слухаю…», she speaks `phrase`, ➤ — the recognised text and «Перевірте текст…» (S8).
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
  await onScreen(page, LISTENING, '🎤 listens (S7)');
  await page.waitForTimeout(2 * SECOND); // she speaks
  await sendButton(page).click();
  await onScreen(
    page,
    CHECK_TEXT,
    `the recognised «${phrase}» to check (S8)`,
    async () => times(await screenText(page), phrase) > times(before, phrase) || (await inField(page, phrase)),
  );
}

/** She says a phrase (Voice: 🎤, she speaks, ➤, ➤ again) — her phrase on the right; returns the screen as it was before. */
async function send(page: Page, phrase: string): Promise<string> {
  const before = await screenText(page);
  const mine = await herCount(page, phrase);
  await listen(page, phrase);
  await sendButton(page).click(); // step 4: ➤ again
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

/** A phrase whose answer the journey does not write (a task added, a plan begun): waits until the app has answered. */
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

/** Steps 2–3: 🎤, she speaks `phrase`, ➤ — «Слухаю…», «Розпізнаю…», then the text and «Перевірте текст…». */
async function speak(page: Page, phrase: string): Promise<void> {
  let recognise: () => void = () => undefined;
  const recognised = new Promise<void>((resolve) => {
    recognise = resolve;
  });
  await page.route(
    '**/api/transcribe',
    async (route) => {
      await recognised;
      await route.fulfill({ status: 200, contentType: 'application/json; charset=utf-8', body: JSON.stringify({ text: phrase }) });
    },
    { times: 1 },
  );
  await micButton(page).click();
  await expect(page.getByText(LISTENING)).toBeVisible(); // step 2
  await expectState(page, 'listening', 'S7');
  await page.waitForTimeout(2 * SECOND); // she speaks
  await sendButton(page).click();
  await expect(page.getByText(RECOGNISING)).toBeVisible(); // step 3
  await expectState(page, 'processing', 'S8, «Розпізнаю…»');
  recognise();
  await expect(page.getByText(CHECK_TEXT)).toBeVisible();
  await expect
    .poll(async () => (await inField(page, phrase)) || (await screenText(page)).includes(phrase), {
      message: `the recognised text «${phrase}» before she sends it`,
      timeout: MINUTE,
    })
    .toBe(true);
  await expectState(page, 'processing', 'S8, the text and «Перевірте текст…»');
}

/** Step 4 after step 3: ➤ again — her phrase on the right, «Думаю…» (S2). Returns the screen as it was before. */
async function sendSpoken(page: Page, phrase: string): Promise<string> {
  const before = await screenText(page);
  const mine = await herCount(page, phrase);
  const release = await holdNextPost(page);
  await sendButton(page).click();
  await expect
    .poll(() => herCount(page, phrase), { message: `her «${phrase}» on the right of the conversation`, timeout: MINUTE })
    .toBeGreaterThan(mine);
  await expect(page.getByText(THINKING)).toBeVisible();
  await expectState(page, 'processing', 'S2');
  await release();
  return before;
}

/** Her tasks as the app lists them (step 6). */
async function openTasks(page: Page, phrase = TASKS_QUESTION): Promise<Task[]> {
  const now = await ask(page, phrase, new RegExp(`${TASKS_HEADING}|${escape(NO_TASKS)}`), `«${phrase}»: the card «${TASKS_HEADING}» (S3) or «${NO_TASKS}» (S4)`);
  if (flat(now).lastIndexOf(NO_TASKS) > flat(now).lastIndexOf(TASKS_HEADING)) return [];
  return taskRows(await card(page, TASKS_HEADING));
}

/** A day's card «На сьогодні» holding the walker's «Лікар» with its time (steps 4–5). */
async function expectTodayCard(page: Page): Promise<void> {
  const today = flat((await card(page, TODAY)).map((entry) => entry.text).join(' '));
  expect(today, `the card «${TODAY}»`).toMatch(new RegExp(`^${TODAY}`));
  expect(today, 'the event with its time').toMatch(new RegExp(`${SEEDED_TIME}\\s+${SEEDED_EVENT}|${SEEDED_EVENT}\\s+${SEEDED_TIME}`));
}

// ------------------------------------------------------------------ the journey

test('J-1#AC-1, step 1: a week plan left with a question open — opening the app shows 🎤 ➤ ＋ and «Що я вмію», and no question or plan of the planning', async ({
  page,
}) => {
  await open(page);
  await mustBeWalker(page);
  await expect(micButton(page), '🎤').toBeVisible();
  await expect(addButton(page), '＋').toBeVisible();
  await expect(page.getByText(WHAT_I_CAN, { exact: true }).filter({ visible: true }).first()).toBeVisible();
  const fresh = new Set((await screenText(page)).split('\n').map(flat));

  const phrase = 'Сплануй мені тиждень';
  const planning = linesAfter(await said(page, phrase), phrase).filter((line) => !fresh.has(line) && !ICON.test(line) && line.length >= 8);
  expect(planning.join(' '), 'Given (Q2): the week plan waits for her answer to a question').toContain('?');

  const again = await reopen(page); // J-1#AC-1: she opens the app
  const shown = flat(await screenText(again));
  for (const line of planning) expect(shown, `nothing of the planning on the opened screen: «${line}»`).not.toContain(line);
  await expect(named(again, 'так'), 'no question of the planning').toHaveCount(0);
  await expect(named(again, 'ні')).toHaveCount(0);
  await expect(micButton(again), '🎤').toBeVisible();
  await expect(addButton(again), '＋').toBeVisible();
  await expect(again.getByText(WHAT_I_CAN, { exact: true }).filter({ visible: true }).first()).toBeVisible();
  await expectState(again, 'ideal', 'S1');
});

test('J-1#AC-6 and J-1#AC-2, steps 2–5: 🎤, «Що в мене на цей тиждень?», ➤, ➤ — the recognised text, her question on the right, then the card «На цей тиждень» with days, events and their time, «Задачі без часу»', async ({
  page,
}) => {
  await open(page);
  await mustBeWalker(page);
  await said(page, `Додай задачу «${DATED_TASK}» на ${berlinToday().text}`); // Given (Q2): a task dated this week

  await speak(page, WEEK_QUESTION); // J-1#AC-6: the recognised text and «Перевірте текст і натисніть ➤ ще раз.»
  const before = await sendSpoken(page, WEEK_QUESTION); // J-1#AC-6: after the second ➤, her phrase on the right
  await answered(page, before, WEEK, `the card «${WEEK}» (step 5)`);
  await expectState(page, 'ideal', 'S3');

  const week = await card(page, WEEK); // J-1#AC-2
  const lines = week.map((entry) => entry.text);
  const text = flat(lines.join(' '));
  expect(await above(page, WEEK_QUESTION, WEEK), 'her question, and the card under it').toBe(true);
  expect(text, 'the days of the week').toMatch(WEEKDAY);
  expect(text, 'events with their time').toMatch(new RegExp(`${SEEDED_TIME}\\s+${SEEDED_EVENT}|${SEEDED_EVENT}\\s+${SEEDED_TIME}`));
  const untimed = lines.findIndex((line) => line.startsWith(UNTIMED));
  expect(untimed, `the section «${UNTIMED}»`).toBeGreaterThan(0);
  expect(lines.slice(untimed + 1).join(' '), `the task dated this week, under «${UNTIMED}»`).toContain(DATED_TASK);
  await expect(speaker(page, '🔊'), '🔊 under the card').toBeVisible();
});

test('J-1#AC-8 and 4a, steps 4–5: «що в мене сьогодні?» and, with no period, «які плани?» — the card «На сьогодні» with the events and their time', async ({
  page,
}) => {
  await open(page);
  await ask(page, TODAY_QUESTION, TODAY, `the card «${TODAY}»`); // J-1#AC-8
  await expectState(page, 'ideal', 'S3');
  await expectTodayCard(page); // J-1#AC-8
  await ask(page, NO_PERIOD, TODAY, `4a: «${NO_PERIOD}» — the card for today`);
  await expectState(page, 'ideal', 'S3');
  await expectTodayCard(page);
});

test('J-1#AC-3 and 4b, step 6: «Які в мене задачі?», «що в списку справ?», «покажи задачі» — the card «Задачі в списку» with every open task, «до <день> <місяць>» beside the one with a date', async ({
  page,
}) => {
  await open(page);
  await mustBeWalker(page);
  const today = berlinToday();
  await said(page, `Додай задачу «${DATED_TASK}» на ${today.text}`); // Given (Q2): a task with a date …
  await said(page, `Додай задачу «${UNDATED_TASK}»`); // … and one without

  for (const phrase of [TASKS_QUESTION, ...OTHER_WORDS]) {
    const rows = await openTasks(page, phrase); // J-1#AC-3; 4b with other words
    await expectState(page, 'ideal', 'S3');
    const titles = rows.map((row) => row.title);
    expect(titles, `«${phrase}»: the open tasks`).toEqual(expect.arrayContaining([DATED_TASK, UNDATED_TASK, SEEDED_TASK]));
    const dated = rows.filter((row) => row.title === DATED_TASK);
    expect(
      dated.some((row) => dueOn(row.due, today)),
      `«до ${today.text}» beside «${DATED_TASK}»`,
    ).toBe(true);
    expect(rows.filter((row) => row.title === UNDATED_TASK).every((row) => row.due === ''), `no date beside «${UNDATED_TASK}»`).toBe(true);
  }
});

test('J-1#AC-4, step 7: 🔊 under the card — she hears the card, the button becomes ⏹, and the same press stops it', async ({ page }) => {
  await page.addInitScript(() => {
    const record = window as unknown as { soundLog: string[]; soundMedia: HTMLMediaElement[] };
    record.soundLog = [];
    record.soundMedia = [];
    const play = HTMLMediaElement.prototype.play;
    HTMLMediaElement.prototype.play = function (this: HTMLMediaElement) {
      record.soundLog.push('start');
      record.soundMedia.push(this);
      return play.call(this);
    };
    const pause = HTMLMediaElement.prototype.pause;
    HTMLMediaElement.prototype.pause = function (this: HTMLMediaElement) {
      record.soundLog.push('stop');
      return pause.call(this);
    };
    const start = AudioBufferSourceNode.prototype.start;
    AudioBufferSourceNode.prototype.start = function (this: AudioBufferSourceNode, ...args: [number?, number?, number?]) {
      record.soundLog.push('start');
      return start.apply(this, args);
    };
    const stop = AudioScheduledSourceNode.prototype.stop;
    AudioScheduledSourceNode.prototype.stop = function (this: AudioScheduledSourceNode, when?: number) {
      record.soundLog.push('stop');
      return stop.call(this, when);
    };
    const synth = window.speechSynthesis;
    if (synth) {
      const speakAloud = synth.speak.bind(synth);
      const cancel = synth.cancel.bind(synth);
      synth.speak = (utterance: SpeechSynthesisUtterance) => {
        record.soundLog.push(`start ${utterance.text}`);
        speakAloud(utterance);
      };
      synth.cancel = () => {
        record.soundLog.push('stop');
        cancel();
      };
    }
  });
  const sound = (): Promise<string[]> => page.evaluate(() => (window as unknown as { soundLog: string[] }).soundLog);

  await open(page);
  await ask(page, TODAY_QUESTION, TODAY, `the card «${TODAY}»`);
  await expectTodayCard(page);
  const from = (await sound()).length; // what sounded while she spoke her question is not the card (Voice)
  const sinceCard = async (): Promise<string[]> => (await sound()).slice(from);
  await speaker(page, '🔊').click(); // J-1#AC-4
  await expect(speaker(page, '⏹'), 'the button becomes ⏹').toBeVisible();
  await expect.poll(async () => (await sinceCard()).some((event) => event.startsWith('start')), { message: 'she hears the card (Q6)' }).toBe(true);
  const spoken = (await sinceCard()).filter((event) => event.startsWith('start ')).join(' ');
  if (spoken) expect(spoken, 'what is spoken is the card').toContain(SEEDED_EVENT);
  const started = from + (await sinceCard()).findIndex((event) => event.startsWith('start'));
  await speaker(page, '⏹').click(); // J-1#AC-4: the same press stops it
  const silent = (): Promise<boolean> =>
    page.evaluate((started) => {
      const record = window as unknown as { soundLog: string[]; soundMedia: HTMLMediaElement[] };
      const stopped = record.soundLog.slice(started + 1).includes('stop');
      const quiet = record.soundMedia.length > 0 && record.soundMedia.every((media) => media.paused || media.ended);
      return stopped || (quiet && !window.speechSynthesis?.speaking);
    }, started);
  await expect.poll(silent, { message: 'the sound stops' }).toBe(true);
  await expect(speaker(page, '🔊'), 'and the button is 🔊 again').toBeVisible();
  await expect(page.locator('button', { hasText: '⏹' }).filter({ visible: true })).toHaveCount(0);
});

test('J-1#AC-7 and 3a, steps 2–3: 🎤, nothing said, ➤ — «Не почула. Натисніть 🎤 і скажіть ще раз.», and 🎤 listens again', async ({ page }) => {
  await page.route(
    '**/api/transcribe',
    async (route) => {
      const response = await route.fetch({ postData: Buffer.alloc(0) }); // the recording held nothing she said
      await route.fulfill({ response });
    },
    { times: 1 },
  );
  await open(page);
  await micButton(page).click();
  await expect(page.getByText(LISTENING)).toBeVisible();
  await expectState(page, 'listening', 'S7');
  await page.waitForTimeout(2 * SECOND);
  await sendButton(page).click();
  await expect(page.getByText(NOT_HEARD)).toBeVisible(); // J-1#AC-7, 3a
  await expectState(page, 'no-input', 'S9');
  await micButton(page).click();
  await expect(page.getByText(LISTENING)).toBeVisible(); // S9 → 🎤 → S7
  await expectState(page, 'listening', 'S7');
});

test('J-1#AC-7 and 2b, step 2: the microphone is not allowed — on 🎤 «Не вдалося ввімкнути мікрофон. Попросіть допомогти дозволити мікрофон.»', async ({
  page,
}) => {
  await page.addInitScript(() => {
    const refused = (): Promise<MediaStream> => Promise.reject(new DOMException('Permission denied', 'NotAllowedError'));
    if (navigator.mediaDevices) navigator.mediaDevices.getUserMedia = refused;
    const permissions = navigator.permissions;
    if (permissions) {
      const query = permissions.query.bind(permissions);
      permissions.query = (descriptor: PermissionDescriptor) =>
        descriptor.name === ('microphone' as PermissionName)
          ? Promise.resolve({ name: 'microphone', state: 'denied', onchange: null } as unknown as PermissionStatus)
          : query(descriptor);
    }
  });
  await open(page);
  await micButton(page).click();
  await expect(page.getByText(MIC_REFUSED)).toBeVisible(); // J-1#AC-7, 2b
  await expectState(page, 'error', 'S10');
  await expect(page.getByText(LISTENING)).toBeHidden();
});

test('J-1#AC-5 and 4c, steps 4–5: no internet — «Немає інтернету. Спробуйте, коли з\'явиться.», and once it is back she asks again and sees her week', async ({
  page,
  context,
}) => {
  await open(page);
  await listen(page, WEEK_QUESTION); // steps 2–3, while the phone is online
  await context.setOffline(true); // 4c is a step-4 deviation: S2 «немає мережі → S11»; S8 has no such exit
  await sendButton(page).click(); // step 4: ➤ again, with no internet
  await expect(page.getByText(OFFLINE)).toBeVisible(); // J-1#AC-5: what happened and what to do
  await expectState(page, 'offline', 'S11');
  await context.setOffline(false);
  await ask(page, WEEK_QUESTION, WEEK, `4c: back to step 2 — the card «${WEEK}»`);
  await expectState(page, 'ideal', 'S3');
  // J-1#AC-5, its other two halves — the calendar not answering (5b, «Не вдалося прочитати…») and Google's sign-in gone
  // stale (5c, «Щоб показати план, увійдіть знову.» and «Увійти») — need a fault the walker's emulator cannot make:
  // the owner's walk (Q7).
});
