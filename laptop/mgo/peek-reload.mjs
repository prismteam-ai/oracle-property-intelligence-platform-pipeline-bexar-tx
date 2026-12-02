// Close the custom-reports tab I opened, reload the MGO search tab, re-pick Helotes, report header + gate.
import { attach } from "./lib.mjs";
import { prepareCity } from "./mgo.mjs";
const { context } = await attach();
for (const x of context.pages()) if (/custom-reports/.test(x.url())) await x.close();
const p = context.pages().find((x) => /mgoconnect\.org\/cp\/search/.test(x.url()));
const probe = () => p.evaluate(() => ({
  current: (document.body.innerText.match(/Current Jurisdiction:\s*\n?\s*([^\n]+)/) || [])[1],
  gate: /Please associate a contractor license/i.test(document.body.innerText),
  disabled: document.querySelector("button.mgo-primary-btn")?.disabled }));
console.log("before", JSON.stringify(await probe()));
await p.reload({ waitUntil: "domcontentloaded", timeout: 90000 }); await p.waitForTimeout(8000);
console.log("after reload", JSON.stringify(await probe()));
await prepareCity(p, "Helotes"); await p.waitForTimeout(4000);
console.log("after pick", JSON.stringify(await probe()));
await p.screenshot({ path: "/Users/utkuozdil/code/inference-test/.amp/in/artifacts/mgo-helotes-after.png" });
process.exit(0);
