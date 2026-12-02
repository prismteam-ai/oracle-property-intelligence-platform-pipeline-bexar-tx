import { launch, freshContext } from './profile.mjs';
import fs from 'fs';
const b = await launch(); const ctx = await freshContext(b); const p = await ctx.newPage();
await p.goto(`https://aca-prod.accela.com/COSA/Cap/CapHome.aspx?module=Building&TabName=Building`, { waitUntil: 'domcontentloaded', timeout: 60000 });
for (const id of ['txtGSStartDate','txtGSEndDate']) { const l=p.locator(`input[id$="${id}"]`); await l.click(); await l.press('Control+A'); await l.press('Backspace'); await l.pressSequentially('01/15/2025', {delay: 40}); await l.press('Tab'); console.log(id, await l.inputValue()); }
const btn = p.locator('a[id$="btnNewSearch"]'); console.log('btn', await btn.count());
await btn.click(); await p.waitForTimeout(15000);
const txt = await p.locator('body').innerText(); fs.writeFileSync('/tmp/aca-dbg.txt', txt);
const html = await p.content(); fs.writeFileSync('/tmp/aca-dbg.html', html);
console.log(txt.slice(0, 3000));
await b.close();
