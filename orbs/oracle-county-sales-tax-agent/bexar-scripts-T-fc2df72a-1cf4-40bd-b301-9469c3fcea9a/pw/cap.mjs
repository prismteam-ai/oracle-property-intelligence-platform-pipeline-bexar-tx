// Clerk results-page capture with the approved browser profile (source-access.md §3).
// One results page per fresh browser context. usage: node cap.mjs <url> <out.json>
import { chromium } from 'playwright';
import fs from 'node:fs';
const [url, out] = process.argv.slice(2);
const UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36';
const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME || undefined, args: ['--no-sandbox', '--disable-web-security', '--disable-features=site-per-process', '--hide-scrollbars'] });
const ctx = await browser.newContext({ userAgent: UA, extraHTTPHeaders: { 'Accept-Language': 'en-US,en;q=0.9' } });
await ctx.addInitScript(() => { Object.defineProperty(navigator, 'webdriver', { get: () => undefined }); });
await ctx.route('**/*', (r) => (['image', 'stylesheet', 'font', 'media'].includes(r.request().resourceType()) ? r.abort() : r.continue()));
const page = await ctx.newPage();
const frames = [];
page.on('websocket', (ws) => ws.on('framereceived', (f) => { const s = typeof f.payload === 'string' ? f.payload : f.payload.toString(); if (s.includes('FETCH_DOCUMENTS_FULFILLED') || s.includes('byHash')) frames.push(s); }));
const t0 = Date.now(); let status = null;
try { const r = await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 }); status = r && r.status(); } catch (e) { status = 'err:' + e.message.slice(0, 80); }
for (let i = 0; i < 60 && !frames.length; i++) await page.waitForTimeout(1000);
const title = await page.title().catch(() => '');
fs.writeFileSync(out, JSON.stringify({ url, status, title, ms: Date.now() - t0, frames }));
console.log(JSON.stringify({ status, title, frames: frames.length, bytes: frames.reduce((a, s) => a + s.length, 0), ms: Date.now() - t0 }));
await browser.close();
