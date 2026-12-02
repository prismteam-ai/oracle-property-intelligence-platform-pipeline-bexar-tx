import { launch, freshContext } from '/Users/utkuozdil/bexar-data/permits-issuers-tools/profile.mjs';
import fs from 'fs';
const b = await launch(); const ctx = await freshContext(b); const p = await ctx.newPage();
const r = await p.goto('https://www.buildzoom.com/terms-of-use', { waitUntil: 'domcontentloaded', timeout: 60000 });
console.log('first status', r && r.status());
for (let i = 0; i < 20; i++) { await p.waitForTimeout(1500); const t = await p.title(); if (!/just a moment|attention/i.test(t)) break; }
const txt = await p.evaluate(() => document.body ? document.body.innerText : '');
console.log('title', await p.title(), 'len', txt.length);
console.log('turnstile/captcha iframe:', await p.locator('iframe[src*="challenges.cloudflare.com"]').count());
fs.writeFileSync('/Users/utkuozdil/bexar-data/permits-issuers2-tools/secondary/bz/tou.txt', txt);
await b.close();
