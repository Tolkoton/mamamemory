/**
 * J-4 «Увійти й вийти», walked on a phone from the journey's text alone
 * (.engine/journeys/J-4-uviity-i-vyity.md, v1, the owner's «Все так» of 2026-11-19).
 *
 * Written by the slice tester in mode `journey`, blind to the code. It touches only what is public: the URL,
 * the visible text, the screen's `data-state`, the browser's own trip to Google, and its microphone.
 *
 * The readings it takes are the questions of its hand-in. The file is sealed only after they are answered.
 *  Q1  `data-state` carries the kind of the journey's state (the column «Вид»): S1 and S6 `ideal`; S3, S7 and S8
 *      `error`; S4 `empty`; S5 `question`. It sits on a visible element of the screen.
 *  Q2  The signed-in person is the walker's test account: E2E_STORAGE_STATE is the walker's login file, and the
 *      revision has WALKER_TOKEN. Its «так» records no sign-out (sign-out Q6), so the same file signs in again on
 *      the next run. Before «так» the window must name walker@mamamemory.invalid. A real person's account is never
 *      signed out by this spec: a sign-out signs that account out on every device.
 *  Q3  Google's own screens are not driven, because nobody gave automation a Google login (ADR-0009). The browser's
 *      arrival at accounts.google.com is answered here, the way /api/transcribe is answered for voice. The spec
 *      records what the app asked Google for, then comes back to the app the way Google comes back when no code of
 *      Google's own is involved: «Cancel» is `error=access_denied`, a failure is an `error`, and «Continue» brings a
 *      code this spec made up. The halves that need Google to sign someone in are the owner's walk
 *      (owner_walk.py walk-card j-4): AC-1 and AC-2 after the ticks, AC-4's conversation, and AC-10's account B.
 *      How (objection round 1, sign-out-phrase): the app sends the browser to Google by its server's redirects, and
 *      Playwright hands a route only the first address of a redirect chain. So every page of the app the browser
 *      opens is fetched here one hop at a time, and a redirect goes on as a navigation of its own, which a route
 *      sees: what the app asked Google for arrives at the stand-in for Google, and the browser never reaches Google.
 *  Voice: she speaks a phrase the way J-1 walks it (J-4 S1 «говорить → J-1»; J-1 steps 2–4): 🎤, the browser's fake
 *      microphone, ➤, /api/transcribe answered with the phrase (200 {text}), then ➤ again once «Перевірте текст і
 *      натисніть ➤ ще раз.» is shown. The journey shows no text field (objection round 1, sign-out-phrase).
 *  Q4  A made-up code after more than 30 minutes is «задовго» (S7), not «не вдався» (S8).
 *  Q5  AC-8: the browser keeps the sign-in for more than 8 days, and opening the app with it shows the conversation.
 *  Q6  AC-12: the walker signs in again with its own login file, in the same browser.
 *
 * The operator's run supplies BASE_URL (the revision under test) and E2E_STORAGE_STATE (the test account's login
 * file). Nothing here writes a record: the phrases only read, and the walker's sign-out records nothing.
 * One test waits 31 minutes of real time: the 30 minutes of J-4 decision 3 cannot be moved from a browser.
 */
import { readFileSync } from 'node:fs';
import { test as base, expect, devices, type BrowserContext, type Locator, type Page } from '@playwright/test';

const BASE_URL = process.env.BASE_URL ?? 'https://base-url-is-not-set.invalid';
const APP_HOST = new URL(BASE_URL).host;
const STORAGE_STATE = process.env.E2E_STORAGE_STATE;
const TEST_ACCOUNT_EMAIL = 'walker@mamamemory.invalid'; // Q2: the walker's address (walker-mode, WALKER_EMAIL)

const SECOND = 1_000;
const MINUTE = 60 * SECOND;
const DAY_S = 24 * 60 * 60;
const GOOGLE = /^https:\/\/accounts\.google\.com\//;
const GOOGLE_PAGE = '<!doctype html><title>Google</title><p>Google</p>';
const REDIRECTS = [301, 302, 303, 307, 308];
const MADE_UP_CODE = 'e2e-a-code-google-never-issued';

// What she sees, word for word from the journey (J-4 «Стани», «Відхилення» 4b).
const S4_TEXT = 'Вхід скасовано. Натисніть «Увійти»; на попередженні Google — маленьке «Advanced», як в інструкції.';
const S5_QUESTION =
  /Вийти з акаунта (\S+@\S+)\? Ваші справи й файли залишаться; щоб повернутися, треба буде знову увійти через Google\./;
const S6_TEXT = 'Ви вийшли.';
const S7_TEXT = 'Вхід тривав задовго. Натисніть «Увійти ще раз».';
const S8_TEXT = 'Вхід не вдався. Натисніть «Увійти ще раз».';
const ANSWER_4B = /Натисніть «Що я вмію», а внизу — «Вийти»\./;
const THINKING = 'Думаю…';
// How a spoken phrase goes in (J-1 «Стани» S7, S8).
const LISTENING = 'Слухаю… Натисніть ➤, коли закінчите.';
const CHECK_TEXT = 'Перевірте текст і натисніть ➤ ще раз.';

// The questions she asks along the way, and what J-1 and J-3 say she sees in answer.
const TASKS = 'які в мене задачі?'; // J-1 step 6
const TASKS_ANSWER = /Задачі в списку|Відкритих задач немає\./; // J-1 S3 card, S4
const FILES = 'які в мене файли?'; // J-3 step 8; J-4 AC-10, AC-12
const FILES_ANSWER = /Справи й файли|Поки немає жодного файла\./; // J-3 S11 card, S6

// The phone: an iPhone 13's screen on Chromium (the persona's phone is Android, so its browser is Chrome).
const { defaultBrowserType: _phoneBrowser, ...PHONE_SCREEN } = devices['iPhone 13'];
const PHONE = { ...PHONE_SCREEN, locale: 'uk-UA', timezoneId: 'Europe/Berlin' };
const NOBODY = { cookies: [], origins: [] };

type Kind = 'ideal' | 'error' | 'empty' | 'question';
type Cookies = Parameters<BrowserContext['addCookies']>[0];

/** A page that sends the browser on to `to` as a navigation of its own — one a route sees (Q3). */
function onwards(to: string): string {
  const where = JSON.stringify(to).replace(/</g, '\\u003c');
  return `<!doctype html><meta charset="utf-8"><title></title><script>location.replace(${where});</script>`;
}

/**
 * Google stands in here (Q3): every arrival of the browser at accounts.google.com is recorded and answered with a
 * plain page. The app's own pages are fetched one hop at a time: a redirect of the app's server comes to the browser
 * as a page that goes on to the same address, so the hop after it — Google's included — reaches a route too.
 */
async function answerGoogle(context: BrowserContext): Promise<URL[]> {
  const visits: URL[] = [];
  await context.route(GOOGLE, async (route) => {
    if (route.request().isNavigationRequest()) visits.push(new URL(route.request().url()));
    await route.fulfill({ status: 200, contentType: 'text/html; charset=utf-8', body: GOOGLE_PAGE });
  });
  await context.route(
    (url) => url.host === APP_HOST,
    async (route) => {
      const request = route.request();
      if (!request.isNavigationRequest()) return route.fallback();
      const response = await route.fetch({ maxRedirects: 0 });
      const location = response.headers()['location'];
      if (!REDIRECTS.includes(response.status()) || !location) return route.fulfill({ response });
      return route.fulfill({
        status: 200,
        contentType: 'text/html; charset=utf-8',
        body: onwards(new URL(location, request.url()).href),
      });
    },
  );
  return visits;
}

const test = base.extend<{ google: URL[] }>({
  google: async ({ context }, use) => {
    await use(await answerGoogle(context));
  },
});

test.use({
  ...PHONE,
  browserName: 'chromium',
  baseURL: BASE_URL,
  permissions: ['microphone'],
  launchOptions: { args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'] },
});

// ------------------------------------------------------------------ what the spec reads

/** The visible text of the screen, lines kept. */
async function screenText(page: Page): Promise<string> {
  return (await page.locator('body').innerText()).replace(/[ \t\u00a0]+/g, ' ');
}

const flat = (text: string): string => text.replace(/\s+/g, ' ').trim();

function times(text: string, what: string | RegExp): number {
  if (typeof what === 'string') return flat(text).toLowerCase().split(what.toLowerCase()).length - 1;
  return (flat(text).match(new RegExp(what.source, 'g')) ?? []).length;
}

function onApp(page: Page): void {
  expect(new URL(page.url()).host, "the screen is the app's own, not Google's").toBe(APP_HOST);
}

/** The screen's state, through `data-state` (Q1). */
async function expectState(page: Page, kind: Kind): Promise<void> {
  const screens = page.locator(`[data-state="${kind}"]`).filter({ visible: true });
  await expect(screens.first(), `the screen's data-state is ${kind}`).toBeVisible();
}

/** A big button of the screen, by the words on it. */
function press(scope: Page | Locator, name: string): Locator {
  return scope.getByRole('button', { name, exact: true }).or(scope.getByRole('link', { name, exact: true }));
}

/** A button of the conversation by its sign: 🎤, ➤ (J-4 S1). */
function sign(page: Page, icon: string): Locator {
  return page.getByRole('button').filter({ hasText: icon }).filter({ visible: true }).first();
}

const micButton = (page: Page): Locator => sign(page, '🎤');
const sendButton = (page: Page): Locator => sign(page, '➤');

/** Runs `go` and waits until the browser is on Google (S2); returns what the app asked Google for. */
async function toGoogle(page: Page, google: URL[], go: () => Promise<unknown>): Promise<URL> {
  const before = google.length;
  await go();
  await expect.poll(() => google.length, { message: 'the browser goes to Google (S2)' }).toBeGreaterThan(before);
  await expect(page).toHaveURL(GOOGLE);
  return google[google.length - 1];
}

function asked(auth: URL, name: string): string {
  const value = auth.searchParams.get(name);
  expect(value, `the app sends Google its ${name}`).toBeTruthy();
  return value ?? '';
}

/** Where Google comes back to — the revision under test — with Google's answer (Q3). */
function backFromGoogle(auth: URL, answer: Record<string, string>): string {
  const back = new URL(new URL(asked(auth, 'redirect_uri')).pathname, BASE_URL);
  for (const [key, value] of Object.entries(answer)) back.searchParams.set(key, value);
  return back.toString();
}

/** «Continue» with both ticks, as Google sends it back; the code is made up (Q3). */
function continued(auth: URL): Record<string, string> {
  return { code: MADE_UP_CODE, state: asked(auth, 'state'), scope: asked(auth, 'scope') };
}

async function expectPage(page: Page, text: string, kind: Kind, button: string): Promise<void> {
  await expect(page.getByText(text)).toBeVisible();
  await expect(press(page, button)).toBeVisible();
  await expectState(page, kind);
  onApp(page);
}

/** The conversation as it opens (S1): 🎤 ➤ ＋ and «Що я вмію», no Google screen on the way. */
async function expectOpened(page: Page, google: URL[], googleVisits: number): Promise<void> {
  await expect(micButton(page), '🎤').toBeVisible();
  await expect(sendButton(page), '➤').toBeVisible();
  await expect(page.getByText('Що я вмію', { exact: true }).filter({ visible: true }).first()).toBeVisible();
  await expectState(page, 'ideal');
  onApp(page);
  expect(google, 'no Google screen on the way to the conversation').toHaveLength(googleVisits);
}

/** Waits until the screen shows `what` (word for word, across its lines) and `ready` holds. */
async function shown(
  page: Page,
  what: string,
  message: string,
  ready: (text: string) => Promise<boolean> = async () => true,
): Promise<void> {
  await expect
    .poll(
      async () => {
        const now = await screenText(page);
        return flat(now).includes(what) && (await ready(now));
      },
      { message, timeout: MINUTE },
    )
    .toBe(true);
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
 * She says a phrase (Voice, J-1 steps 2–4): 🎤 — «Слухаю…», she speaks, ➤ — the recognised text and «Перевірте
 * текст…», ➤ again. Returns the screen once her question and its answer are there.
 */
async function ask(page: Page, phrase: string, answer: RegExp): Promise<string> {
  const before = await screenText(page);
  await page.route(
    '**/api/transcribe',
    (route) =>
      route.fulfill({ status: 200, contentType: 'application/json; charset=utf-8', body: JSON.stringify({ text: phrase }) }),
    { times: 1 },
  );
  await micButton(page).click();
  await shown(page, LISTENING, '🎤 listens (J-1 S7)');
  await page.waitForTimeout(2 * SECOND); // she speaks
  await sendButton(page).click();
  await shown(
    page,
    CHECK_TEXT,
    `the recognised «${phrase}» to check (J-1 S8)`,
    async (now) => times(now, phrase) > times(before, phrase) || (await inField(page, phrase)),
  );
  await sendButton(page).click();
  let after = '';
  await expect
    .poll(
      async () => {
        after = await screenText(page);
        return (
          times(after, phrase) > times(before, phrase) &&
          times(after, answer) > times(before, answer) &&
          !after.includes(THINKING)
        );
      },
      { message: `her question «${phrase}» and its answer in the conversation`, timeout: 2 * MINUTE },
    )
    .toBe(true);
  return after;
}

/**
 * Whether a press on 🎤 reaches it — nothing of a closed window is left over it. She scrolls to 🎤 and presses it, so
 * 🎤 is brought into view first, as a press brings it (objection round 2, sign-out-phrase): below the fold of the
 * phone's screen a point is no point of the screen, and `elementFromPoint` answers `null` for it. In view, whatever
 * lies over 🎤 — a closed window's leftover included — is still what the point finds.
 */
async function micReachable(page: Page): Promise<boolean> {
  const mic = micButton(page);
  if ((await mic.count()) === 0) return false;
  await mic.scrollIntoViewIfNeeded();
  return mic.evaluate((button) => {
    const area = button.getBoundingClientRect();
    const top = document.elementFromPoint(area.x + area.width / 2, area.y + area.height / 2);
    return top !== null && (top === button || button.contains(top));
  });
}

/** The window «Вийти з акаунта …?»: the smallest element holding its question and its «так». */
function signOutWindow(page: Page): Locator {
  return page
    .locator('*')
    .filter({ hasText: S5_QUESTION })
    .filter({ has: page.getByRole('button', { name: 'так', exact: true }) })
    .last();
}

/** Step 4: «Що я вмію», at its bottom «Вийти» — the window S5. */
async function openSignOutWindow(page: Page): Promise<Locator> {
  const signOut = press(page, 'Вийти');
  if (!(await signOut.isVisible())) {
    const toggle = press(page, 'Що я вмію');
    const whatICan = (await toggle.count()) > 0 ? toggle : page.getByText('Що я вмію', { exact: true });
    await whatICan.filter({ visible: true }).first().click();
  }
  await expect(signOut, '«Вийти» at the bottom of «Що я вмію»').toBeVisible();
  await signOut.click();
  const box = signOutWindow(page);
  await expect(box).toBeVisible();
  await expectState(page, 'question');
  const named = flat(await box.innerText()).match(S5_QUESTION);
  expect(named?.[1], 'the window names the account signed in — the test account only (Q2)').toBe(TEST_ACCOUNT_EMAIL);
  await expect(box.getByRole('button', { name: 'ні', exact: true })).toBeVisible();
  return box;
}

async function expectWindowClosed(page: Page): Promise<void> {
  await expect(page.getByText(S5_QUESTION)).toBeHidden();
  await expect(page.locator('[data-state="question"]').filter({ visible: true })).toHaveCount(0);
}

/** Steps 4–5: «Вийти», «так» — «Ви вийшли.» and «Увійти» (S6). */
async function signOut(page: Page): Promise<void> {
  const box = await openSignOutWindow(page);
  await box.getByRole('button', { name: 'так', exact: true }).click();
  await expectPage(page, S6_TEXT, 'ideal', 'Увійти');
}

/** A point on the screen outside the window. */
async function outside(page: Page, box: Locator): Promise<{ x: number; y: number }> {
  const view = page.viewportSize() ?? { width: 390, height: 664 };
  const area = await box.boundingBox();
  expect(area, 'the window has its place on the screen').toBeTruthy();
  const { y, height } = area ?? { y: 0, height: view.height };
  return { x: view.width / 2, y: y > 24 ? y / 2 : (y + height + view.height) / 2 };
}

/** The answer to «які в мене файли?» on the screen: the card's file rows, or «Поки немає жодного файла.». */
function filesAnswer(text: string): { none: boolean; rows: string[] } {
  const card = text.lastIndexOf('Справи й файли');
  const none = text.lastIndexOf('Поки немає жодного файла');
  const rows = text
    .slice(Math.max(card, none))
    .split('\n')
    .map(flat)
    .filter((line) => line.includes(' · '));
  return { none: none > card, rows };
}

// ------------------------------------------------------------------ a phone that never signed in

test.describe('J-4 on a phone that never signed in', () => {
  test.use({ storageState: NOBODY });
  test.describe.configure({ mode: 'parallel' });

  test('J-4#AC-1 and J-4#AC-2, steps 1–2: opened for the first time, the app goes straight to Google and asks for two ticks, the calendar and the tasks', async ({
    page,
    google,
  }) => {
    const auth = await toGoogle(page, google, () => page.goto('/'));
    expect(asked(auth, 'scope'), 'a tick for the calendar').toMatch(/calendar/);
    expect(asked(auth, 'scope'), 'a tick for the tasks').toMatch(/tasks/);
    // J-4#AC-1 step 3 (an account and both ticks on Google, then «Я допомагаю планувати й пам'ятати справи. …») and
    // J-4#AC-2 step 3 (one tick and «Continue», then «Без обох галочок я не бачу вашого календаря й задач. …» and
    // «Увійти ще раз») need Google itself to sign someone in: the owner's walk (Q3).
  });

  test('J-4#AC-3 (2a): «Cancel» on Google — «Вхід скасовано. …» and «Увійти», which goes to Google again', async ({
    page,
    google,
  }) => {
    const auth = await toGoogle(page, google, () => page.goto('/'));
    await page.goto(backFromGoogle(auth, { error: 'access_denied', state: asked(auth, 'state') }));
    await expectPage(page, S4_TEXT, 'empty', 'Увійти'); // J-4#AC-3
    await toGoogle(page, google, () => press(page, 'Увійти').click());
  });

  test('J-4#AC-9 (2c): the return from Google fails — Google answers with an error, or the sign-in was begun twice — «Вхід не вдався. …» and «Увійти ще раз»', async ({
    page,
    google,
  }) => {
    const failed = await toGoogle(page, google, () => page.goto('/'));
    await page.goto(backFromGoogle(failed, { error: 'server_error', state: asked(failed, 'state') }));
    await expectPage(page, S8_TEXT, 'error', 'Увійти ще раз'); // J-4#AC-9, Google did not answer
    await toGoogle(page, google, () => press(page, 'Увійти ще раз').click());

    const first = await toGoogle(page, google, () => page.goto('/'));
    const second = await toGoogle(page, google, () => page.goto('/'));
    expect(asked(second, 'state'), 'two sign-ins, two of them').not.toBe(asked(first, 'state'));
    await page.goto(backFromGoogle(first, continued(first)));
    await expectPage(page, S8_TEXT, 'error', 'Увійти ще раз'); // J-4#AC-9, the sign-in begun twice
    await toGoogle(page, google, () => press(page, 'Увійти ще раз').click());
  });

  test('J-4#AC-4 and J-4#AC-5 (2b): two sign-ins begun the same minute — «Continue» at 20 minutes is not «задовго», after 30 minutes it is', async ({
    browser,
    page,
    google,
  }) => {
    test.setTimeout(45 * MINUTE);
    const lateContext = await browser.newContext({ ...PHONE, storageState: NOBODY, baseURL: BASE_URL });
    const lateGoogle = await answerGoogle(lateContext);
    const late = await lateContext.newPage();
    const soonAuth = await toGoogle(page, google, () => page.goto('/'));
    const lateAuth = await toGoogle(late, lateGoogle, () => late.goto('/'));
    const begun = Date.now();

    await page.waitForTimeout(20 * MINUTE);
    await page.goto(backFromGoogle(soonAuth, continued(soonAuth)));
    onApp(page);
    // J-4#AC-4, the app's half: 20 minutes are not refused as «задовго». The conversation after a «Continue» of
    // Google's own is the owner's walk (Q3).
    expect(await screenText(page), 'at 20 minutes the sign-in is not «задовго»').not.toContain('Вхід тривав задовго');

    await late.waitForTimeout(Math.max(0, 31 * MINUTE - (Date.now() - begun)));
    await late.goto(backFromGoogle(lateAuth, continued(lateAuth)));
    await expectPage(late, S7_TEXT, 'error', 'Увійти ще раз'); // J-4#AC-5 (Q4)
    await toGoogle(late, lateGoogle, () => press(late, 'Увійти ще раз').click());
    await lateContext.close();
  });
});

// ------------------------------------------------------------------ the test account, signed in (Q2)

test.describe('J-4 signed in as the test account', () => {
  test.use({ storageState: STORAGE_STATE });
  // Her questions go to the real model, and the spec's own waits govern — `shown` a minute, the answer in `ask` two —
  // not Playwright's default of 30 s, which cut «J-4#AC-12» short at its first question (objection round 2). Two
  // questions are 2 × 4 minutes at most; J-1, J-2 and J-3 give their walks a budget the same way.
  test.describe.configure({ timeout: 10 * MINUTE });

  test('J-4#AC-6, steps 4–5: «Вийти», then «так» — «Ви вийшли.» and «Увійти», and «Увійти» asks Google for the account chooser', async ({
    page,
    google,
  }) => {
    await page.goto('/');
    await expectOpened(page, google, 0);
    await signOut(page); // J-4#AC-6: S5, then S6
    const auth = await toGoogle(page, google, () => press(page, 'Увійти').click());
    expect(asked(auth, 'prompt').split(/\s+/), 'Google shows the account chooser').toContain('select_account');
  });

  test('J-4#AC-7 (4a): «ні» on «Вийти з акаунта?» — the conversation as it was, and the next question is answered without a Google screen', async ({
    page,
    google,
  }) => {
    await page.goto('/');
    await expectOpened(page, google, 0);
    const conversation = await ask(page, TASKS, TASKS_ANSWER);
    const box = await openSignOutWindow(page);
    await box.getByRole('button', { name: 'ні', exact: true }).click();
    await expectWindowClosed(page); // J-4#AC-7: S1
    const asWas = await screenText(page);
    expect(times(asWas, TASKS), 'her question is still in the conversation').toBeGreaterThanOrEqual(times(conversation, TASKS));
    expect(times(asWas, TASKS_ANSWER), 'its answer too').toBeGreaterThanOrEqual(times(conversation, TASKS_ANSWER));
    expect(await micReachable(page), '🎤 takes her next question').toBe(true);
    await ask(page, FILES, FILES_ANSWER); // J-4#AC-7: the next question is answered
    onApp(page);
    expect(google, 'no Google screen').toHaveLength(0);
  });

  test('J-4 4a: a press outside «Вийти з акаунта?» and Android «назад» close it — the conversation, still signed in', async ({
    page,
    google,
  }) => {
    await page.goto('/');
    await expectOpened(page, google, 0);
    const box = await openSignOutWindow(page);
    const point = await outside(page, box);
    await page.mouse.click(point.x, point.y);
    await expectWindowClosed(page); // S5, «інше» → S1
    expect(await micReachable(page), 'a press reaches 🎤 again: the window is gone').toBe(true);

    await openSignOutWindow(page);
    await page.goBack();
    await expectWindowClosed(page); // S5, «стоп» → S1
    onApp(page);
    await expect(micButton(page), '🎤').toBeVisible();

    await page.reload();
    await expectOpened(page, google, 0); // nothing changed: still signed in
  });

  test('J-4#AC-8 (1a): signed in and never signed out — opening the app shows the conversation, not Google, and the browser keeps the sign-in past 8 days', async ({
    page,
    context,
    google,
  }) => {
    await page.goto('/');
    await expectOpened(page, google, 0); // J-4#AC-8
    const session = (await context.cookies(BASE_URL)).find((cookie) => cookie.name === 'mm_session');
    expect(session, 'the browser holds the sign-in').toBeTruthy();
    const left = (session?.expires ?? 0) - Date.now() / 1000;
    expect(left, 'the sign-in is still held on the 8th day (Q5)').toBeGreaterThan(8 * DAY_S);
    await page.reload();
    await expectOpened(page, google, 0);
  });

  test("J-4#AC-10 (5a), account A's half: after A signs out, «назад» and opening the app again show nothing of A", async ({
    page,
    google,
  }) => {
    await page.goto('/');
    await expectOpened(page, google, 0);
    await ask(page, TASKS, TASKS_ANSWER); // A's conversation holds her question and its answer
    await signOut(page);
    await page.goBack();
    await page.waitForLoadState('load');
    const back = await screenText(page);
    expect(flat(back).toLowerCase(), 'nothing of A after «назад»').not.toContain(TASKS);
    expect(flat(back), 'nothing of A after «назад»').not.toMatch(TASKS_ANSWER);
    await toGoogle(page, google, () => page.goto('/')); // J-4#AC-10: the app opens on Google, not on A
    // J-4#AC-10, account B (another Google account chosen on Google's screen, its own tasks and files, only the hint
    // «Я допомагаю…»): Google's own screens and a second account — the owner's walk (Q3).
  });

  test('J-4#AC-11 (4b): «як вийти з акаунта?» and «вийди з акаунта» — «Натисніть «Що я вмію», а внизу — «Вийти».», and the sign-in is not changed', async ({
    page,
    google,
  }) => {
    await page.goto('/');
    await expectOpened(page, google, 0);
    for (const phrase of ['як вийти з акаунта?', 'вийди з акаунта']) {
      await ask(page, phrase, ANSWER_4B); // J-4#AC-11
      await expectWindowClosed(page); // the app itself does not sign out by voice
    }
    await page.reload();
    await expectOpened(page, google, 0); // J-4#AC-11: the sign-in is not changed
  });

  test('J-4#AC-12: signed out and back in with the same account — «які в мене файли?» shows the same cases and files as before', async ({
    page,
    context,
    google,
  }) => {
    expect(STORAGE_STATE, "E2E_STORAGE_STATE names the test account's login file").toBeTruthy();
    const login = JSON.parse(readFileSync(STORAGE_STATE ?? '', 'utf8')) as { cookies: Cookies };
    await page.goto('/');
    await expectOpened(page, google, 0);
    const before = filesAnswer(await ask(page, FILES, FILES_ANSWER));
    await signOut(page);
    await context.addCookies(login.cookies); // Q6: the same account signs in again on the same phone
    await page.goto('/');
    await expectOpened(page, google, 0);
    const after = filesAnswer(await ask(page, FILES, FILES_ANSWER));
    expect(after, 'the same cases and files as before the exit').toEqual(before); // J-4#AC-12
  });
});
