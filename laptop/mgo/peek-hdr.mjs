import { attach } from "./lib.mjs";
const { context } = await attach();
const p = context.pages().find((x) => /mgoconnect\.org\/cp\/search/.test(x.url()));
const el = p.getByText("Current Jurisdiction", { exact: false }).first();
console.log(await el.evaluate((e) => { const c = e.closest("a,button,[role=button],div"); return c.outerHTML.slice(0, 800); }));
await el.click(); await p.waitForTimeout(3000);
console.log(p.url());
await p.screenshot({ path: "/Users/utkuozdil/code/inference-test/.amp/in/artifacts/mgo-hdr-click.png" });
process.exit(0);
