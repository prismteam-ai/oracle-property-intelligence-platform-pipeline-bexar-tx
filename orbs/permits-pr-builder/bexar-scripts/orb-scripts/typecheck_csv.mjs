// Compare the improvement_type/action two handler versions give every value of one CSV column under one mapper.
import fs from "node:fs";
const [a, b, csv, col, source, field] = process.argv.slice(2);
const A = await import(a), B = await import(b);
const lines = fs.readFileSync(csv, "utf8").split(/\r?\n/).filter(Boolean);
const parse = (l) => { const out = []; let cur = "", q = false; for (const ch of l) { if (ch === '"') q = !q; else if (ch === "," && !q) { out.push(cur); cur = ""; } else cur += ch; } out.push(cur); return out; };
const hdr = parse(lines[0]); const i = hdr.indexOf(col); if (i < 0) throw new Error(`no column ${col}: ${hdr}`);
const vals = new Set(lines.slice(1).map((l) => parse(l)[i]));
let diff = 0;
for (const v of vals) {
  const rec = { source, source_record_id: "x", source_http_request: {}, fields: { [field]: v } };
  const x = A.mapPermit(rec), y = B.mapPermit(rec);
  if (x.improvement_type !== y.improvement_type || x.improvement_action !== y.improvement_action) { diff++; console.log("DIFF", v, x.improvement_type, y.improvement_type); }
}
console.log(source, vals.size, "values,", diff, "differ");
