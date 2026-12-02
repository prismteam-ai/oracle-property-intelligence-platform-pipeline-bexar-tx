// SmartGov advanced search: run with Module/Status and report result count text + first page ids (approved profile).
import { launch, freshContext } from './profile.mjs';
const [, , base, mod, status] = process.argv;
const b = await launch(); const ctx = await freshContext(b); const p = await ctx.newPage();
await p.goto(`${base}/ApplicationPublic/ApplicationSearchAdvanced`, { waitUntil: 'domcontentloaded', timeout: 60000 });
if (mod) await p.selectOption('select[name="Module"]', mod);
if (status) await p.selectOption('select[name="Status.ProcessState"]', status);
await p.getByRole('button', { name: 'Search' }).last().click();
await p.waitForFunction(() => document.querySelectorAll('[onclick*="Detail/"]').length > 0 , null, { timeout: 60000 }).catch(() => {});
await p.waitForTimeout(3000);
const info = await p.evaluate(() => {
  const t = document.body.innerText;
  const m = t.match(/[^\n]*(\d[\d,]*)\s+(results|records|items)[^\n]*/i);
  const pm = Math.max(0, ...[...document.querySelectorAll('[onclick*="gotoPage("]')].map(e => +((e.getAttribute('onclick').match(/gotoPage\((\d+)\)/) || [])[1] || 0)));
  return { count_line: m && m[0], rows: document.querySelectorAll('[onclick*="Detail/"]').length, pager_max: pm,
    links: [...new Set([...document.querySelectorAll('[onclick*="Detail/"]')].map(e => e.getAttribute('onclick').match(/(\w+)\/Detail/)?.[1]))] };
});
console.log(JSON.stringify({ base, mod, status, ...info }));
await b.close();
