/**
 * Exit check of slice basics-1127 (`.engine/slices/basics-1127.md`, «Exit criterion» 3) on the deployed walker
 * revision: the bars pinned (AC-10), the second 🎤 (AC-11), the field (AC-13, AC-14, AC-15), the voice (AC-12).
 *
 * Run by the operator, never by an agent (it needs the walker's login file):
 *   BASE_URL=https://<tag>---mamamemory-walker-2mfebgg56q-ey.a.run.app E2E_STORAGE_STATE=<file> \
 *     npx playwright test scripts/check_basics_1127.spec.ts --retries=0 --reporter=list
 * Screenshots and the audio go to `.engine/artifacts/basics-1127/`. `/api/transcribe` is routed (the browser's fake
 * microphone says nothing useful): check (b) proves the wiring and the field, not real recognition.
 */
import { test, expect, devices, type Page, type Request } from '@playwright/test';
import { mkdirSync, writeFileSync } from 'node:fs';

const BASE_URL = process.env.BASE_URL ?? 'https://base-url-is-not-set.invalid';
const STORAGE_STATE = process.env.E2E_STORAGE_STATE;
const OUT = '.engine/artifacts/basics-1127';
const SECOND = 1_000;
const TURN = 2 * 60 * SECOND;

const CHECK = 'Перевірте текст, виправте, якщо треба. ➤ — надіслати, 🎤 — сказати знову.';
const RECOGNISING = 'Розпізнаю…';

const { defaultBrowserType: _phoneBrowser, ...PHONE_SCREEN } = devices['iPhone 13']; // 390×844
test.use({
  ...PHONE_SCREEN,
  locale: 'uk-UA',
  timezoneId: 'Europe/Berlin',
  browserName: 'chromium',
  baseURL: BASE_URL,
  storageState: STORAGE_STATE,
  permissions: ['microphone'],
  launchOptions: { args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'] },
});
test.describe.configure({ mode: 'serial', timeout: 15 * 60 * SECOND });

mkdirSync(OUT, { recursive: true });

const field = (page: Page) => page.locator('#draft');
const mic = (page: Page) => page.locator('#mic');
const send = (page: Page) => page.locator('#send');

async function shot(page: Page, name: string): Promise<void> {
  await page.screenshot({ path: `${OUT}/${name}.png` });
}

/** The nodes of the newest reply: everything after her last message. */
async function lastReplyText(page: Page): Promise<string> {
  return page.evaluate(() => {
    const nodes = Array.from(document.querySelectorAll('#conversation > *'));
    const mine = nodes.map((n) => n.classList.contains('mine')).lastIndexOf(true);
    return nodes.slice(mine + 1).map((n) => (n as HTMLElement).innerText).join('\n');
  });
}

/** Sends what is in the field with ➤ and waits for the answer; returns the `/api/message` request. */
async function sendField(page: Page): Promise<Request> {
  const asked = page.waitForRequest((r) => r.url().includes('/api/message') && r.method() === 'POST');
  const answered = page.waitForResponse((r) => r.url().includes('/api/message'), { timeout: TURN });
  await send(page).click();
  const request = await asked;
  await answered;
  await page.waitForTimeout(SECOND); // the reply is drawn and revealed
  return request;
}

async function type(page: Page, phrase: string): Promise<Request> {
  await field(page).fill(phrase);
  await expect(send(page)).toBeEnabled();
  return sendField(page);
}

/** AC-10: the node the rule names lies wholly between the top bar's bottom and the dock's top. */
async function newestReplyBetweenBars(page: Page): Promise<{ ok: boolean; why: string }> {
  return page.evaluate(() => {
    const top = document.getElementById('top')!.getBoundingClientRect().bottom;
    const dock = document.getElementById('dock')!.getBoundingClientRect().top;
    const nodes = Array.from(document.querySelectorAll('#conversation > *')) as HTMLElement[];
    const mine = nodes.map((n) => n.classList.contains('mine')).lastIndexOf(true);
    const reply = nodes.slice(mine + 1);
    if (reply.length === 0) return { ok: false, why: 'no reply after her message' };
    const first = reply[0].getBoundingClientRect();
    const last = reply[reply.length - 1].getBoundingClientRect();
    const fits = last.bottom - first.top <= dock - top;
    // Fits: the last node (🔊, buttons). Taller than the gap: its heading — a card's <h3>, else the first line of the
    // text (one line of 22 px type) — since the whole first node cannot fit.
    const heading = reply[0].querySelector('h3')?.getBoundingClientRect();
    const node = fits ? last : (heading ?? { top: first.top, bottom: first.top + 30 });
    const ok = node.top >= top - 1 && node.bottom <= dock + 1;
    return { ok, why: `fits=${fits} node=[${node.top},${node.bottom}] between=[${top},${dock}]` };
  });
}

async function expectBarsInView(page: Page, where: string): Promise<void> {
  for (const [name, locator] of [
    ['field', field(page)],
    ['🎤', mic(page)],
    ['➤', send(page)],
    ['＋', page.locator('#add')],
    ['«Що я вмію»', page.locator('#help')],
  ] as const) {
    await expect(locator, `${name} in the viewport, scrolled to ${where}`).toBeInViewport({ ratio: 1 });
  }
  // toBeInViewport measures the layout viewport; a page wider than the phone is zoomed out and the layout viewport
  // grows past what she sees. So: nothing wider than the screen, every bar inside the visual viewport, and a tap on
  // the centre of 🎤, ➤, ＋ and the field lands on them (nothing of the conversation over them).
  const seen = await page.evaluate(() => {
    const vv = window.visualViewport!;
    const problems: string[] = [];
    if (document.scrollingElement!.scrollWidth > window.innerWidth) {
      problems.push(`page ${document.scrollingElement!.scrollWidth}px wide on a ${window.innerWidth}px screen`);
    }
    for (const id of ['draft', 'mic', 'send', 'add', 'help']) {
      const el = document.getElementById(id)!;
      const r = el.getBoundingClientRect();
      if (r.top < 0 || r.bottom > vv.height || r.left < 0 || r.right > vv.width) problems.push(`#${id} outside what she sees`);
      const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      if (hit !== el && !el.contains(hit)) problems.push(`#${id} covered by ${hit?.tagName}`);
    }
    return problems;
  });
  expect(seen, `scrolled to ${where}`).toEqual([]);
}

// The case of feedback/001 (001-mic-pinned): 🎤 ➤ ＋ stay at the bottom in a long conversation.
test('(a) AC-10: a long conversation — the field and 🎤 ➤ ＋ at the bottom, «Що я вмію» at the top', async ({ page }) => {
  await page.goto('/');
  await expect(mic(page)).toBeVisible();
  const questions = ['що в мене на цей тиждень?', 'які в мене задачі?', 'що в мене сьогодні?'];
  for (let i = 0; i < 6; i += 1) {
    await type(page, questions[i % questions.length]);
    const between = await newestReplyBetweenBars(page);
    expect(between.ok, `answer ${i + 1}: the newest reply between the bars — ${between.why}`).toBe(true);
    await expectBarsInView(page, `the answer ${i + 1}`);
    const long = await page.evaluate(() => document.scrollingElement!.scrollHeight >= 2 * window.innerHeight);
    if (long && i >= 2) break;
  }
  const height = await page.evaluate(() => [document.scrollingElement!.scrollHeight, window.innerHeight]);
  expect(height[0], `the page is at least twice the screen (${height[0]} vs ${height[1]})`).toBeGreaterThanOrEqual(2 * height[1]);
  await shot(page, 'a1-after-last-answer');
  for (const [where, y] of [['the top', 0], ['the middle', 0.5], ['the end', 1]] as const) {
    await page.evaluate((f) => window.scrollTo(0, f * (document.scrollingElement!.scrollHeight - window.innerHeight)), y);
    await page.waitForTimeout(300);
    await expectBarsInView(page, where);
    if (y === 0) await shot(page, 'a2-scrolled-to-top');
  }
});

// The case of feedback/004 (004-keyboard-edit): the recognised text is corrected from the keyboard and sent.
test('(b) AC-11, AC-13, AC-14: 🎤, 🎤 again ends it; the recognised text is corrected in the field and sent', async ({ page }) => {
  await page.goto('/');
  let recognise: () => void = () => undefined;
  const recognised = new Promise<void>((resolve) => (recognise = resolve));
  await page.route('**/api/transcribe', async (route) => {
    await recognised;
    await route.fulfill({ status: 200, contentType: 'application/json; charset=utf-8', body: JSON.stringify({ text: 'що в мене зьогодні?' }) });
  }, { times: 1 });
  await mic(page).click();
  await expect(page.locator('#status')).toHaveText('Слухаю… Натисніть 🎤 чи ➤, коли закінчите.');
  await page.waitForTimeout(2 * SECOND);
  await mic(page).click({ force: true }); // the second 🎤 ends the recording (AC-11); it pulses, so no stability wait
  await expect(page.locator('#status')).toHaveText(RECOGNISING);
  recognise();
  await expect(field(page)).toHaveValue('що в мене зьогодні?');
  await expect(page.locator('#status')).toHaveText(CHECK);
  await shot(page, 'b1-recognised-in-the-field');
  await field(page).fill('що в мене сьогодні?');
  const request = await sendField(page);
  expect(request.postDataJSON().text, 'what ➤ sent').toBe('що в мене сьогодні?');
  await expect(page.locator('#conversation p.mine').last()).toHaveText('що в мене сьогодні?');
  expect(await lastReplyText(page), 'the answer to the corrected phrase').toContain('На сьогодні');
  await expect(field(page)).toHaveValue('');
  await shot(page, 'b2-corrected-and-answered');
});

// The case of feedback/004 (004-keyboard-edit): a phrase typed without the voice is sent.
test('(c) AC-15: a phrase typed in an empty field is sent by ➤ and answered like a spoken one', async ({ page }) => {
  await page.goto('/');
  await expect(send(page)).toBeDisabled(); // ➤ grey while the field is empty
  const request = await type(page, 'які в мене задачі?');
  expect(request.postDataJSON().text, 'what ➤ sent').toBe('які в мене задачі?');
  await expect(page.locator('#conversation p.mine').last()).toHaveText('які в мене задачі?');
  expect(await lastReplyText(page), 'the answer').toMatch(/Задачі в списку|Відкритих задач немає\./);
  await shot(page, 'c-typed-and-answered');
});

// The case of feedback/003 (003-male-voice): 🔊 reads in the male voice Charon.
test('(d) AC-12: 🔊 reads in the voice Charon', async ({ page }) => {
  await page.goto('/');
  await type(page, 'які в мене задачі?');
  const spoken = page.waitForResponse((r) => r.url().includes('/api/speak'), { timeout: 60 * SECOND });
  await page.locator('#conversation button[aria-label="прочитай"]').last().click();
  const response = await spoken;
  expect(response.status(), '/api/speak').toBe(200);
  expect(response.headers()['x-voice'], 'the voice the server asked for').toBe('Charon');
  writeFileSync(`${OUT}/speak.ogg`, await response.body());
  console.log(`X-Voice: ${response.headers()['x-voice']}; audio ${(await response.body()).length} bytes → ${OUT}/speak.ogg`);
  await shot(page, 'd-speaking');
});
