"""Measure per-item conversion time and throughput at several worker counts (scratch output).
Usage: BEXAR_CONVERT_OUT=<scratch> bench.py <track> <items-per-step> <workers,...> [--batch B]"""
import concurrent.futures as cf, json, os, sys, time, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import convert as C
def main():
    track, n, steps = sys.argv[1], int(sys.argv[2]), [int(x) for x in sys.argv[3].split(",")]
    B = int(sys.argv[sys.argv.index("--batch") + 1]) if "--batch" in sys.argv else 100
    assert C.OUT != os.path.join(C.DATA, "converted")
    import sqlite3
    pub = {r[0] for r in sqlite3.connect(f"file:{C.PUBDB}?mode=ro", uri=True).execute("SELECT id FROM pub")}
    items = []
    if track == "tax-office":
        for line in open(os.path.join(C.DATA, "tax-office/receipts/receipts-multi-exit-1.jsonl")):
            if not line.endswith("\n"): break
            r = json.loads(line)
            if r["status"] == "READY" and r["prop_id"] in pub:
                items.append({"id": r["prop_id"], "page": r["page"], "sha256": r["sha256"], "source_http_request": r["source_http_request"], "seed": "published"})
            if len(items) >= n * len(steps): break
    else:
        for line in open(os.path.join(C.DATA, "bcad/receipts.jsonl")):
            if not line.endswith("\n"): break
            r = json.loads(line)
            if r["status"] == "captured":
                rid = str(r["request_identifier"])
                items.append({"id": rid, "seed": "published" if rid in pub else "account-list"})
            if len(items) >= n * len(steps): break
    out = []
    for k, w in enumerate(steps):
        chunk = items[k * n:(k + 1) * n]
        batches = [chunk[i:i + B] for i in range(0, len(chunk), B)]
        t = time.time(); res = []
        with cf.ProcessPoolExecutor(max_workers=w) as ex:
            fs = [ex.submit(C.process_batch, track, b, os.path.join(C.OUT, track, "_stage", f"w{w}-{i}")) for i, b in enumerate(batches)]
            for f in fs: res.append(f.result())
        wall = time.time() - t
        per = [r2.get("transform_s", 0) + r2.get("validate_s", 0) for r in res for r2 in r["results"].values()]
        tr = [r2.get("transform_s", 0) for r in res for r2 in r["results"].values()]
        st = {}
        for r in res:
            for r2 in r["results"].values(): st[r2["status"]] = st.get(r2["status"], 0) + 1
        out.append({"workers": w, "items": len(chunk), "wall_s": round(wall, 1), "items_per_hour": int(len(chunk) / wall * 3600),
                    "per_item_s_p50": round(statistics.median(per), 4), "transform_s_p50": round(statistics.median(tr), 4),
                    "validate_s_per_batch_mean": round(statistics.mean(r["validate_s"] for r in res), 2),
                    "status": st, "load1": round(os.getloadavg()[0], 2)})
        em = {}
        for r in res:
            for rid, r2 in r["results"].items():
                for e in r2.get("errors", [])[:3] + ([{"error_message": r2["error"]}] if r2.get("error") else []):
                    k = (e.get("error_path", "") + " | " + e["error_message"])[:160]
                    em.setdefault(k, []).append(rid)
        out[-1]["errors"] = {k: [len(v)] + v[:3] for k, v in em.items()}
        print(json.dumps(out[-1]), flush=True)

if __name__ == "__main__":
    main()
