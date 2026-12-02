// Load one page in the approved browser profile; print status, title, final URL, text head and matching links.
//   node city-page.mjs <url> [link-regex] [textChars=1500]
import { launch, freshContext } from './profile.mjs';
const [, , url, re = 'permit|report', n = '1500'] = process.argv;
const b = await launch(); const ctx = await freshContext(b); const p = await ctx.newPage();
const t0 = Date.now(); let st = null;
try { st = (await p.goto(url, { waitUntil: 'domcontentloaded', timeout: 45000 }))?.status(); await p.waitForTimeout(+(process.env.WAIT || 4000)); if (/Just a moment/.test(await p.title())) { await p.waitForFunction(() => !/Just a moment/.test(document.title), null, { timeout: 30000 }).catch(() => {}); await p.waitForTimeout(4000); } }
catch (e) { console.log(JSON.stringify({ url, error: e.message.split('\n')[0], ms: Date.now() - t0 })); await b.close(); process.exit(0); }
const out = await p.evaluate(([re, n]) => ({ title: document.title, final: location.href, text: (document.body?.innerText || '').replace(/\s+/g, ' ').slice(0, +n),
  links: [...new Set([...document.querySelectorAll('a[href]')].map(a => a.href + ' | ' + a.innerText.trim().slice(0, 60)).filter(h => new RegExp(re, 'i').test(h)))].slice(0, 60) }), [re, n]);
console.log(JSON.stringify({ url, status: st, ms: Date.now() - t0, ...out }, null, 1));
await b.close();
