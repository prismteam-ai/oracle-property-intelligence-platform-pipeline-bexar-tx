// Read-only: find the "advanced reporting" link target on the MGO search page and list API calls it makes.
import { attach, MGO_HOSTS } from "./lib.mjs";
const { context } = await attach();
const p = context.pages().find((x) => { try { return MGO_HOSTS.includes(new URL(x.url()).host); } catch { return false; } });
const a = await p.evaluate(() => [...document.querySelectorAll("a")].filter((e) => /advanced reporting/i.test(e.innerText)).map((e) => ({ href: e.href, target: e.target, onclick: !!e.onclick })));
console.log(JSON.stringify(a));
process.exit(0);
