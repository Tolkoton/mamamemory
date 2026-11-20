/**
 * J-2 «Змінити чи видалити», walked on a phone from the journey's text alone
 * (.engine/journeys/J-2-zminyty-chy-vydalyty.md, v3, the owner's «Все так» of 2026-11-19).
 *
 * Written by the slice tester in mode `journey`, blind to the code. It touches only what is public: the URL, the
 * visible text, the screen's `data-state`, and the browser's own microphone and network.
 *
 * The readings it takes are the questions of its hand-in. The file is sealed only after they are answered.
 *  Q1  The account is the walker's test account (walker@mamamemory.invalid) on a revision with WALKER_TOKEN (the
 *      mamamemory-walker service), its tools flag on. Its Calendar and Tasks are the emulator a fresh revision seeds
 *      (walker-seed: «Лікар» today 23:00–23:30, «Перукар» tomorrow 15:00–16:00, the tasks «Купити ліки» and
 *      «Подзвонити нотаріусу»). Every test first reads the account's address in the window «Вийти з акаунта …?» and
 *      closes it with «ні»; on any other account it stops red before anything is asked, added or removed.
 *  Q2  What she cannot make in the app is test data of the walker's emulator: a second «Перукар» the day after
 *      tomorrow 10:00–11:00 (4a, AC-8: two events of one name), and a monthly task «Finanzamt Umsatzsteuer, Miete»
 *      that, deleted or marked done, puts the next one of the same name a month later, as Google does (3b, AC-16,
 *      AC-18). The walker's «Лікар» today at 23:00 stands in for the journey's «Лікар» on Tuesday at 14:00. Every
 *      other task a test needs it adds the way she would («Додай задачу «…»») and removes again, and a seeded task
 *      it marks done or removes («Купити ліки») it adds back: a green test leaves the account as it found it.
 *  Q3  The journeys share that one account, and a new phrase takes down the question pending for it (2b), so no
 *      two journey tests run at the same time: the project's Playwright configuration runs one worker.
 *  Q4  The screen's state is the `data-state` of the outermost visible element that carries one (the conversation's
 *      shell, as e2e-seam defers it), the kind from the journey's column «Вид»: S1, S4, S8, S11 `ideal`; S2
 *      `processing`; S3, S6, S9, S10 `question`; S5, S14 `no-match`; S7, S13 `error`. The voice steps of J-1 keep
 *      J-1's kinds (S7 `listening`, S8 `processing`).
 *  Q5  The tasks a test adds carry no `[e2e]` prefix: they live in the walker's emulator, which the next revision
 *      seeds anew, and a prefix would change the very matching this journey is about (1d: the same letters without
 *      spaces, «більше половини названих слів»).
 *  Q8  A series asks in the app's own order: AC-24's «test 1», «test 2», «test 3» are read from the questions as
 *      they come, and «першу» (AC-25) is the first task of the list on the screen. The lists are the walker's whole
 *      list, so AC-25 and AC-26 walk the list as it is, more than the journey's two tasks.
 *
 *  Voice: she says every phrase the way J-1 walks it (J-2 step 3 «голосом — так само, як у J-1: 🎤, «так», ➤, ➤»):
 *      🎤, the browser's fake microphone, ➤, /api/transcribe answered with the phrase (200 {text}), then ➤ again once
 *      «Перевірте текст і натисніть ➤ ще раз.» is shown. The journey shows no text field — S1 is «розмова, 🎤 ➤ ＋»
 *      (objection round 1, eval-switch; as J-4's in round 1 of sign-out-phrase). «так» and «ні» are pressed where
 *      the journey presses them.
 *
 * The operator's run supplies BASE_URL (the revision under test) and E2E_STORAGE_STATE (the walker's login file).
 * The journey's phrase «видали тестові таски» is said with the word the three tasks share: «Видали задачі test».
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

// What she sees, word for word from the journey (J-2 «Розмова-приклад», «Стани», «Відхилення», «Приймання»).
const THINKING = 'Думаю…';
const DELETING = 'Видаляю…';
const NOTHING = 'Добре, нічого не змінюю.';
const NO_LONGER = 'Питання вже не діє.';
const HINT = 'Скажіть назву інакше чи спитайте «які в мене задачі?», щоб побачити список.';
const WHICH_ONE = 'Не зрозуміла, котру саме. Скажіть її назву.';
const deleteQuestion = (title: string): string => `Видалити задачу «${title}»?`;
const deleted = (title: string): string => `Видалила «${title}».`;
const completeQuestion = (title: string): string => `Позначити «${title}» виконаною?`;
const completed = (title: string): string => `Позначила «${title}» виконаною.`;
const guessQuestion = (title: string): string => `Може, «${title}»? Видалити її?`;
const kept = (title: string): string => `Добре, «${title}» лишаю.`;
const notFound = (word: string): RegExp =>
  new RegExp(`Не знайшла задачі чи події «[^»]*${word}[^»]*»\\. Скажіть назву інакше чи спитайте «які в мене задачі\\?», щоб побачити список\\.`, 'iu');
const moveQuestion = (event: string, from: string, day: string): RegExp =>
  new RegExp(`Перенести «${event}» з .{1,40}? ${from} на ${day}, \\d{1,2} \\S+, 10:00\\?`, 'u');

// J-1's words, where J-2 hands over to it (2b) or speaks (step 3 by voice).
const LISTENING = 'Слухаю… Натисніть ➤, коли закінчите.';
const RECOGNISING = 'Розпізнаю…';
const CHECK_TEXT = 'Перевірте текст і натисніть ➤ ще раз.';
const TODAY = 'На сьогодні';
const TASKS_HEADING = 'Задачі в списку';
const NO_TASKS = 'Відкритих задач немає.';
const WHAT_I_CAN = 'Що я вмію';

// The walker's calendar and tasks (walker-seed; Q2).
const DOCTOR = 'Лікар';
const DOCTOR_AT = '23:00';
const BARBER = 'Перукар';
const BARBER_TOMORROW = '15:00';
const BARBER_DAY_AFTER = '10:00';
const MEDICINE = 'Купити ліки';
const REPEATING = 'Finanzamt Umsatzsteuer, Miete';
// The tasks this file adds and removes again (Q2, Q5).
const ODD_NAME = 'aSXSA';
const SOAP = 'Купити мило';
const POTATOES = 'Купити бульбу';
const ELEPHANT = 'Купити слона'; // never added: «не знайдено зовсім»
const FOR_DAD = 'Купити ліки тату';
const SERIES = ['test 1', 'test 2', 'test 3'];

const MOVE_DOCTOR = 'Перенеси лікаря на четвер о десятій';
const THURSDAY = 'четвер';
const FRIDAY = "п['’]ятницю";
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
test.describe.configure({ timeout: 25 * MINUTE });

type Kind = 'ideal' | 'processing' | 'question' | 'no-match' | 'error' | 'listening';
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

function lastMatch(text: string, pattern: RegExp): RegExpMatchArray | null {
  const all = [...flat(text).matchAll(new RegExp(pattern.source, `${pattern.flags.replace('g', '')}g`))];
  return all.length > 0 ? all[all.length - 1] : null;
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

const titles = (rows: Task[]): string[] => rows.map((row) => row.title);
const sorted = (rows: Task[]): string[] => titles(rows).sort();

/** `event` at `time` in the app's answer below her `phrase`. */
function expectEvent(text: string, phrase: string, event: string, time: string, why: string): void {
  expect(below(text, phrase), why).toMatch(new RegExp(`${time}\\s+${event}|${event}\\s+${time}`, 'u'));
}

// ------------------------------------------------------------------ what she presses

const sendButton = (page: Page): Locator => page.locator('button', { hasText: '➤' }).filter({ visible: true }).first();
const micButton = (page: Page): Locator => page.locator('button', { hasText: '🎤' }).filter({ visible: true }).first();
const named = (page: Page, name: string): Locator => page.getByRole('button', { name, exact: true }).filter({ visible: true });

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

/** S1: the conversation as it opens — 🎤 ➤ (the journey shows no text field). */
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

/** Q1: the window «Вийти з акаунта …?» names the walker, and «ні» closes it; nothing is asked or written before this. */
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
        return times(now, answer) > times(before, answer) && !now.includes(THINKING) && !now.includes(DELETING);
      },
      { message: what, timeout: TURN },
    )
    .toBe(true);
  return now;
}

async function ask(page: Page, phrase: string, answer: string | RegExp, what: string): Promise<string> {
  return answered(page, await send(page, phrase), answer, what);
}

/** A phrase whose answer the journey does not write (a task added): waits until the app has answered. */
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

/** She presses «так» or «ні» of the question on the screen; her answer goes to the right. */
async function press(page: Page, answer: 'так' | 'ні', expected: string | RegExp, what: string): Promise<string> {
  const before = await screenText(page);
  const mine = await herCount(page, answer);
  await named(page, answer).last().click();
  await expect.poll(() => herCount(page, answer), { message: `her «${answer}» on the right`, timeout: MINUTE }).toBeGreaterThan(mine);
  return answered(page, before, expected, what);
}

/** The question's «так» and «ні», ready to be pressed. */
async function expectChoice(page: Page): Promise<void> {
  await expect(named(page, 'так').last(), '«так»').toBeEnabled();
  await expect(named(page, 'ні').last(), '«ні»').toBeEnabled();
}

/** Her tasks as the app lists them (J-1 step 6). */
async function openTasks(page: Page): Promise<Task[]> {
  const now = await ask(page, 'які в мене задачі?', new RegExp(`${TASKS_HEADING}|${escape(NO_TASKS)}`), `the card «${TASKS_HEADING}» or «${NO_TASKS}»`);
  if (flat(now).lastIndexOf(NO_TASKS) > flat(now).lastIndexOf(TASKS_HEADING)) return [];
  return taskRows(await card(page, TASKS_HEADING));
}

async function addTask(page: Page, title: string): Promise<void> {
  await said(page, `Додай задачу «${title}»`);
}

/** Removes a task this test added: «Видали задачу …», «так». */
async function removeTask(page: Page, title: string): Promise<void> {
  await ask(page, `Видали задачу ${title}`, deleteQuestion(title), `«${deleteQuestion(title)}»`);
  await press(page, 'так', deleted(title), `«${deleted(title)}»`);
}

/** Steps 2–3 of J-1, for the spoken «так» of step 3: 🎤, she speaks, ➤ — the text and «Перевірте текст…». */
async function speak(page: Page, phrase: string): Promise<void> {
  await page.route(
    '**/api/transcribe',
    (route) => route.fulfill({ status: 200, contentType: 'application/json; charset=utf-8', body: JSON.stringify({ text: phrase }) }),
    { times: 1 },
  );
  await micButton(page).click();
  await expect(page.getByText(LISTENING)).toBeVisible();
  await expectState(page, 'listening', 'J-1 S7');
  await page.waitForTimeout(2 * SECOND); // she speaks
  await sendButton(page).click();
  await expect(page.getByText(CHECK_TEXT)).toBeVisible();
  await expect
    .poll(async () => (await inField(page, phrase)) || (await screenText(page)).includes(phrase), {
      message: `the recognised «${phrase}» before she sends it`,
      timeout: MINUTE,
    })
    .toBe(true);
  await expect(page.getByText(RECOGNISING)).toBeHidden();
}

// ------------------------------------------------------------------ the journey

test.beforeEach(async ({ page }) => {
  await open(page);
  await mustBeWalker(page);
});

test('J-2#AC-1, J-2#AC-11, J-2#AC-2, steps 1–3: «Видали задачу aSXSA» — «Думаю…», then «Видалити задачу «aSXSA»?» with «так» «ні»; «повтори» the same; «так» — «Видаляю…», «Видалила «aSXSA».»', async ({
  page,
}) => {
  await addTask(page, ODD_NAME); // Given: a task «aSXSA» in her tasks
  expect(titles(await openTasks(page)), `Given: «${ODD_NAME}» in her tasks`).toContain(ODD_NAME);

  const phrase = `Видали задачу ${ODD_NAME}`;
  const release = await holdNextPost(page);
  const before = await send(page, phrase); // step 1: her phrase on the right
  await expect(page.getByText(THINKING)).toBeVisible();
  await expectState(page, 'processing', 'S2');
  await release();
  await answered(page, before, deleteQuestion(ODD_NAME), 'J-2#AC-1: the question about the task'); // step 2
  await expectState(page, 'question', 'S3');
  await expectChoice(page); // J-2#AC-1

  await ask(page, 'повтори', deleteQuestion(ODD_NAME), 'J-2#AC-11: the same question again'); // 2f
  await expectState(page, 'question', 'S3');
  await expectChoice(page); // J-2#AC-11: the same buttons
  expect(titles(await openTasks(page)), 'J-2#AC-1 and J-2#AC-11: the task is still there').toContain(ODD_NAME);

  await ask(page, phrase, deleteQuestion(ODD_NAME), 'J-2#AC-1 again, after the list took the question down');
  await expectChoice(page);
  const answeredYes = (await named(page, 'так').count()) - 1;
  const shown = await screenText(page);
  const mine = await herCount(page, 'так');
  const deleting = await holdNextPost(page);
  await named(page, 'так').last().click(); // step 3
  await expect.poll(() => herCount(page, 'так'), { message: '«так» on the right', timeout: MINUTE }).toBeGreaterThan(mine);
  await expect(page.getByText(DELETING)).toBeVisible();
  await deleting();
  const done = await answered(page, shown, deleted(ODD_NAME), `J-2#AC-2: «${deleted(ODD_NAME)}»`);
  await expectState(page, 'ideal', 'S4');
  expect(times(done, NO_LONGER), 'S11: the answered question no longer holds').toBeGreaterThan(times(shown, NO_LONGER));
  expect(titles(await openTasks(page)), 'J-2#AC-2: the task is gone').not.toContain(ODD_NAME);

  // J-2#AC-10, the question answered by a press: its old «так» pressed again changes nothing.
  const quiet = await screenText(page);
  await named(page, 'так').nth(answeredYes).click({ force: true });
  await page.waitForTimeout(5 * SECOND);
  const later = await screenText(page);
  expect(times(later, deleted(ODD_NAME)), 'J-2#AC-10: nothing is deleted again').toBe(times(quiet, deleted(ODD_NAME)));
  expect(later, 'J-2#AC-10: no new answer about the task').not.toContain(`Вже немає «${ODD_NAME}».`);
  await expect(page.getByText(NO_LONGER).first(), 'J-2#AC-10: she sees the question no longer holds').toBeVisible();
});

test('J-2#AC-14, J-2#AC-7, J-2#AC-10, 1d, 2d, 2b, 2e: «AS XSA» is «aSXSA»; closing the app takes the question away; «які плани?» takes it down; its old «так» deletes nothing; a spoken «так» deletes', async ({
  page,
}) => {
  await addTask(page, ODD_NAME);
  expect(titles(await openTasks(page)), `Given: «${ODD_NAME}» in her tasks`).toContain(ODD_NAME);

  await ask(page, 'Видали задачу AS XSA', deleteQuestion(ODD_NAME), 'J-2#AC-14: the same letters without spaces are the same task');
  await expectState(page, 'question', 'S3');
  await expectChoice(page); // J-2#AC-14

  page = await reopen(page); // J-2#AC-7, 2d: she closes the app with the question hanging
  await expect(page.getByText(deleteQuestion(ODD_NAME)), 'J-2#AC-7: no question').toBeHidden();
  await expect(named(page, 'так'), 'J-2#AC-7: no «так»').toHaveCount(0);
  expect(titles(await openTasks(page)), 'J-2#AC-7: nothing deleted').toContain(ODD_NAME);

  await ask(page, `Видали задачу ${ODD_NAME}`, deleteQuestion(ODD_NAME), 'the question again');
  await expectChoice(page);
  const oldYes = named(page, 'так').nth((await named(page, 'так').count()) - 1);
  const asked = await screenText(page);
  const plans = await ask(page, 'які плани?', TODAY, '2b: another phrase goes its own way — J-1 4a, the card for today'); // e2e.md's complaint
  expect(times(plans, NO_LONGER), '2b, S11: the question is taken down').toBeGreaterThan(times(asked, NO_LONGER));

  const quiet = await screenText(page);
  await oldYes.click({ force: true }); // J-2#AC-10, 2e
  await page.waitForTimeout(5 * SECOND);
  expect(await screenText(page), 'J-2#AC-10: nothing deleted').not.toContain(deleted(ODD_NAME));
  expect(times(await screenText(page), NO_LONGER), 'J-2#AC-10: she sees the question no longer holds').toBeGreaterThanOrEqual(times(quiet, NO_LONGER));
  await expect(page.getByText(NO_LONGER).first()).toBeVisible();
  expect(titles(await openTasks(page)), 'J-2#AC-10: the task is still there').toContain(ODD_NAME);

  await ask(page, `Видали задачу ${ODD_NAME}`, deleteQuestion(ODD_NAME), 'the question once more');
  await speak(page, 'так'); // step 3 by voice: 🎤, «так», ➤
  const before = await screenText(page);
  const mine = await herCount(page, 'так');
  await sendButton(page).click(); // ➤ again
  await expect.poll(() => herCount(page, 'так'), { message: 'the spoken «так» on the right', timeout: MINUTE }).toBeGreaterThan(mine);
  await answered(page, before, deleted(ODD_NAME), `J-2#AC-2 by voice: «${deleted(ODD_NAME)}»`);
  await expectState(page, 'ideal', 'S4');
  expect(titles(await openTasks(page)), 'J-2#AC-2: the task is gone').not.toContain(ODD_NAME);
});

test('J-2#AC-4 and J-2#AC-3, steps 4–5: «Перенеси лікаря на четвер о десятій» — from which day and time to which, «так» «ні»; «Ні», «стоп» or another phrase change nothing', async ({
  page,
}) => {
  const today = await ask(page, 'що в мене сьогодні?', TODAY, 'Given: the card for today');
  expectEvent(today, 'що в мене сьогодні?', DOCTOR, DOCTOR_AT, `Given: «${DOCTOR}» today at ${DOCTOR_AT}`);
  const question = moveQuestion(DOCTOR, DOCTOR_AT, THURSDAY);

  await ask(page, MOVE_DOCTOR, question, 'J-2#AC-4: «Перенести «Лікар» з <день> 23:00 на четвер, <дата>, 10:00?»'); // step 4
  await expectState(page, 'question', 'S3');
  await expectChoice(page); // J-2#AC-4
  await ask(page, 'Ні', NOTHING, 'J-2#AC-3: «ні»'); // step 5: «Ні» on the right, then the answer
  await expectState(page, 'ideal', 'S8');

  await ask(page, MOVE_DOCTOR, question, 'J-2#AC-4 again');
  await ask(page, 'стоп', NOTHING, 'J-2#AC-3: «стоп»'); // 2c
  await expectState(page, 'ideal', 'S8');

  await ask(page, MOVE_DOCTOR, question, 'J-2#AC-4 once more');
  const asked = await screenText(page);
  const other = await ask(page, 'що в мене сьогодні?', TODAY, 'J-2#AC-3: another phrase — its own answer');
  expect(times(other, NO_LONGER), 'the question is taken down').toBeGreaterThan(times(asked, NO_LONGER));
  expectEvent(other, 'що в мене сьогодні?', DOCTOR, DOCTOR_AT, 'J-2#AC-3: nothing changed in the calendar');
});

test('J-2#AC-9, 5a: under «Перенести «Лікар» …?» she says «ні, на п\'ятницю о десятій» — a new question with Friday 10:00, and nothing changed', async ({
  page,
}) => {
  await ask(page, MOVE_DOCTOR, moveQuestion(DOCTOR, DOCTOR_AT, THURSDAY), 'the question about the move');
  await ask(page, "ні, на п'ятницю о десятій", moveQuestion(DOCTOR, DOCTOR_AT, FRIDAY), 'J-2#AC-9: the new question with Friday 10:00');
  await expectState(page, 'question', 'S3');
  await expectChoice(page);
  await press(page, 'ні', NOTHING, 'and «ні» to it');
  const today = await ask(page, 'що в мене сьогодні?', TODAY, 'the card for today');
  expectEvent(today, 'що в мене сьогодні?', DOCTOR, DOCTOR_AT, 'J-2#AC-9: nothing changed');
});

test('J-2#AC-8, 4a: two events «Перукар» on different days — «Котрий «Перукар»: …?» with both days and times as buttons; she presses one; nothing changes before «так»', async ({
  page,
}) => {
  const tomorrow = await ask(page, 'що в мене завтра?', BARBER, 'Given: tomorrow');
  expectEvent(tomorrow, 'що в мене завтра?', BARBER, BARBER_TOMORROW, `Given: «${BARBER}» tomorrow at ${BARBER_TOMORROW}`);
  const dayAfter = await ask(page, 'що в мене післязавтра?', BARBER, 'Given (Q2): the day after tomorrow');
  expectEvent(dayAfter, 'що в мене післязавтра?', BARBER, BARBER_DAY_AFTER, `Given (Q2): «${BARBER}» the day after tomorrow at ${BARBER_DAY_AFTER}`);

  const which = new RegExp(`Котрий «${BARBER}»: .{1,40}? (?:${BARBER_TOMORROW} чи .{1,40}? ${BARBER_DAY_AFTER}|${BARBER_DAY_AFTER} чи .{1,40}? ${BARBER_TOMORROW})\\?`, 'u');
  await ask(page, 'Перенеси перукаря на четвер о десятій', which, 'J-2#AC-8: both, with day and time'); // S9
  await expectState(page, 'question', 'S9');
  const choices = [BARBER_TOMORROW, BARBER_DAY_AFTER].map((time) => page.getByRole('button').filter({ hasText: time }).filter({ visible: true }).last());
  for (const choice of choices) await expect(choice, 'J-2#AC-8: each event a button with its day and time').toBeEnabled();
  expect(flat(await choices[0].innerText()), 'two different buttons').not.toBe(flat(await choices[1].innerText()));

  const before = await screenText(page);
  await choices[0].click(); // J-2#AC-8: she chooses one
  await answered(page, before, moveQuestion(BARBER, BARBER_TOMORROW, THURSDAY), 'the question about the one she chose');
  await expectState(page, 'question', 'S3');
  await expectChoice(page);
  await press(page, 'ні', NOTHING, '«ні»');
  const after = await ask(page, 'що в мене завтра?', BARBER, 'tomorrow again');
  expectEvent(after, 'що в мене завтра?', BARBER, BARBER_TOMORROW, 'J-2#AC-8: nothing changed before «так»');
  const afterNext = await ask(page, 'що в мене післязавтра?', BARBER, 'the day after again');
  expectEvent(afterNext, 'що в мене післязавтра?', BARBER, BARBER_DAY_AFTER, 'J-2#AC-8: nothing changed before «так»');
});

test('J-2#AC-6 and J-2#AC-24, 1b: three tasks «test 1/2/3» — one at a time «… (1 з 3)?»; «так», «так», «ні»: two reports joined to the next question, «Добре, «…» лишаю.», only those two deleted', async ({
  page,
}) => {
  for (const title of SERIES) await addTask(page, title);
  expect(titles(await openTasks(page)), 'Given: three tasks of one name').toEqual(expect.arrayContaining(SERIES));

  const one = /Видалити «(test [123])» \(1 з 3\)\?/u;
  let text = await ask(page, 'Видали задачі test', one, 'J-2#AC-6: one at a time, «(1 з 3)»');
  await expectState(page, 'question', 'S6');
  await expectChoice(page);
  const first = lastMatch(text, one)?.[1] ?? '';

  const two = new RegExp(`${escape(deleted(first))} Видалити «(test [123])» \\(2 з 3\\)\\?`, 'u');
  text = await press(page, 'так', two, 'J-2#AC-24: the report and the next question in one answer');
  await expectState(page, 'question', 'S6');
  const second = lastMatch(text, two)?.[1] ?? '';

  const three = new RegExp(`${escape(deleted(second))} Видалити «(test [123])» \\(3 з 3\\)\\?`, 'u');
  text = await press(page, 'так', three, 'J-2#AC-24: the second report and the last question');
  const third = lastMatch(text, three)?.[1] ?? '';
  expect(new Set([first, second, third]).size, 'each of the three asked once (Q8)').toBe(3);

  await press(page, 'ні', kept(third), `J-2#AC-24: «${kept(third)}»`);
  await expectState(page, 'ideal', 'S8');
  const left = titles(await openTasks(page));
  expect(left, 'J-2#AC-6: deleted after «так»').not.toContain(first);
  expect(left, 'J-2#AC-6: deleted after «так»').not.toContain(second);
  expect(left, 'J-2#AC-6: kept after «ні»').toContain(third);
  await removeTask(page, third);
});

test('J-2#AC-12, 1c: «Я зробила «Купити ліки»» — «Позначити «Купити ліки» виконаною?», «так» — «Позначила «Купити ліки» виконаною.», and it leaves her tasks', async ({
  page,
}) => {
  expect(titles(await openTasks(page)), `Given: «${MEDICINE}» in her tasks (walker-seed)`).toContain(MEDICINE);
  await ask(page, `Я зробила «${MEDICINE}»`, completeQuestion(MEDICINE), 'J-2#AC-12: the question');
  await expectState(page, 'question', 'S3');
  await expectChoice(page);
  await press(page, 'так', completed(MEDICINE), `J-2#AC-12: «${completed(MEDICINE)}»`);
  await expectState(page, 'ideal', 'S4');
  expect(titles(await openTasks(page)), 'J-2#AC-12: no longer in her tasks').not.toContain(MEDICINE);
  await addTask(page, MEDICINE); // the account as it was (Q2)
  expect(titles(await openTasks(page)), `«${MEDICINE}» back for the next walk`).toContain(MEDICINE);
});

test('J-2#AC-17 and J-2#AC-22, 1d: «Finanzamt Umsatzsteuermittel» — «Може, «Finanzamt Umsatzsteuer, Miete»? Видалити її?»; «ні» — «Добре, нічого не змінюю. Скажіть назву інакше…»', async ({
  page,
}) => {
  expect(titles(await openTasks(page)), `Given (Q2): «${REPEATING}»`).toContain(REPEATING);
  await ask(page, 'Видали задачу Finanzamt Umsatzsteuermittel', guessQuestion(REPEATING), 'J-2#AC-17: the guess by whole words');
  await expectState(page, 'question', 'S3');
  await expectChoice(page); // J-2#AC-17
  await press(page, 'ні', `${NOTHING} ${HINT}`, 'J-2#AC-22: «ні» to the guess — the hint');
  await expectState(page, 'ideal', 'S8');
  expect(titles(await openTasks(page)), 'J-2#AC-17, J-2#AC-22: the task is still there').toContain(REPEATING);
});

test('J-2#AC-13, 1f: the task named in the last two exchanges — «витри це завдання» asks «Видалити задачу «Finanzamt Umsatzsteuer, Miete»?», and the task is still there', async ({
  page,
}) => {
  await ask(page, `Видали ${REPEATING}`, deleteQuestion(REPEATING), 'the first exchange names it');
  await ask(page, 'повтори', deleteQuestion(REPEATING), 'the second names it again');
  await ask(page, 'витри це завдання', deleteQuestion(REPEATING), 'J-2#AC-13: «це завдання» is the one named');
  await expectState(page, 'question', 'S3');
  await expectChoice(page); // J-2#AC-13
  await press(page, 'ні', NOTHING, '«ні»');
  expect(titles(await openTasks(page)), 'J-2#AC-13: the task is still there').toContain(REPEATING);
});

test('J-2#AC-19, 1f: the list, then «а чому не витерся Finanzamt?», then «витри це завдання» — «Видалити задачу «Finanzamt Umsatzsteuer, Miete»?», and the task is still there', async ({
  page,
}) => {
  const rows = await openTasks(page);
  expect(titles(rows), `Given: the list with «${REPEATING}» among others`).toContain(REPEATING);
  expect(rows.length, 'Given: among others').toBeGreaterThan(1);
  await said(page, 'а чому не витерся Finanzamt?');
  await ask(page, 'витри це завдання', deleteQuestion(REPEATING), 'J-2#AC-19: the newest exchange naming something names Finanzamt');
  await expectState(page, 'question', 'S3');
  await expectChoice(page); // J-2#AC-19
  await press(page, 'ні', NOTHING, '«ні»');
  expect(titles(await openTasks(page)), 'J-2#AC-19: the task is still there').toContain(REPEATING);
});

test('J-2#AC-20, 1g: the newest answer is a list of several — «видали його» — «Не зрозуміла, котру саме. Скажіть її назву.», nothing offered, nothing changed', async ({
  page,
}) => {
  const rows = await openTasks(page);
  expect(rows.length, 'Given: a list of several tasks').toBeGreaterThan(1);
  const text = await ask(page, 'видали його', WHICH_ONE, `J-2#AC-20: «${WHICH_ONE}»`);
  await expectState(page, 'no-match', 'S14');
  expect(below(text, 'видали його'), 'J-2#AC-20: none of the list is offered').not.toMatch(/Видалити|Може, «/u);
  await expect(named(page, 'так'), 'no «так» to press').toHaveCount(0);
  expect(sorted(await openTasks(page)), 'J-2#AC-20: nothing changed').toEqual(titles(rows).sort());
});

test('J-2#AC-21, 1f, 1g: «Купити мило» named, the app closed and opened again — «видали його» — «Не зрозуміла, котру саме. Скажіть її назву.», nothing changed', async ({
  page,
}) => {
  await addTask(page, SOAP); // one task named in the conversation
  page = await reopen(page);
  const text = await ask(page, 'видали його', WHICH_ONE, `J-2#AC-21: «${WHICH_ONE}»`);
  await expectState(page, 'no-match', 'S14');
  expect(below(text, 'видали його'), `J-2#AC-21: «${SOAP}» is not offered`).not.toContain(SOAP);
  expect(titles(await openTasks(page)), `J-2#AC-21: nothing changed (Given: «${SOAP}» in her tasks)`).toContain(SOAP);
  await removeTask(page, SOAP);
});

test('J-2#AC-25, 1f: the newest answer is the list — «видали першу» — «Видалити задачу «<the first of the list>»?» with «так» «ні», and the task is still there', async ({
  page,
}) => {
  const rows = await openTasks(page);
  expect(rows.length, 'Given: a list of several tasks').toBeGreaterThan(1);
  const first = rows[0].title; // Q8: the first on the screen
  await ask(page, 'видали першу', deleteQuestion(first), `J-2#AC-25: «${deleteQuestion(first)}»`);
  await expectState(page, 'question', 'S3');
  await expectChoice(page);
  await press(page, 'ні', NOTHING, '«ні»');
  expect(titles(await openTasks(page)), 'J-2#AC-25: the task is still there').toContain(first);
});

test('J-2#AC-26, 1f, 2g: the newest answer is the list — «видали їх усі» — «Видалити «<one of them>» (1 з <all>)?»; another phrase ends the series, and nothing is deleted before «так»', async ({
  page,
}) => {
  const rows = await openTasks(page);
  expect(rows.length, 'Given: a list of several tasks').toBeGreaterThan(1);
  const firstOfAll = new RegExp(`Видалити «(?:${rows.map((row) => escape(row.title)).join('|')})» \\(1 з ${rows.length}\\)\\?`, 'u');
  await ask(page, 'видали їх усі', firstOfAll, `J-2#AC-26: one at a time, «(1 з ${rows.length})»`);
  await expectState(page, 'question', 'S6');
  await expectChoice(page);
  const asked = await screenText(page);
  const again = await openTasks(page); // 2g: a new phrase ends the series
  expect(times(await screenText(page), NO_LONGER), 'the series is taken down').toBeGreaterThan(times(asked, NO_LONGER));
  expect(sorted(again), 'J-2#AC-26: nothing deleted before «так»').toEqual(titles(rows).sort());
});

test('J-2#AC-15, 1e: «Купити бульбу» and «Купити слона», only the first there — the question begins «Не знайшла «Купити слона».», asks about «Купити бульбу» only; after «так» the report ends «Не знайшла «Купити слона».»', async ({
  page,
}) => {
  await addTask(page, POTATOES);
  await addTask(page, SOAP);
  const before = titles(await openTasks(page));
  expect(before, 'Given: «Купити бульбу» and «Купити мило»').toEqual(expect.arrayContaining([POTATOES, SOAP]));
  expect(before, 'Given: no «Купити слона»').not.toContain(ELEPHANT);

  const phrase = `Видали задачі ${POTATOES} і ${ELEPHANT}`;
  const missing = `Не знайшла «${ELEPHANT.toLowerCase()}»\\.`;
  let text = await ask(page, phrase, new RegExp(`${missing} ${escape(deleteQuestion(POTATOES))}`, 'iu'), 'J-2#AC-15: «Не знайшла «Купити слона».» first');
  await expectState(page, 'question', 'S3');
  await expectChoice(page);
  text = await press(page, 'так', new RegExp(`${escape(deleted(POTATOES))} ${missing}`, 'iu'), 'J-2#AC-15: the report ends «Не знайшла «Купити слона».»');
  await expectState(page, 'ideal', 'S4');
  expect(below(text, phrase), `J-2#AC-15: nothing asked about «${SOAP}»`).not.toContain(SOAP);
  const after = titles(await openTasks(page));
  expect(after, 'J-2#AC-15: deleted after «так»').not.toContain(POTATOES);
  expect(after, 'J-2#AC-15: «Купити мило» left as it was').toContain(SOAP);
  await removeTask(page, SOAP);
});

test('J-2#AC-16, 3b: «так» on deleting the monthly «Finanzamt Umsatzsteuer, Miete» — «Видалила «…». Це повторювана задача: Google поставив наступну — до <дата>. Щоб прибрати зовсім, …»', async ({
  page,
}) => {
  expect(titles(await openTasks(page)), `Given (Q2): the monthly «${REPEATING}»`).toContain(REPEATING);
  await ask(page, `Видали задачу ${REPEATING}`, deleteQuestion(REPEATING), 'the question');
  await expectChoice(page);
  const report = new RegExp(
    `${escape(deleted(REPEATING))} Це повторювана задача: Google поставив наступну — до \\d{1,2} [^\\s.]+\\. Щоб прибрати зовсім, попросіть допомогти вимкнути повтор у Google Tasks\\.`,
    'u',
  );
  await press(page, 'так', report, 'J-2#AC-16: the report about the next one');
  await expectState(page, 'ideal', 'S4');
  expect(titles(await openTasks(page)), 'J-2#AC-16: Google put the next one').toContain(REPEATING);
});

test('J-2#AC-18, 3b, 1c: «так» on marking the monthly «Finanzamt Umsatzsteuer, Miete» done — «Позначила «…» виконаною. Наступна — до <дата>.»', async ({
  page,
}) => {
  expect(titles(await openTasks(page)), `Given (Q2): the monthly «${REPEATING}»`).toContain(REPEATING);
  await ask(page, `Я зробила «${REPEATING}»`, completeQuestion(REPEATING), 'the question');
  await expectChoice(page);
  await press(page, 'так', new RegExp(`${escape(completed(REPEATING))} Наступна — до \\d{1,2} [^\\s.]+\\.`, 'u'), 'J-2#AC-18: the next one');
  await expectState(page, 'ideal', 'S4');
  expect(titles(await openTasks(page)), 'J-2#AC-18: the next one is in her tasks').toContain(REPEATING);
});

test('J-2#AC-5, 1a: no task or event of that name, and none to guess — «Не знайшла … Скажіть назву інакше…», nothing changed', async ({ page }) => {
  const before = await openTasks(page);
  await ask(page, `Видали задачу ${ELEPHANT}`, notFound('слона'), 'J-2#AC-5: a task to delete');
  await expectState(page, 'no-match', 'S5');
  await ask(page, 'Перенеси зустріч з бегемотом на четвер о десятій', notFound('бегемот'), 'J-2#AC-5: an event to change');
  await expectState(page, 'no-match', 'S5');
  expect(sorted(await openTasks(page)), 'J-2#AC-5: no task changed').toEqual(sorted(before));
  const today = await ask(page, 'що в мене сьогодні?', TODAY, 'the card for today');
  expectEvent(today, 'що в мене сьогодні?', DOCTOR, DOCTOR_AT, 'J-2#AC-5: no event changed');
});

test('J-2#AC-23, 1d: «Купити ліки» and «Купити ліки тату», no «Купити ліки мамі» — «ні» to one guess and «так» to the other, in either order: «Купити ліки» deleted, «тату» kept, no hint', async ({
  page,
}) => {
  await addTask(page, FOR_DAD);
  const given = titles(await openTasks(page));
  expect(given, `Given: «${MEDICINE}» (walker-seed) and «${FOR_DAD}»`).toEqual(expect.arrayContaining([MEDICINE, FOR_DAD]));

  const phrase = 'Видали задачу Купити ліки мамі';
  const guess = /Може, «(Купити ліки(?: тату)?)»\? Видалити її(?: \(1 з 2\))?\?/u;
  const text = await ask(page, phrase, guess, 'J-2#AC-23: a guess by whole words');
  await expectState(page, 'question', 'S6');
  let last: string;
  if (lastMatch(text, guess)?.[1] === FOR_DAD) {
    await press(page, 'ні', new RegExp(`Може, «${escape(MEDICINE)}»\\? Видалити її`, 'u'), 'the other guess');
    last = await press(page, 'так', deleted(MEDICINE), `«${deleted(MEDICINE)}»`);
  } else {
    await press(page, 'так', new RegExp(`${escape(deleted(MEDICINE))} Може, «${escape(FOR_DAD)}»\\? Видалити її`, 'u'), 'the report and the other guess');
    last = await press(page, 'ні', kept(FOR_DAD), `«${kept(FOR_DAD)}»`);
  }
  expect(below(last, phrase), 'J-2#AC-23: no «Скажіть назву інакше…» in any answer').not.toContain('Скажіть назву інакше');
  const after = titles(await openTasks(page));
  expect(after, 'J-2#AC-23: «Купити ліки» deleted').not.toContain(MEDICINE);
  expect(after, 'J-2#AC-23: «Купити ліки тату» still there').toContain(FOR_DAD);
  await removeTask(page, FOR_DAD);
  await addTask(page, MEDICINE); // the account as it was (Q2)
  expect(titles(await openTasks(page)), `«${MEDICINE}» back for the next walk`).toContain(MEDICINE);
});
