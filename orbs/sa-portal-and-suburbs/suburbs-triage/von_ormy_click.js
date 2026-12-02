const { chromium } = require('/home/user/workspace/pw/node_modules/playwright');
(async () => {
  const b = await chromium.launch({ executablePath: '/home/user/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell' });
  const c = await b.newContext({ userAgent: 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36', locale: 'en-US' });
  const p = await c.newPage();
  p.on('response', async r => { if (/\/api\//.test(r.url())) { let t=''; try{t=(await r.text()).slice(0,3000)}catch(e){}; console.log('RESP', r.status(), r.request().method(), r.url(), r.request().postData()||'', '\n', t.replace(/\s+/g,' ')); } });
  await p.goto(process.argv[2], { waitUntil: 'networkidle' });
  for (const name of process.argv.slice(3)) {
    try { await p.getByText(name, { exact: true }).last().click({timeout:5000}); await p.waitForTimeout(3000); } catch(e) { console.log('click fail', name, e.message.slice(0,100)); }
    const txt = await p.evaluate(() => document.body.innerText);
    console.log('=== after', name, '\n', txt.slice(0,4000));
  }
  await b.close();
})();
