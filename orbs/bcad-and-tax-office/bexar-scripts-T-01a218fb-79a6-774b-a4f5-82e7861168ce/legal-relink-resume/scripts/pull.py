"""Resumable SA Legacy Permit Data Portal legal-description pull (Playwright, headless Chromium).

Usage: python pull.py --base-dir <dir> [--workers 2]
Reads <dir>/data/jobs.jsonl (frozen job list) and appends to <dir>/data/raw_full.jsonl and
receipts_full.jsonl. Jobs already in raw.jsonl / raw_full.jsonl are skipped, so rerunning resumes.
Rules: 1.5 s pause per worker; drop to 1 worker on any error or slowdown (rolling p50 of the last 20
records > 17 s); stop on block/challenge text, or after 3 consecutive failures at 1 worker.
Failed jobs are not written, so a resume retries them.
"""
import argparse, asyncio, collections, hashlib, json, os, statistics, sys, time
from playwright.async_api import async_playwright

URL = 'https://legacypermitdataportal.sanantonio.gov/'
BLOCK_WORDS = ['access denied', 'captcha', 'too many requests', 'an error has occurred', 'unhandled error',
               'forbidden', 'service unavailable', 'request rejected']
SLOW_P50 = 17.0  # 2x the sample p50 (8.6 s)
PAUSE = 1.5


def now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


class Run:
    def __init__(self, base, workers):
        self.d = os.path.join(base, 'data')
        self.js = open(os.path.join(base, 'scripts', 'rec_js.txt')).read()
        self.workers = workers
        self.stop = None
        self.backoff_at = None
        self.errors = collections.Counter()
        self.recent = collections.deque(maxlen=20)
        self.done = 0
        jobs = [json.loads(l) for l in open(os.path.join(self.d, 'jobs.jsonl'))]
        seen = set()
        for fn in ('raw.jsonl', 'raw_full.jsonl'):
            p = os.path.join(self.d, fn)
            if os.path.exists(p):
                for l in open(p):
                    if l.strip(): seen.add(json.loads(l)['ap'])
        self.total = len(jobs)
        self.queue = collections.deque((j['set'], j['ap']) for j in jobs if j['ap'] not in seen)
        self.out = open(os.path.join(self.d, 'raw_full.jsonl'), 'a')
        self.rc = open(os.path.join(self.d, 'receipts_full.jsonl'), 'a')
        print(now(), 'jobs', self.total, 'remaining', len(self.queue), flush=True)

    def save_state(self):
        s = {'workers': self.workers, 'stop': self.stop, 'done_this_run': self.done, 'errors': dict(self.errors),
             'backoff_at': self.backoff_at, 'total': self.total, 'remaining': len(self.queue), 't': now(),
             'recent_p50': statistics.median(self.recent) if self.recent else None}
        json.dump(s, open(os.path.join(self.d, 'state_full.json'), 'w'), indent=1)

    def backoff(self, reason):
        if self.workers > 1:
            self.workers = 1; self.backoff_at = reason
            print(now(), 'BACKOFF to 1 worker:', reason, flush=True)

    async def fetch(self, page, ap):
        await page.goto(URL, wait_until='domcontentloaded', timeout=60000)
        await page.wait_for_timeout(2500)
        await page.get_by_label('A/P #', exact=True).fill(ap, timeout=30000)
        await page.get_by_role('button', name='Search', exact=True).click(timeout=30000)
        s = await asyncio.wait_for(page.evaluate(self.js.replace('__AP__', ap)), 120)
        return json.loads(s)

    async def worker(self, idx, browser):
        ctx = await browser.new_context(viewport={'width': 1280, 'height': 720})
        page = await ctx.new_page()
        consec = 0
        try:
            while not self.stop and self.queue:
                if idx >= self.workers: return
                name, ap = self.queue.popleft()
                t0 = time.time()
                try:
                    rec = await self.fetch(page, ap)
                except Exception as e:
                    rec = {'ap': ap, 'err': 'exc:' + str(e)[:200]}
                rec['set'] = name; rec['w'] = idx; rec['t'] = now(); rec['secs'] = round(time.time() - t0, 1)
                txt = (rec.get('site', '') + rec.get('text', '')).lower()
                blocked = any(w in txt for w in BLOCK_WORDS)
                err = rec.get('err')
                hard = blocked or err in ('noopen', 'nodialog') or str(err or '').startswith('exc')
                if hard:
                    self.queue.appendleft((name, ap)); self.errors[str(err or 'block')[:20]] += 1
                else:
                    line = json.dumps(rec); self.out.write(line + '\n'); self.out.flush()
                    self.rc.write(json.dumps({'t': rec['t'], 'ap': ap, 'set': name, 'w': idx, 'secs': rec['secs'],
                                              'err': err, 'sha256': hashlib.sha256(line.encode()).hexdigest()}) + '\n')
                    self.rc.flush()
                    self.done += 1; self.recent.append(rec['secs'])
                    if err: self.errors[err] += 1
                if blocked:
                    self.stop = f'block/challenge text at {ap}'; print(now(), 'STOP', self.stop, flush=True)
                elif hard:
                    consec += 1
                    self.backoff(f'{err} at {ap}')
                    if self.workers == 1 and consec >= 3:
                        self.stop = f'3 consecutive failures at 1 worker (last {ap}: {err})'
                        print(now(), 'STOP', self.stop, flush=True)
                else:
                    consec = 0
                    if len(self.recent) == self.recent.maxlen and statistics.median(self.recent) > SLOW_P50:
                        self.backoff(f'slowdown p50 {statistics.median(self.recent):.1f}s')
                    print(now(), name, ap, rec['secs'], err or '', rec.get('nparcels'), flush=True)
                if self.done and self.done % 25 == 0: self.save_state()
                if hard: await asyncio.sleep(30)
                await asyncio.sleep(PAUSE)
        finally:
            await ctx.close()

    async def main(self):
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            tasks = []
            for i in range(self.workers):
                tasks.append(asyncio.create_task(self.worker(i, browser)))
                await asyncio.sleep(4)
            await asyncio.gather(*tasks)
            await browser.close()
        finished = not self.queue and not self.stop
        self.save_state()
        print(now(), 'DONE' if finished else f'STOPPED {self.stop or "(interrupted)"}', flush=True)
        return 0 if finished else 2


if __name__ == '__main__':
    a = argparse.ArgumentParser()
    a.add_argument('--base-dir', required=True)
    a.add_argument('--workers', type=int, default=2, choices=[1, 2])
    args = a.parse_args()
    sys.exit(asyncio.run(Run(os.path.abspath(args.base_dir), args.workers).main()))
