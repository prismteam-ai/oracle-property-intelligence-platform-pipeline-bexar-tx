#!/usr/bin/env python3
"""Merge the published Bexar permits with the new San Antonio legacy and city permits into ONE
Property Improvement group directory (one ZIP per property), ready for validate / hash.

Rules
  * Published permits are kept unchanged and first (append, never drop): every published
    property (rebuilt and CID-checked by rebuild_published_pi.py) is in the output.
  * A property is identified by its exact seed (CID of parcel.json + CID of address.json),
    which fixes the property CID. New permits on a published property are appended to it;
    new permits on any other property create that property (seed and property record as the
    adapter wrote them: the published County seed and property).
  * Dedup: a new permit whose permit_number is already on the same property (published or
    earlier new) is dropped and counted. San Antonio legacy rows whose A/P # is a published
    permit number anywhere were already dropped by the sa-permits build (published-permit
    dedup); here any remaining new permit whose number is published on ANOTHER property is
    only reported. Exact duplicate records (same CID) are dropped silently and counted.
  * request_identifier of every new permit is its permit number (the permit-number step ran
    in convert_one); checked here, a violation stops the run.
  * Unchanged published properties are hard links to the rebuilt ZIPs (no copy).

Usage: merge_pi.py <published-rebuilt-dir> <out-group-dir> <report.json> <track>=<props-dir> [...]
  <props-dir> holds converted property ZIPs (data/*.json) or directories, any depth.
"""
import base64, collections, hashlib, json, os, sys, zipfile

SEED = "bafkreibhurphpjdq33ysit57jtzmdldgngepsdbsw4vm7esawth2ezgaxu"
PI = "bafkreicyzywzwhmguojpi2otgrwsyi37le3u4lnavljbxu76cnrudxaxfu"
SEED_FILES = ("parcel.json", "address.json", "address_has_parcel.json", f"{SEED}.json")
ZIP_TIME = (1980, 1, 1, 0, 0, 0)


def cid(o):
    b = json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return "b" + base64.b32encode(bytes([1, 0xa9, 2, 0x12, 0x20]) + hashlib.sha256(b).digest()).decode().lower().rstrip("=")


def read_prop(path):
    if path.endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            return {n.split("/", 1)[1]: json.loads(z.read(n)) for n in z.namelist() if n.startswith("data/") and n.endswith(".json")}
    return {f: json.load(open(os.path.join(path, f))) for f in os.listdir(path) if f.endswith(".json")}


def permits_of(files):
    root = files[f"{PI}.json"]["relationships"]["property_has_property_improvement"]
    root = root if isinstance(root, list) else [root]
    out = []
    for link in root:
        rel = files[link["/"][2:]]
        out.append(files[rel["to"]["/"][2:]])
    return out


def walk(d):
    for dp, dns, fns in os.walk(d):
        dns[:] = [x for x in dns if not x.startswith((".", "_"))]
        for f in fns:
            if f.endswith(".zip") and not f.startswith("."):
                yield os.path.join(dp, f)
        if any(f == f"{PI}.json" for f in fns):
            dns[:] = []
            yield dp


def write_prop(path, seed_files, prop, permits):
    files = dict(seed_files)
    files["property.json"] = prop
    links = []
    for i, p in enumerate(permits, 1):
        files[f"property_improvement_{i}.json"] = p
        files[f"relationship_property_property_improvement_{i}.json"] = {
            "from": {"/": "./property.json"}, "to": {"/": f"./property_improvement_{i}.json"}}
        links.append({"/": f"./relationship_property_property_improvement_{i}.json"})
    files[f"{PI}.json"] = {"label": "Property Improvement", "relationships": {"property_has_property_improvement": links}}
    with zipfile.ZipFile(path + ".tmp", "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(files):
            z.writestr(zipfile.ZipInfo("data/" + name, ZIP_TIME), json.dumps(files[name]))
    os.replace(path + ".tmp", path)


def main(pub_dir, out, report_path, tracks):
    st = collections.Counter()
    pub = {}
    pub_numbers = collections.defaultdict(set)   # permit number -> seed keys
    for line in open(os.path.join(pub_dir, "index.jsonl")):
        r = json.loads(line)
        pub[r["seed_key"]] = r
        for n in r["permit_numbers"]:
            pub_numbers[str(n)].add(r["seed_key"])
    st["published_properties"] = len(pub)
    st["published_permits"] = sum(r["permits"] for r in pub.values())
    new = collections.OrderedDict()   # seed_key -> {"seed", "prop", "permits": [(track, rec)]}
    for spec in tracks:
        track, d = spec.split("=", 1)
        for p in walk(d):
            files = read_prop(p)
            st[f"{track}_properties_in"] += 1
            key = cid(files["parcel.json"]) + ":" + cid(files["address.json"])
            e = new.setdefault(key, {"seed": {f: files[f] for f in SEED_FILES}, "prop": files["property.json"],
                                     "permits": [], "tracks": set()})
            if cid(e["prop"]) != cid(files["property.json"]):
                st["property_record_differs_between_tracks_kept_first"] += 1
            e["tracks"].add(track)
            for rec in permits_of(files):
                num = str(rec.get("permit_number") or "").strip()
                if not num or rec.get("request_identifier") != num:
                    raise SystemExit(f"{p}: permit request_identifier {rec.get('request_identifier')!r} is not its permit number {num!r}")
                e["permits"].append((track, rec))
                st[f"{track}_permits_in"] += 1
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        os.remove(os.path.join(out, f))
    examples = collections.defaultdict(list)
    for key, r in pub.items():
        src = os.path.join(pub_dir, "props", r["property_cid"] + ".zip")
        e = new.pop(key, None)
        dst = os.path.join(out, r["property_cid"] + ".zip")
        if not e:
            os.link(src, dst)
            st["published_properties_unchanged"] += 1
            continue
        files = read_prop(src)
        if cid(files["property.json"]) != cid(e["prop"]):
            st["new_property_record_differs_from_published_kept_published"] += 1
        permits = permits_of(files)
        have_num = {str(p.get("permit_number")) for p in permits}
        have_cid = {cid(p) for p in permits}
        added = 0
        for track, rec in e["permits"]:
            c, num = cid(rec), str(rec["permit_number"])
            if c in have_cid:
                st[f"{track}_dropped_exact_duplicate"] += 1
                continue
            if num in have_num:
                st[f"{track}_dropped_number_already_on_property"] += 1
                if len(examples["number_on_property"]) < 5:
                    examples["number_on_property"].append(num)
                continue
            permits.append(rec); have_num.add(num); have_cid.add(c); added += 1
            st[f"{track}_permits_appended_to_published_property"] += 1
        write_prop(dst, {f: files[f] for f in SEED_FILES}, files["property.json"], permits)
        st["published_properties_extended" if added else "published_properties_rewritten_no_new_permit"] += 1
    for key, e in new.items():
        permits, have_num, have_cid = [], set(), set()
        for track, rec in e["permits"]:
            c, num = cid(rec), str(rec["permit_number"])
            if c in have_cid:
                st[f"{track}_dropped_exact_duplicate"] += 1
                continue
            if num in have_num:
                st[f"{track}_dropped_number_already_on_property"] += 1
                continue
            if num in pub_numbers:
                st[f"{track}_number_published_on_another_property_kept"] += 1
                if len(examples["number_elsewhere"]) < 5:
                    examples["number_elsewhere"].append(num)
            permits.append(rec); have_num.add(num); have_cid.add(c)
            st[f"{track}_permits_on_new_property"] += 1
        name = "n-" + key.split(":")[0][-24:] + ".zip"
        write_prop(os.path.join(out, name), e["seed"], e["prop"], permits)
        st["new_properties"] += 1
    st["output_properties"] = len(os.listdir(out))
    st["output_permits"] = st["published_permits"] + sum(v for k, v in st.items() if k.endswith(("_appended_to_published_property", "_on_new_property")))
    rep = {"counts": dict(sorted(st.items())), "examples": examples}
    json.dump(rep, open(report_path, "w"), indent=1)
    print(json.dumps(rep["counts"]))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:])
