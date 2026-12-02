// Screenshot every MGO tab and report its URL, login state and gate text. Read-only.
import { attach, MGO_HOSTS } from "./lib.mjs";
const { context } = await attach();
let i = 0;
for (const p of context.pages()) {
  let host = ""; try { host = new URL(p.url()).host; } catch {}
  if (!MGO_HOSTS.includes(host)) continue;
  i++;
  const info = await p.evaluate(() => ({
    gate: (document.body.innerText.match(/Please associate[^\n]*/) || [null])[0],
    user: [...document.querySelectorAll("[class*=user], [class*=profile], [class*=account]")].map((e) => e.innerText.trim()).filter(Boolean).slice(0, 5),
    juris: document.querySelector('span[aria-label="Jurisdiction"]')?.innerText,
    ptype: document.querySelector('span[aria-label="Project Type"]')?.innerText,
    searchDisabled: document.querySelector("button.mgo-primary-btn")?.disabled,
  }));
  await p.screenshot({ path: `/Users/utkuozdil/code/inference-test/.amp/in/artifacts/mgo-tab${i}.png` });
  console.log(i, p.url(), JSON.stringify(info));
}
process.exit(0);
