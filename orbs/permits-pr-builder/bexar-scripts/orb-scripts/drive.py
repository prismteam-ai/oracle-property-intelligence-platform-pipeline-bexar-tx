#!/usr/bin/env python3
"""Parallel conversion of the prepared permit zips with the runner's own batch code.

Reuses bexar-convert/runner/convert.py: process_batch (convert_one per item, one online
`elephant-cli validate` per batch, one ZIP per valid property under converted/<track>/props/)
and Track (ledger.jsonl resume, errors.jsonl, HALTED.json at > 0.1 % errors). Skips the runner's
main(), which pins the macOS binary's sha256 and caps workers at 8.

Usage: drive.py <track> [--workers N] [--batch B] [--limit N]
"""
import argparse, concurrent.futures as cf, json, os, sys, time

RUNNER = os.path.expanduser("~/code/oracle-bexar-convert/bexar-convert/runner")
sys.path.insert(0, RUNNER)
import convert as C  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("track")
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--batch", type=int, default=50)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--prepared", help="prepared ZIP dir (default <runner WORK>/<track>/prepared)")
    a = ap.parse_args()
    os.makedirs(C.OUT, exist_ok=True)
    C.LOG = open(os.path.join(C.OUT, "runner.log"), "a", buffering=1)
    missing = C.pin_cache()
    if missing:
        sys.exit(f"pinned schema cache lacks {len(missing)} schemas")
    T = C.Track(a.track)
    if T.halted:
        sys.exit(f"{a.track} HALTED: {T.halted}")
    pdir = a.prepared or os.path.join(C.WORK, a.track, "prepared")
    items = [{"id": f[:-4], "zip": os.path.join(pdir, f)} for f in sorted(os.listdir(pdir))
             if f.endswith(".zip") and f[:-4] not in T.done]
    if a.limit:
        items = items[:a.limit]
    batches = [items[i:i + a.batch] for i in range(0, len(items), a.batch)]
    print(f"{C.iso()} {a.track}: {len(T.done)} already done, {len(items)} to do in {len(batches)} batches, "
          f"{a.workers} workers", flush=True)
    t0, n, seq = time.time(), 0, 0
    retry = []
    with cf.ProcessPoolExecutor(max_workers=a.workers) as ex:
        futs = {}
        queue = list(batches)
        while queue or futs or retry:
            if not queue and retry and not futs:
                time.sleep(30); queue, retry = retry, []
            while queue and len(futs) < a.workers * 2 and not T.halted:
                b = queue.pop(0); seq += 1
                stage = os.path.join(C.OUT, "_stage.noindex", a.track, f"d{os.getpid()}-{seq}")
                futs[ex.submit(C.process_batch, a.track, b, stage)] = b
            if not futs:
                if T.halted:
                    break
                continue
            done, _ = cf.wait(list(futs), return_when=cf.FIRST_COMPLETED)
            for f in done:
                b = futs.pop(f)
                try:
                    res = f.result()
                except Exception as e:
                    print(f"{C.iso()} batch crashed {e!r}; retried", flush=True); retry.append(b); continue
                if res.get("retry"):
                    print(f"{C.iso()} batch retry: {res.get('reason')}", flush=True); retry.append(b); continue
                for rid, r in res["results"].items():
                    T.record(rid, r); n += 1
                T.check_halt()
                if T.halted:
                    print(f"{C.iso()} HALTED {T.halted}", flush=True)
            if time.time() - getattr(main, "last", 0) > 60 or not (queue or futs):
                main.last = time.time()
                el = time.time() - t0
                print(f"{C.iso()} {n}/{len(items)} in {el:.0f}s ({n / max(el, 1):.1f}/s) counts {dict(T.counts)}", flush=True)
    print(json.dumps({"track": a.track, "counts": dict(T.counts), "error_rows": T.error_rows,
                      "halted": bool(T.halted), "seconds": round(time.time() - t0)}), flush=True)
    sys.exit(3 if T.halted else 0)


if __name__ == "__main__":
    main()
