import { attach } from "./lib.mjs";
const { context } = await attach();
const p = context.pages().find((x) => /mgoconnect\.org\/cp\//.test(x.url()));
await p.getByText("Change Jurisdiction", { exact: true }).first().click(); await p.waitForTimeout(4000);
console.log(p.url());
await p.screenshot({ path: "/Users/utkuozdil/code/inference-test/.amp/in/artifacts/mgo-change.png" });
console.log(await p.evaluate(() => document.body.innerText.slice(0, 1500)));
process.exit(0);
