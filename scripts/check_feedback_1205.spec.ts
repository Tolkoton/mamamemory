/**
 * Check of three owner complaints on the deployed walker revision (2a208bb), by the operator — not by the builder:
 *   feedback/014 (014-photo-lost-after-camera): ＋, the page reloads before a file came back → «Фото не дійшло…», once;
 *   feedback/002 (002-mic-second-press): 🎤, then 🎤 again ends the recording and sends it to recognition;
 *   feedback/010 (010-dead-buttons-look-alive): a disabled button in the conversation is grey, not green.
 *
 * Run by the operator, never by an agent (it needs the walker's login file):
 *   BASE_URL=https://<tag>---mamamemory-walker-2mfebgg56q-ey.a.run.app E2E_STORAGE_STATE=<file> \
 *     npx playwright test scripts/check_feedback_1205.spec.ts --retries=0 --reporter=list
 * Screenshots go to `.engine/artifacts/feedback-1205/`. The camera itself cannot be opened by a headless browser:
 * (014) presses ＋ (the file chooser opens and is left open) and reloads the page — what Android does to the tab.
 */
import { test, expect, devices } from '@playwright/test';
import { mkdirSync } from 'node:fs';

const BASE_URL = process.env.BASE_URL ?? 'https://base-url-is-not-set.invalid';
const STORAGE_STATE = process.env.E2E_STORAGE_STATE;
const OUT = '.engine/artifacts/feedback-1205';
const LOST = 'Фото не дійшло: поки була відкрита камера, телефон перезапустив застосунок. Натисніть ＋ і спробуйте ще раз.';

const { defaultBrowserType: _phoneBrowser, ...PHONE_SCREEN } = devices['iPhone 13'];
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
test.describe.configure({ mode: 'serial', timeout: 5 * 60_000 });
mkdirSync(OUT, { recursive: true });

const lostShown = (page: import('@playwright/test').Page) =>
  page.locator('#conversation p', { hasText: 'Фото не дійшло' });

test('(014) ＋, reload before a file came back → «Фото не дійшло…» once; a returned file → nothing', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('#add')).toBeVisible();
  const chooser = page.waitForEvent('filechooser');
  await page.locator('#add').click();
  await chooser; // the picker is open — the phone unloads the tab here
  await page.reload();
  await expect(lostShown(page)).toHaveCount(1);
  await expect(lostShown(page)).toHaveText(LOST);
  await page.screenshot({ path: `${OUT}/014-photo-lost.png` });
  await page.reload();
  await page.waitForTimeout(2_000);
  await expect(lostShown(page), 'said once, not on every load').toHaveCount(0);

  const picked = page.waitForEvent('filechooser');
  await page.locator('#add').click();
  const sent = page.waitForResponse((r) => r.url().includes('/api/upload'), { timeout: 120_000 });
  await (await picked).setFiles({ name: 'perevirka-014.txt', mimeType: 'text/plain', buffer: Buffer.from('Перевірка 014') });
  await sent;
  await page.reload();
  await page.waitForTimeout(2_000);
  await expect(lostShown(page), 'a file that came back is not reported lost').toHaveCount(0);
});

test('(002) 🎤, then 🎤 again ends the recording and sends it to recognition', async ({ page }) => {
  await page.goto('/');
  await page.route('**/api/transcribe', (route) =>
    route.fulfill({ status: 200, contentType: 'application/json; charset=utf-8', body: JSON.stringify({ text: 'перевірка' }) }));
  const recognised = page.waitForRequest((r) => r.url().includes('/api/transcribe') && r.method() === 'POST');
  await page.locator('#mic').click();
  await expect(page.locator('#status')).toHaveText('Слухаю… Натисніть 🎤 чи ➤, коли закінчите.');
  await page.waitForTimeout(2_000);
  await page.locator('#mic').click({ force: true });
  await recognised;
  await expect(page.locator('#draft')).toHaveValue('перевірка');
  await page.screenshot({ path: `${OUT}/002-mic-second-press.png` });
});

test('(010) a disabled button in the conversation is grey, not green', async ({ page }) => {
  await page.goto('/');
  const colour = await page.evaluate(() => {
    const b = document.createElement('button');
    b.textContent = 'так';
    b.disabled = true;
    document.getElementById('conversation')!.append(b);
    return getComputedStyle(b).backgroundColor;
  });
  expect(colour).toBe('rgb(201, 207, 203)');
});
