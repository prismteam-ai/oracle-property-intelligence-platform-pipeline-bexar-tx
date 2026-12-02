import { launch, freshContext } from '/home/user/clerk/profile.mjs';
const url = 'https://bexar.tx.publicsearch.us/results?department=RP&docTypes=DEED&limit=250&offset=0&recordedDateRange=20010102%2C20010102&searchType=advancedSearch';
const b = await launch(); const ctx = await freshContext(b); const page = await ctx.newPage(); let frame = null;
page.on('websocket', ws => ws.on('framereceived', f => { const s = String(f.payload); if (s.includes('FETCH_DOCUMENTS_FULFILLED')) frame = s; }));
const t = Date.now(); const r = await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 45000 });
for (let k = 0; k < 900 && !frame; k++) await page.waitForTimeout(100);
const title = await page.title(); const body = (await page.innerText('body').catch(()=>'')).slice(0, 300);
let info = {}; if (frame) { const o = JSON.parse(frame); info = { numRecords: o.payload.meta.numRecords, rows: o.payload.data.byOrder.length, sample: o.payload.data.byHash[String(o.payload.data.byOrder[0])]?.recordedDate }; }
console.log(JSON.stringify({ status: r?.status(), ms: Date.now() - t, title, frame: !!frame, ...info, body: frame ? undefined : body }));
await b.close();
