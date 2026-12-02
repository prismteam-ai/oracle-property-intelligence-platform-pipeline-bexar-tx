// CivicPlus DocumentCenter: open the folder tree, click folders by visible name, dump the document list (approved profile).
//   node city-docfolder.mjs <site-base> "<folder name>" ["<subfolder>" ...]
import { launch, freshContext } from './profile.mjs';
const [, , base, ...folders] = process.argv;
const b = await launch(); const ctx = await freshContext(b); const p = await ctx.newPage();
await p.goto(`${base}/DocumentCenter`, { waitUntil: 'domcontentloaded', timeout: 60000 });
await p.waitForTimeout(6000);
for (const f of folders) {
  await p.getByText(f, { exact: true }).first().click();
  await p.waitForTimeout(5000);
}
const out = await p.evaluate(() => {
  const t = document.body.innerText; const i = t.indexOf('Display Name');
  return { rows: t.slice(i, i + 4000), links: [...new Set([...document.querySelectorAll('a[href*="DocumentCenter/View"]')].map(a => a.href + ' | ' + a.innerText.trim().slice(0, 70)))].slice(0, 200) };
});
console.log(out.rows.replace(/\s+/g, ' ').slice(0, 3000)); out.links.forEach(l => console.log('  ', l));
await b.close();
