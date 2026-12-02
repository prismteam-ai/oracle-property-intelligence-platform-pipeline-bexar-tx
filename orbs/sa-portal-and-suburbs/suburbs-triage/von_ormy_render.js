const { chromium } = require('/home/user/workspace/pw/node_modules/playwright');
(async () => {
  const b = await chromium.launch({ executablePath: '/home/user/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell' });
  const c = await b.newContext({ userAgent: 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36', locale: 'en-US', extraHTTPHeaders: {'Accept-Language':'en-US'} });
  for (const u of process.argv.slice(2)) {
    const p = await c.newPage();
    const r = await p.goto(u, { waitUntil: 'networkidle', timeout: 30000 });
    await p.waitForTimeout(2500);
    console.log('=== ' + u + ' ' + (r && r.status()));
    const links = await p.$$eval('a', as => as.map(a => (a.innerText||'').trim().replace(/\s+/g,' ') + ' | ' + (a.getAttribute('data-href')||a.href)).filter(s=>!/parentNav/.test(s)));
    const main = await p.evaluate(() => document.body.innerText);
    console.log(main.slice(main.indexOf('Forms') >=0 ? 0:0, 6000));
    console.log('--links'); console.log(links.filter(l=>/blob|http/i.test(l)).slice(0,200).join('\n'));
    await p.close();
  }
  await b.close();
})();
