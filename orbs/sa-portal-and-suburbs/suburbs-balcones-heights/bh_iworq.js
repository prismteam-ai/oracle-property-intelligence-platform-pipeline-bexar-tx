const { chromium } = require('/home/user/workspace/pw/node_modules/playwright');
(async () => {
  const b = await chromium.launch({ executablePath: '/home/user/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell' });
  const c = await b.newContext({ userAgent: 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36', locale: 'en-US', extraHTTPHeaders: {'Accept-Language':'en-US'} });
  await c.addInitScript(() => Object.defineProperty(navigator, 'webdriver', { get: () => undefined }));
  const p = await c.newPage();
  for (const u of process.argv.slice(2)) {
    try { const r = await p.goto(u, { waitUntil: 'networkidle', timeout: 30000 });
      const t = (await p.innerText('body')).replace(/\s+/g,' ').slice(0,600);
      console.log(u, r && r.status(), p.url(), '|', t); } catch (e) { console.log(u, 'ERR', e.message.slice(0,200)); }
  }
  await b.close();
})();
