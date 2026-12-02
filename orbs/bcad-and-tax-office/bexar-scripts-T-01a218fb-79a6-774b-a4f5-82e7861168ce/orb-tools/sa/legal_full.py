"""Full SA legacy legal-description pull: 2 browser workers (own sessions), 1.5 s pause each,
back off to 1 worker on any error/slowdown, stop on any block/challenge. Resumable from raw_full.jsonl."""
import json, gzip, random, collections, subprocess, threading, time, hashlib, os, sys, statistics
W = '/home/user/bexar-bcad/sa-work/'
L = W + 'legal/'
JS = open('/home/user/workspace/.amp/in/orb-backup/sa/rec_js.txt').read()
URL = 'https://legacypermitdataportal.sanantonio.gov/'
OUT, REC, STATE = L + 'raw_full.jsonl', L + 'receipts_full.jsonl', L + 'state_full.json'
BLOCK_WORDS = ['access denied', 'captcha', 'too many requests', 'an error has occurred', 'unhandled error',
               'forbidden', 'service unavailable', 'request rejected']
SLOW_P50 = 17.0  # 2x the sample p50 (8.6 s)


def build_jobs():
    geo = set(json.loads(l)['ap'] for l in open(W + 'geo/links.jsonl'))
    by = collections.defaultdict(list)
    for l in gzip.open(W + 'tiger/sa-legacy-unmatched.jsonl.gz', 'rt'):
        r = json.loads(l)
        if r['token_matched'] or r['ap_number'] in geo: continue
        by[(r['street_key_raw'], r['zip'])].append(r['ap_number'])
    sampled = set()
    for l in open(L + 'sample_unmatched.jsonl'):
        r = json.loads(l); sampled.add((r['street_key_raw'], r['zip']))
    rnd = random.Random(1880)
    keys = [k for k in sorted(by) if k not in sampled]
    rnd.shuffle(keys)
    jobs = [('pool', rnd.choice(sorted(by[k]))) for k in keys]
    # holdout extension: 260 more #188 links (sample gave 43 linked of 100) -> ~150 linked total
    done_hold = set(json.loads(l)['ap'] for l in open(L + 'sample_holdout.jsonl'))
    cand = []
    for fn in ['shared/links_base.jsonl', 'shared/links_188new.jsonl']:
        for l in open(W + fn):
            r = json.loads(l)
            if r['ap'] not in done_hold: cand.append(r)
    hold = random.Random(18802).sample(cand, 260)
    with open(L + 'holdout_full.jsonl', 'w') as f:
        for r in hold: f.write(json.dumps(r) + '\n')
    # interleave holdout evenly through the pull
    step = max(1, len(jobs) // len(hold))
    out = []
    hi = iter(hold)
    for i, j in enumerate(jobs):
        out.append(j)
        if i % step == step - 1:
            h = next(hi, None)
            if h: out.append(('holdout', h['ap']))
    out += [('holdout', h['ap']) for h in hi]
    return out


lock = threading.Lock()
state = {'workers': 2, 'stop': None, 'done': 0, 'errors': collections.Counter(), 'backoff_at': None}
recent = collections.deque(maxlen=20)


def ab(sess, *a, t=60):
    p = subprocess.run(['agent-browser', '--session', sess] + list(a), capture_output=True, text=True, timeout=t)
    return p.stdout


def save_state():
    s = dict(state); s['errors'] = dict(state['errors']); s['t'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    s['recent_p50'] = statistics.median(recent) if recent else None
    json.dump(s, open(STATE, 'w'), indent=1)


def backoff(reason):
    if state['workers'] == 2:
        state['workers'] = 1; state['backoff_at'] = reason
        print('BACKOFF to 1 worker:', reason, flush=True)


def worker(idx, sess, queue, f, rc):
    consec = 0
    while True:
        if state['stop']: return
        if idx == 1 and state['workers'] < 2:
            ab(sess, 'close'); return
        with lock:
            if not queue: return
            name, ap = queue.pop(0)
        t0 = time.time()
        try:
            ab(sess, 'open', URL); ab(sess, 'wait', '2500')
            ab(sess, 'find', 'label', 'A/P #', 'fill', ap); ab(sess, 'find', 'role', 'button', 'click', '--name', 'Search')
            s = ab(sess, 'eval', JS.replace('__AP__', ap), t=120)
            rec = json.loads(json.loads(s.strip()))
        except Exception as e:
            rec = {'ap': ap, 'err': 'exc:' + str(e)[:200]}
        rec['set'] = name; rec['w'] = idx
        rec['t'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()); rec['secs'] = round(time.time() - t0, 1)
        txt = (rec.get('site', '') + rec.get('text', '')).lower()
        blocked = any(w in txt for w in BLOCK_WORDS)
        err = rec.get('err')
        hard = blocked or err in ('noopen', 'nodialog') or str(err or '').startswith('exc')
        with lock:
            if hard:
                # leave the job unrecorded so a resume retries it
                queue.insert(0, (name, ap)); state['errors'][str(err or 'block')[:20]] += 1
            else:
                line = json.dumps(rec); f.write(line + '\n'); f.flush()
                rc.write(json.dumps({'t': rec['t'], 'ap': ap, 'set': name, 'w': idx, 'secs': rec['secs'], 'err': err,
                                     'sha256': hashlib.sha256(line.encode()).hexdigest()}) + '\n'); rc.flush()
                state['done'] += 1; recent.append(rec['secs'])
                if err: state['errors'][err] += 1
            if blocked:
                state['stop'] = f'block/challenge text at {ap}'; print('STOP', state['stop'], flush=True)
            elif hard:
                consec += 1
                backoff(f'{err} at {ap}')
                if state['workers'] == 1 and consec >= 3:
                    state['stop'] = f'3 consecutive failures at 1 worker (last {ap}: {err})'; print('STOP', state['stop'], flush=True)
            else:
                consec = 0
                if len(recent) == recent.maxlen and statistics.median(recent) > SLOW_P50:
                    backoff(f'slowdown p50 {statistics.median(recent):.1f}s')
            if state['done'] % 25 == 0: save_state()
        if hard: time.sleep(30)  # polite pause after any failure
        time.sleep(1.5)


def main():
    jobs = build_jobs()
    done = set()
    if os.path.exists(OUT):
        for l in open(OUT): done.add(json.loads(l)['ap'])
    for l in open(L + 'raw.jsonl'): done.add(json.loads(l)['ap'])
    queue = [j for j in jobs if j[1] not in done]
    state['total'] = len(jobs); state['remaining_at_start'] = len(queue)
    print('jobs', len(jobs), 'remaining', len(queue), flush=True)
    with open(OUT, 'a') as f, open(REC, 'a') as rc:
        ts = [threading.Thread(target=worker, args=(i, f'lpw{i}', queue, f, rc)) for i in range(2)]
        for i, t in enumerate(ts): t.start(); time.sleep(4)
        for t in ts: t.join()
    state['finished'] = not queue and not state['stop']
    save_state()
    for i in range(2): ab(f'lpw{i}', 'close')
    print('DONE' if state['finished'] else f'STOPPED {state["stop"]}', flush=True)
    sys.exit(0 if state['finished'] else 2)


if __name__ == '__main__':
    main()
