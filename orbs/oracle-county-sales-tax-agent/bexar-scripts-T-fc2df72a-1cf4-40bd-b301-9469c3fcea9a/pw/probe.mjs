import { chromium } from 'playwright';
const UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36';
const b = await chromium.launch({ headless: true, args: ['--no-sandbox','--disable-web-security','--disable-features=site-per-process','--hide-scrollbars'] });
const ctx = await b.newContext({ userAgent: UA, extraHTTPHeaders: { 'Accept-Language': 'en-US,en;q=0.9' } });
await ctx.addInitScript(() => { Object.defineProperty(navigator, 'webdriver', { get: () => undefined }); });
const p = await ctx.newPage();
await p.goto(process.argv[2], { waitUntil: 'domcontentloaded', timeout: 60000 }).catch(e=>console.log('goto',e.message.slice(0,80)));
for (let i=0;i<9;i++){ await p.waitForTimeout(10000); console.log(i, await p.title(), p.url().slice(0,90)); if(!(await p.title()).includes('moment')) break; }
await p.screenshot({ path: '/tmp/bx/clerk/chal.png' });
await b.close();
