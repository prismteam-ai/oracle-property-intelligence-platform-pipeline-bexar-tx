"""Watchdog for a legal-relink shard's pull.py (1 worker).
- 3-consecutive-failure stop from pull.py: wait 120 s and rerun (resumes).
- Block/challenge text: stop for good.
- Slow-pause: when the rolling p50 (last 20 lookups since the last (re)start) exceeds 17 s, stop pull.py
  cleanly (the in-flight job is not written, so it is retried) and pause 30 min, let one lookup through,
  and resume if it took < 10 s; otherwise pause 60 min, probe, then 120 min, probe. After 3 slow
  pauses in a row, stop for good.
Usage: python -I relink_watchdog.py <venv-python> <shard dir>
Exit: 0 all done, 10 block/challenge, 11 slow after 3 pauses, 12 other stop.
"""
import json, os, signal, statistics, subprocess, sys, threading, time

py, base = sys.argv[1], os.path.abspath(sys.argv[2])
data = os.path.join(base, 'data')
TOTAL = sum(1 for l in open(os.path.join(data, 'jobs.jsonl')) if l.strip())
RC = os.path.join(data, 'receipts_full.jsonl')
PAUSES = [30 * 60, 60 * 60, 120 * 60]
SLOW_P50, PROBE_OK, PROBE_TIMEOUT = 17.0, 10.0, 180
HANG = 600  # no new row for 10 min while running (pull.py's own timeouts cap one job at about 4 min)


def log(*a):
    print(time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'WATCHDOG', *a, flush=True)


def rows():
    p = os.path.join(data, 'raw_full.jsonl')
    return sum(1 for l in open(p) if l.strip()) if os.path.exists(p) else 0


def secs():
    return [json.loads(l)['secs'] for l in open(RC) if l.strip()] if os.path.exists(RC) else []


def start():
    c = subprocess.Popen([py, os.path.join(base, 'scripts', 'pull.py'), '--base-dir', base, '--workers', '1'],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    threading.Thread(target=lambda: [print(l, end='', flush=True) for l in c.stdout], daemon=True).start()
    return c


def halt(c):
    if c.poll() is None:
        c.send_signal(signal.SIGINT)
        try: c.wait(30)
        except subprocess.TimeoutExpired: c.kill(); c.wait()


def run(window_from, probe):
    """Run pull.py. Returns 'exit' when it exits on its own, 'slow' on a slow p50 or a slow probe."""
    c = start(); t0 = time.time(); last_n, last_t = len(secs()), time.time()
    while c.poll() is None:
        time.sleep(2)
        n = len(secs())
        if n != last_n: last_n, last_t = n, time.time()
        elif not probe and time.time() - last_t > HANG:
            log(f'HANG no new row for {HANG}s; restarting pull.py'); halt(c); return 'hang'
        s = secs()[window_from:]
        if probe:
            if s:
                if s[0] >= PROBE_OK:
                    log(f'probe lookup {s[0]}s >= {PROBE_OK}s'); halt(c); return 'probe_slow'
                log(f'probe lookup {s[0]}s ok; resuming'); probe = False
                window_from += 1  # the window counts lookups after the probe
            elif time.time() - t0 > PROBE_TIMEOUT:
                log(f'probe gave no lookup within {PROBE_TIMEOUT}s'); halt(c); return 'probe_slow'
        elif len(s) >= 20 and statistics.median(s[-20:]) > SLOW_P50:
            log(f'p50 {statistics.median(s[-20:]):.1f}s > {SLOW_P50}s; pausing'); halt(c); return 'slow'
    return 'exit'


window_from, probe, ladder = 0, False, 0
while True:
    log('starting pull.py; rows', rows(), 'of', TOTAL, '(probe)' if probe else '')
    r = run(window_from, probe)
    if r == 'hang':
        time.sleep(120); window_from = len(secs()); continue
    if r == 'slow': ladder = 0  # p50 trigger while running normally starts a new pause series
    if r in ('slow', 'probe_slow'):
        if ladder >= len(PAUSES):
            log(f'STOP slow after {len(PAUSES)} slow-pauses in a row'); sys.exit(11)
        log(f'SLOW-PAUSE {ladder + 1}/{len(PAUSES)}: waiting {PAUSES[ladder] // 60} min')
        time.sleep(PAUSES[ladder]); ladder += 1
        window_from, probe = len(secs()), True
        continue
    st = json.load(open(os.path.join(data, 'state_full.json')))
    stop = st.get('stop') or ''
    if rows() >= TOTAL:
        log('DONE rows', rows()); sys.exit(0)
    if stop.startswith('block/challenge'):
        log('STOP block/challenge:', stop); sys.exit(10)
    if stop.startswith('3 consecutive failures'):
        log('3-failure stop; waiting 120 s then resuming:', stop); time.sleep(120)
        window_from, probe = len(secs()), False
        continue
    log('unexpected stop', st.get('stop'), rows()); sys.exit(12)
