// What a browser with the walker's login file sees on the app's first screen (J-4 run, 2026-11-19).
// BASE_URL — the revision; E2E_STORAGE_STATE — the login file. Prints the URL, the cookie's fate, the text.
const { chromium, devices } = require('@playwright/test');

(async () => {
  const { defaultBrowserType: _browser, ...phone } = devices['iPhone 13'];
  const browser = await chromium.launch();
  const context = await browser.newContext({ ...phone, locale: 'uk-UA', storageState: process.env.E2E_STORAGE_STATE });
  const base = process.env.BASE_URL;
  console.log('cookies before', (await context.cookies(base)).map((c) => `${c.name} domain=${c.domain} expires=${c.expires}`));
  const page = await context.newPage();
  page.on('console', (m) => console.log('console', m.type(), m.text().slice(0, 200)));
  page.on('pageerror', (e) => console.log('pageerror', String(e).slice(0, 300)));
  page.on('response', (r) => {
    if (r.url().startsWith(base)) console.log('response', r.status(), r.url().slice(base.length, base.length + 80));
  });
  await page.goto(base + '/');
  await page.waitForTimeout(4000);
  console.log('final url', page.url().replace(/[?#].*/, ''));
  console.log('textboxes', await page.getByRole('textbox').count(), 'visible', await page.getByRole('textbox').filter({ visible: true }).count());
  console.log('body', (await page.locator('body').innerText()).replace(/\s+/g, ' ').slice(0, 600));
  await browser.close();
})();
