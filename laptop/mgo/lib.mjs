import { chromium } from "/Users/utkuozdil/bexar-data/kirby-iworq/node_modules/playwright-core/index.mjs";
export const MGO_HOSTS = ["www.mgoconnect.org", "mgoconnect.org"];
export const START_URL = "https://www.mgoconnect.org/cp/search";
const hostOf = (p) => { try { return new URL(p.url()).host; } catch { return ""; } };
export function tabCensus(context) {
  const c = {}; for (const p of context.pages()) { const h = hostOf(p) || "(blank)"; c[h] = (c[h] ?? 0) + 1; } return c;
}
export async function attach() {
  const browser = await chromium.connectOverCDP("http://127.0.0.1:9333");
  const [context] = browser.contexts();
  if (!context) throw new Error("no context");
  return { browser, context };
}
export async function pickMgoTab(context) {
  const mine = context.pages().filter((p) => MGO_HOSTS.includes(hostOf(p)));
  if (mine.length) return mine[0];
  const page = await context.newPage();
  await page.goto(START_URL, { waitUntil: "domcontentloaded", timeout: 90_000 });
  return page;
}
export async function visibleChallenge(page) {
  return page.evaluate(() => {
    const shown = (el) => { if (!el) return false; const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== "hidden"; };
    const frame = (re) => [...document.querySelectorAll("iframe")].find((f) => re.test(f.src) && shown(f));
    const text = document.body?.innerText ?? "";
    if (/Verify you are human/i.test(text) || frame(/challenges\.cloudflare\.com/)) return "turnstile";
    if (frame(/recaptcha\/api2\/bframe/)) return "recaptcha-images";
    const anchor = frame(/recaptcha\/api2\/anchor/);
    const token = document.querySelector("#g-recaptcha-response, textarea[name='g-recaptcha-response']");
    if (anchor && !(token && token.value)) return "recaptcha-checkbox";
    if (frame(/hcaptcha\.com/)) return "hcaptcha";
    if (/Just a moment|cf-chl/i.test(document.title + document.documentElement.innerHTML.slice(0, 5000))) return "cloudflare-wait";
    return null;
  }).catch(() => null);
}
