import { launch, freshContext } from '/Users/utkuozdil/bexar-data/permits-issuers-tools/profile.mjs';
import fs from 'fs';
const b = await launch(); const ctx = await freshContext(b); const p = await ctx.newPage();
await p.goto('https://www.buildzoom.com/', { waitUntil: 'domcontentloaded', timeout: 60000 });
for (let i = 0; i < 20; i++) { await p.waitForTimeout(1500); if (!/just a moment/i.test(await p.title())) break; }
const links = await p.evaluate(() => [...document.querySelectorAll('a')].map(a => [a.innerText.trim(), a.href]).filter(([t,h]) => /terms|robots|privacy/i.test(t + h)));
console.log(JSON.stringify(links));
const t = links.find(([t,h]) => /terms/i.test(t + h));
if (t) { await p.waitForTimeout(3000); await p.goto(t[1], { waitUntil: 'domcontentloaded' }); for (let i = 0; i < 20; i++) { await p.waitForTimeout(1500); if (!/just a moment/i.test(await p.title())) break; } await p.waitForTimeout(2000); console.log("title", await p.title());
  fs.writeFileSync('/Users/utkuozdil/bexar-data/permits-issuers2-tools/secondary/bz/tou.txt', await p.evaluate(() => document.body.innerText)); console.log('terms', p.url()); }
await b.close();
