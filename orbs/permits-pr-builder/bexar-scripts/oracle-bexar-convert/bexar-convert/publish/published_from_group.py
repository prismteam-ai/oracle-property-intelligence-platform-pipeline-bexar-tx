#!/usr/bin/env python3
"""Published set for merge_pi.py / finalize_pi.py from an existing Property Improvement group directory.

The group directory a previous finalize_pi.py run hashed (<out>/group, one ZIP per property) holds every
record of that archive exactly. This re-hashes it (elephant-cli hash, packed) and writes the layout
rebuild_published_pi.py writes, without rebuilding records from the tables:
  <out>/props/<property_cid>.zip   hard links to the group ZIPs
  <out>/index.jsonl                property_cid, parcel_identifier, seed_key, permits, permit_numbers
  <out>/SOURCE.json                archive_root = the root of that hash (finalize_pi.py then checks it is
                                   the live Atlas entry), the hash.csv sha256, and the counts
Use it to append the next part of a series to the group of the part before it.

--rekey-from <old-schema-cache>: the group was built against an older lexicon (BEXAR_SCHEMA_CACHE is the
current one). Only the Seed and Property Improvement root file names change; every record, relationship
and root content stays byte for byte, so record and property CIDs are unchanged. The group is first
hashed against the old cache, giving the root it was published as (SOURCE.json rekeyed_from.archive_root,
which finalize_pi.py checks against the live Atlas entry); props/ then holds re-keyed copies, and
archive_root is the hash of those against the current cache.

Usage: published_from_group.py [--rekey-from <old-schema-cache>] <group-dir> <out>
Env: ELEPHANT_CLI (default ~/bexar-data/bin/elephant-cli), BEXAR_SCHEMA_CACHE (lexicon_pin.py).
"""
import hashlib, json, os, shutil, subprocess, sys, tempfile, time, zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lexicon_pin  # noqa: E402
import merge_pi  # noqa: E402

CLI = os.environ.get("ELEPHANT_CLI", os.path.expanduser("~/bexar-data/bin/elephant-cli"))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def packed_hash(d, cache, out):
    """-> (archive root, hash.csv sha256) of `elephant-cli hash` of d against a private copy of cache."""
    tmp = tempfile.mkdtemp(dir=out, prefix=".hash-")
    try:
        shutil.copytree(cache, os.path.join(tmp, "cache"))
        for f in os.listdir(os.path.join(tmp, "cache")):
            os.chmod(os.path.join(tmp, "cache", f), 0o644)
        # offline: online, the CLI replaces the cache's manifest with the live one, and the old keys would be lost
        env = {**os.environ, "ELEPHANT_SCHEMA_CACHE_DIR": os.path.join(tmp, "cache"), "ELEPHANT_OFFLINE": "1"}
        p = subprocess.run([CLI, "--json", "hash", d, "--output-zip", os.path.join(tmp, "hashed"), "--output-csv",
                            os.path.join(tmp, "hash.csv"), "--output-car", os.path.join(tmp, "a.car")],
                           capture_output=True, text=True, env=env)
        if p.returncode != 0:
            raise SystemExit(f"hash failed: {p.stderr[-500:]}")
        root = (json.loads(p.stdout).get("car") or {}).get("root")
        if not root:
            raise SystemExit("no archive root in the hash output")
        return root, sha256(os.path.join(tmp, "hash.csv"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def rekey(src, dst, rename):
    """Copy one property ZIP, renaming the data-group root entries in rename; all bytes otherwise identical."""
    with zipfile.ZipFile(src) as zi, zipfile.ZipFile(dst + ".tmp", "w") as zo:
        seen = set()
        for info in zi.infolist():
            data = zi.read(info)
            new = rename.get(info.filename, info.filename)
            seen.add(info.filename)
            out = zipfile.ZipInfo(new, info.date_time)
            out.compress_type, out.external_attr = info.compress_type, info.external_attr
            zo.writestr(out, data)
    if not set(rename) <= seen:
        raise SystemExit(f"{src}: missing root entries {sorted(set(rename) - seen)}")
    os.replace(dst + ".tmp", dst)


def main(group, out, rekey_from=None):
    group, out = os.path.abspath(group), os.path.abspath(out)
    os.makedirs(os.path.join(out, "props"), exist_ok=True)
    rekeyed_from = None
    if rekey_from:
        old_seed, old_pi, old_sha = lexicon_pin.keys(os.path.abspath(rekey_from))
        old_root, old_csv = packed_hash(group, os.path.abspath(rekey_from), out)
        rename = {f"data/{old_seed}.json": f"data/{lexicon_pin.SEED}.json", f"data/{old_pi}.json": f"data/{lexicon_pin.PI}.json"}
        for f in sorted(os.listdir(group)):
            if f.endswith(".zip"):
                rekey(os.path.join(group, f), os.path.join(out, "props", f), rename)
        rekeyed_from = {"group_dir": group, "archive_root": old_root, "hash_csv_sha256": old_csv,
                        "schema_cache": os.path.abspath(rekey_from), "manifest_sha256": old_sha,
                        "seed": old_seed, "property_improvement": old_pi}
        root, hash_csv_sha256 = packed_hash(os.path.join(out, "props"), lexicon_pin.CACHE, out)
    else:
        root, hash_csv_sha256 = packed_hash(group, lexicon_pin.CACHE, out)
    props = permits = 0
    with open(os.path.join(out, "index.jsonl.tmp"), "w") as idx:
        for f in sorted(os.listdir(group)):
            if not f.endswith(".zip"):
                continue
            dst = os.path.join(out, "props", f)
            if not rekeyed_from:
                if os.path.exists(dst):
                    os.remove(dst)
                os.link(os.path.join(group, f), dst)
            files = merge_pi.read_prop(dst)
            numbers = [r.get("permit_number") for r in merge_pi.permits_of(files)]
            pc = f[:-4]
            idx.write(json.dumps({"property_cid": pc, "parcel_identifier": files["parcel.json"]["parcel_identifier"],
                                  "seed_key": merge_pi.cid(files["parcel.json"]) + ":" + merge_pi.cid(files["address.json"]),
                                  "permits": len(numbers), "permit_numbers": numbers}) + "\n")
            props += 1
            permits += len(numbers)
    os.replace(os.path.join(out, "index.jsonl.tmp"), os.path.join(out, "index.jsonl"))
    json.dump({"group_dir": group, "archive_root": root, "hash_csv_sha256": hash_csv_sha256, "properties": props,
               "permits": permits, "check": "archive_root is the packed hash of group_dir, recomputed here"
               + ("; re-keyed: props/ is group_dir with only the root file names changed, rekeyed_from.archive_root"
                  " is the packed hash of group_dir against the old cache" if rekeyed_from else ""),
               "schema_cache": lexicon_pin.CACHE, "manifest_sha256": lexicon_pin.MANIFEST_SHA256, "rekeyed_from": rekeyed_from,
               "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
              open(os.path.join(out, "SOURCE.json"), "w"), indent=1)
    print(json.dumps({"archive_root": root, "properties": props, "permits": permits}))


if __name__ == "__main__":
    args, old = sys.argv[1:], None
    if args[:1] == ["--rekey-from"] and len(args) == 4:
        old, args = args[1], args[2:]
    if len(args) != 2:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    main(*args, rekey_from=old)
