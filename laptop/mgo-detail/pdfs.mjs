import { attach } from "../mgo/lib.mjs";
import fs from "fs";
const { context } = await attach();
for (const u of process.argv.slice(2)) {
  const r = await context.request.get(u, { timeout: 60000 });
  const b = await r.body();
  const f = "doc-" + u.split("/").pop().replace(/[^a-z0-9.]+/gi, "_");
  fs.writeFileSync(f, b);
  console.log(r.status(), b.length, f, r.headers()["content-type"]);
}
process.exit(0);
