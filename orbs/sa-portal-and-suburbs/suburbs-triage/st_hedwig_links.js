const { chromium } = require('/home/user/workspace/pw/node_modules/playwright');
(async()=>{
 const b = await chromium.launch({executablePath:'/home/user/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell'});
 const p = await b.newPage({userAgent:'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36', extraHTTPHeaders:{'Accept-Language':'en-US'}});
 const r = await p.goto(process.argv[2],{waitUntil:'networkidle'});
 console.log('STATUS', r.status());
 const l = await p.$$eval('a', as=>as.map(a=>a.innerText.trim().replace(/\s+/g,' ')+' | '+a.href).filter(s=>/pdf|agenda|minute|packet/i.test(s)));
 console.log(l.join('\n'));
 await b.close();
})();
