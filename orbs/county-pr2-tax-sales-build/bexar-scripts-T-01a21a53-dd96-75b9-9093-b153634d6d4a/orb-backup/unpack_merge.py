#!/usr/bin/env python3
"""One chunk of #190's county CAR -> property ZIPs with the Clerk deeds merged (County PR #2b).

Every property of the chunk is unpacked as unpack_chunk.py does (re-hashes to #190's blocks, proven on chunk 0). A
property with a Clerk output ZIP (<clerk root>/<last3>/<id>.zip) then goes through merge_county.py merge_property, the
vetted Clerk rule (bexar-sources.yaml merge.rule): matching BCAD deeds replaced, unmatched Clerk deeds added, unreached
files pruned. merge_property links the Clerk sales histories from ./property.json; in the unpacked layout the property
is b_<cid>.json, so those links are pointed at it afterwards (file names never change CIDs). A property without Clerk
output is written exactly as unpacked.
usage: unpack_merge.py <body.bin> <chunk.csv> <out dir> <report.json> --clerk-root <dir> [--workers N] [--merge-all]
  --merge-all: also run merge_property (with no Clerk ZIP) on properties without one (test: must re-hash unchanged)
"""
import collections, json, multiprocessing as mp, os, shutil, sys, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.expanduser("~/code/oracle-bexar-convert/bexar-convert/vendor/merge"))
import unpack_chunk as U
import merge_county as MC

TMP = "/dev/shm/pr2b/w"


def property_file(d):
    """The property's file: the `from` of the County root's property_has_* relationships."""
    rel = MC._read(os.path.join(d, MC.COUNTY))["relationships"]
    got = set()
    for k, v in rel.items():
        if k.startswith("property_has_") and v is not None:
            for link in MC._links(v):
                got.add(MC._ref(MC._read(os.path.join(d, MC._ref(link)))["from"]))
    if len(got) != 1:
        raise RuntimeError(f"{d}: property files {got}")
    return got.pop()


def merge_clerk(d, clerk_zip, prop):
    """merge_county.py merge_property's Clerk step on an unpacked property, in place. In #190's CAR identical entities
    are one block, so one sales_history file can carry several deeds (BCAD wrote sales_history_1 and _2 with the same
    content). Matching is per deed as in merge_property (instrument number, else volume/book + page; every BCAD deed
    with the key is replaced, as clerk_recount.py counts). A matched deed and its edges go; its sales history goes with
    its edges only when every deed on it is replaced (otherwise an unmatched BCAD deed's sales history stays, as it would
    in BCAD's own layout). Unreached files are pruned afterwards by merge_property itself (proven a no-op on unchanged
    properties). Returns (replaced, added_unmatched, shared_sales_histories)."""
    p = lambda f: os.path.join(d, f)
    root = MC._read(p(MC.COUNTY))
    rel = root["relationships"]
    with zipfile.ZipFile(clerk_zip) as z:
        cfiles = {n[5:]: json.loads(z.read(n)) for n in z.namelist() if n.startswith("data/") and n.endswith(".json")}
    croot = cfiles.pop(MC.COUNTY)["relationships"]
    sh2deeds = collections.defaultdict(set)
    for link in MC._links(rel.get("sales_history_has_deed", [])):
        o = MC._read(p(MC._ref(link)))
        sh2deeds[MC._ref(o["from"])].add(MC._ref(o["to"]))
    bykey = collections.defaultdict(set)
    for sh, deeds in sh2deeds.items():
        for deed in deeds:
            n, vp = MC._deed_key(MC._read(p(deed)))
            if n:
                bykey[("n", n)].add(deed)
            if all(vp):
                bykey[("vp", vp)].add(deed)
    gone_deeds, replaced, unmatched = set(), 0, 0
    for link in MC._links(croot.get("sales_history_has_deed", [])):
        cd = cfiles[MC._ref(cfiles[MC._ref(link)]["to"])]
        n, vp = MC._deed_key(cd)
        hit = (bykey.get(("n", n)) if n else None) or (bykey.get(("vp", vp)) if all(vp) else None)
        if hit:
            gone_deeds |= hit; replaced += 1
        else:
            unmatched += 1
    gone_sh = {sh for sh, deeds in sh2deeds.items() if deeds <= gone_deeds}
    removed = gone_deeds | gone_sh
    for k in list(rel):
        keep = []
        for link in MC._links(rel[k]):
            o = MC._read(p(MC._ref(link)))
            if MC._ref(o["from"]) in removed or MC._ref(o["to"]) in removed:
                continue
            keep.append(link)
        if not keep:  # merge_property keeps an emptied list; the schema wants a missing key, not []
            del rel[k]
        elif isinstance(rel[k], list):
            rel[k] = keep
        else:
            rel[k] = keep[0]
    pre = lambda f: "clerk_" + f
    for f, o in cfiles.items():
        if set(o) == {"from", "to"}:
            o = {"from": {"/": "./" + pre(MC._ref(o["from"]))}, "to": {"/": "./" + pre(MC._ref(o["to"]))}}
        MC._write(p(pre(f)), o)
    for k, v in croot.items():
        rel[k] = MC._links(rel.get(k, [])) + [{"/": "./" + pre(MC._ref(x))} for x in MC._links(v)]
    for i, link in enumerate(MC._links(croot.get("sales_history_has_deed", [])), 1):
        sh = MC._ref(cfiles[MC._ref(link)]["from"])
        f = f"clerk_relationship_property_has_sales_history_{i}.json"
        MC._write(p(f), {"from": {"/": "./" + prop}, "to": {"/": "./" + pre(sh)}})
        rel["property_has_sales_history"] = MC._links(rel.get("property_has_sales_history", [])) + [{"/": "./" + f}]
    MC._write(p(MC.COUNTY), root)
    shared = sum(1 for deeds in sh2deeds.values() if len(deeds) > 1)
    return replaced, unmatched, shared


def one(job):
    pc, groups, clerk_root, merge_all = job
    pid, files = U.property_files(groups)
    cz = os.path.join(clerk_root, pid[-3:].rjust(3, "0"), pid + ".zip")
    cz = cz if os.path.exists(cz) else None
    rep = None
    if cz or merge_all:
        src, dst = f"{TMP}/{pid}.in", f"{TMP}/{pid}.out"
        shutil.rmtree(src, ignore_errors=True)
        os.makedirs(src)
        for n, o in files.items():
            MC._write(os.path.join(src, n), o)
        replaced = unmatched = shared = 0
        if cz:
            replaced, unmatched, shared = merge_clerk(src, cz, property_file(src))
        pr = MC.merge_property(src, dst, None)  # prune only
        files = {n: MC._read(os.path.join(dst, n)) for n in os.listdir(dst)}
        shutil.rmtree(src); shutil.rmtree(dst)
        rep = {"clerk": bool(cz), "replaced": replaced, "added_unmatched": unmatched, "shared": shared,
               "pruned": sum(pr["pruned"].values())}
    U.write_zip(os.path.join(OUT, f"{pid}.zip"), files)
    return pid, rep


if __name__ == "__main__":
    body, csv_path, OUT, rep_path = sys.argv[1:5]
    a = sys.argv
    clerk_root = a[a.index("--clerk-root") + 1]
    workers = int(a[a.index("--workers") + 1]) if "--workers" in a else 16
    merge_all = "--merge-all" in a
    U.load(body)
    props = U.read_csv(csv_path)
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(TMP, exist_ok=True)
    jobs = [(pc, g, clerk_root, merge_all) for pc, g in props.items()]
    st = collections.Counter()
    ids = []
    with mp.get_context("fork").Pool(workers) as pool:
        for pid, r in pool.imap_unordered(one, jobs, chunksize=64):
            ids.append(pid)
            if r and r["clerk"]:
                st["clerk_properties"] += 1
                st["clerk_deeds_replaced"] += r["replaced"]
                st["clerk_deeds_added_unmatched"] += r["added_unmatched"]
                st["properties_with_shared_sales_history"] += r["shared"] > 0
                st["files_pruned"] += r["pruned"]
    if len(set(ids)) != len(ids):
        raise SystemExit("two properties share a parcel_identifier")
    out = {"blocks": len(U.index), "properties": len(ids), **st, "ids": sorted(ids)}
    json.dump(out, open(rep_path, "w"))
    print(json.dumps({k: v for k, v in out.items() if k != "ids"}))
