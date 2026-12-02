// Approved browser profile (source-access.md §3)
import { createRequire } from 'module';
// Resolve playwright from PLAYWRIGHT_NODE_MODULES (a node_modules dir) or from this file.
const require = createRequire(process.env.PLAYWRIGHT_NODE_MODULES ? process.env.PLAYWRIGHT_NODE_MODULES.replace(/\/?$/, '/') : import.meta.url);
const { chromium } = require('playwright');
export const UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36';
const EXE = process.env.HS || `${process.env.HOME}/Library/Caches/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-mac-arm64/chrome-headless-shell`;
export async function launch(extra = {}) {
  // extra.proxy = { server: 'socks5://<relay>:1080' } routes this browser through one exit
  // (Chromium resolves DNS through a socks5 proxy).
  return chromium.launch({ executablePath: EXE, headless: true, args: ['--no-sandbox','--disable-web-security','--disable-features=site-per-process','--hide-scrollbars'], ...extra });
}
export async function freshContext(browser) {
  const ctx = await browser.newContext({ userAgent: UA, extraHTTPHeaders: { 'Accept-Language': 'en-US,en;q=0.9' } });
  await ctx.addInitScript(() => Object.defineProperty(navigator, 'webdriver', { get: () => undefined }));
  await ctx.route('**/*', r => ['image','stylesheet','font','media','websocket'].includes(r.request().resourceType()) ? r.abort() : r.continue());
  return ctx;
}
