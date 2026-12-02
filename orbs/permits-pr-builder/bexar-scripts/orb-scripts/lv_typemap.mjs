// Print the mgo-connect mapping of every work type in the LV links (count, type, action).
import fs from "node:fs";
const { mapPermit } = await import(process.argv[2]);
const c = new Map();
for (const l of fs.readFileSync(process.argv[3], "utf8").split("\n").filter(Boolean)) {
  const x = JSON.parse(l);
  const o = mapPermit({ source: "mgo-connect", source_record_id: "x", permit_number: x.permit_number, source_http_request: {},
    fields: { work_type: x.work_type, status: x.status, created: x.date_created, scope: x.scope } });
  const k = `${x.work_type} => ${o.improvement_type} / ${o.improvement_action ?? "-"} / ${o.improvement_status}`;
  c.set(k, (c.get(k) ?? 0) + 1);
}
for (const [k, v] of [...c].sort()) console.log(v, k);
