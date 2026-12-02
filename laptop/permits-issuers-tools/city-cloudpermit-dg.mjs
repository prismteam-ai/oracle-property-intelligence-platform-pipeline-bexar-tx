// Load a Cloudpermit public-records page (approved profile) and log its API calls (url + body) to find domain-group lookups.
import { launch, freshContext } from './profile.mjs';
const b = await launch(); const ctx = await freshContext(b); const p = await ctx.newPage();
p.on('request', r => { if (r.url().includes('/api/')) console.log(r.method(), r.url(), (r.postData() || '').slice(0, 300)); });
await p.goto(process.argv[2], { waitUntil: 'networkidle', timeout: 60000 }).catch(e => console.log('goto', e.message.split('\n')[0]));
console.log('title', await p.title());
console.log((await p.evaluate(() => document.body.innerText)).slice(0, 800));
await b.close();
