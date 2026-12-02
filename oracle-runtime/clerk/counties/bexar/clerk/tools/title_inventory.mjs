import fs from 'fs';
const h = await import(process.argv[2]);
const rows = Object.values(JSON.parse(fs.readFileSync('/tmp/bexar-transform-clerk/work/all_rows.json', 'utf8'))).filter(r => r.docType === 'DEED');
const c = {}; const ex = {}; const pc = {}; const pex = {};
for (const r of rows) {
  const t = h.deedTitle(r.ocrText); const k = t ? t.deedType : '(none)'; c[k] = (c[k] || 0) + 1; (ex[k] ||= []).length < 2 && ex[k].push((r.ocrText || '').slice(0, 160));
  for (const p of r.parties || []) if (p.type === 'grantee' && p.name) { const x = h.classifyParty(p.name); const kk = x.kind + (x.reason ? ':' + x.reason : ''); pc[kk] = (pc[kk] || 0) + 1; (pex[kk] ||= []).length < 6 && pex[kk].push(p.name); }
}
console.log(rows.length, c); for (const [k, v] of Object.entries(ex)) if (k !== 'Warranty Deed' && k !== 'Special Warranty Deed') console.log(k, v);
console.log(pc); console.log(pex);
