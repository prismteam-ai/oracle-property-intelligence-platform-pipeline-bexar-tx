#!/usr/bin/env python3
"""Convert the probe-found BCAD accounts with the #190 converter (runner/convert.py process_batch: same scripts zips,
same light-year and levy handling, validate online) into $BEXAR_CONVERT_OUT/<track>/props/<shard>/<id>.zip.
  bcad        needs the captures staged under ~/bexar-data/bcad/captures; levy from $LEVYDB (default the runner's
              ~/bexar-data/converted/_work/levy.sqlite)
  tax-office  needs the pages under ~/bexar-data/tax-office/<page> and a receipts JSONL ($RECEIPTS); seed "bcad", so
              BCAD's converted output in $BEXAR_CONVERT_OUT/bcad/props must exist (run bcad first). Items are built as
              the runner's discover_tax does: every READY receipt of the account, the page of the newest.
              SHARED_PAGE=1: accounts whose CAN page was re-fetched for another account on the same CAN (same URL)
              are matched against every READY receipt of that page (the runner would requeue them until a recapture).
usage: BEXAR_CONVERT_OUT=<dir> [LEVYDB=..] [RECEIPTS=..] convert_probe.py <ids.txt> <ledger.jsonl> [workers] [track]
"""
import collections, concurrent.futures as cf, json, os, sys

sys.path.insert(0, os.path.expanduser("~/code/oracle-bexar-convert/bexar-convert/runner"))
import convert as C

if os.environ.get("LEVYDB"):
    C.LEVYDB = os.environ["LEVYDB"]
ids = open(sys.argv[1]).read().split()
ledger = sys.argv[2]
workers = int(sys.argv[3]) if len(sys.argv) > 3 else 16
track = sys.argv[4] if len(sys.argv) > 4 else "bcad"
stage = os.path.join(os.environ["BEXAR_CONVERT_OUT"], "_stage", track)

if track == "tax-office":
    rec = collections.defaultdict(list)
    for l in open(os.environ["RECEIPTS"]):
        r = json.loads(l)
        if r.get("status") == "READY":
            rec[str(r["prop_id"])].append(r)
    items = []
    for i in ids:
        if rec.get(i):
            newest = sorted(rec[i], key=lambda c: c.get("fetched_at") or "")[-1]
            cands = rec[i]
            if os.environ.get("SHARED_PAGE"):  # accounts sharing one CAN page: any READY receipt of that page (same URL)
                cands = [r for rs in rec.values() for r in rs if r["page"] == newest["page"]]
                assert all(r["source_http_request"] == newest["source_http_request"] for r in cands), i
            items.append({"id": i, "seed": "bcad", "page": newest["page"], "receipts": cands})
else:
    items = [{"id": i, "seed": "bcad"} for i in ids]
batches = [items[i:i + 50] for i in range(0, len(items), 50)]


def one(k):
    for attempt in range(6):
        r = C.process_batch(track, [dict(x) for x in batches[k]], os.path.join(stage, str(k)))
        if not r.get("retry"):
            return r
    raise RuntimeError(f"batch {k}: {r}")


with cf.ProcessPoolExecutor(workers) as ex, open(ledger, "w") as out:
    for res in ex.map(one, range(len(batches))):
        for i, r in res["results"].items():
            if isinstance(r, dict):
                out.write(json.dumps({"id": i, **r}) + "\n")
print(json.dumps({"track": track, "items": len(items)}))
