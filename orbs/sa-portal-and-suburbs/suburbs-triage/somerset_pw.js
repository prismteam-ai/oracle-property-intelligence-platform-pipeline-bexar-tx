const { chromium } = require('/home/user/workspace/pw/node_modules/playwright');
(async () => {
  const b = await chromium.launch({ executablePath: '/home/user/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell' });
  const c = await b.newContext({ userAgent: 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36', locale: 'en-US', extraHTTPHeaders: {'Accept-Language':'en-US'} });
  const p = await c.newPage();
  const api = [];
  p.on('response', r => { const u = r.url(); if (/json|_api|ugd|pdf/i.test(r.headers()['content-type']||'') || u.includes('_api/')) api.push(r.status()+' '+u.slice(0,200)); });
  const r = await p.goto(process.argv[2], { waitUntil: 'networkidle', timeout: 45000 });
  console.log('status', r.status(), await p.title());
  await p.waitForTimeout(4000);
  const txt = await p.evaluate(() => document.body.innerText);
  console.log(txt.slice(0, 2500));
  console.log('API:', api.join('\n'));
  await b.close();
})();
