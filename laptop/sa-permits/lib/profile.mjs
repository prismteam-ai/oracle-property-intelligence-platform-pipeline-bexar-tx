// Approved browser profile (source-access.md §3)
import { createRequire } from 'module';
const require = createRequire('/Users/utkuozdil/code/enact-app-repos/node_modules/');
const { chromium } = require('playwright');
export const UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36';
const EXE = process.env.HS || `${process.env.HOME}/Library/Caches/ms-playwright/chromium_headless_shell-1243/chrome-headless-shell-mac-arm64/chrome-headless-shell`;
export async function launch() {
  // LPDP_PROXY (e.g. socks5://us-phx-wg-socks5-201.relays.mullvad.net:1080) routes the browser through one exit
  return chromium.launch({ executablePath: EXE, headless: true, args: ['--no-sandbox','--disable-web-security','--disable-features=site-per-process','--hide-scrollbars'], ...(process.env.LPDP_PROXY ? { proxy: { server: process.env.LPDP_PROXY } } : {}) });
}
export async function freshContext(browser) {
  const ctx = await browser.newContext({ userAgent: UA, extraHTTPHeaders: { 'Accept-Language': 'en-US,en;q=0.9' } });
  await ctx.addInitScript(() => Object.defineProperty(navigator, 'webdriver', { get: () => undefined }));
  await ctx.route('**/*', r => ['image','stylesheet','font','media','websocket'].includes(r.request().resourceType()) ? r.abort() : r.continue());
  return ctx;
}
