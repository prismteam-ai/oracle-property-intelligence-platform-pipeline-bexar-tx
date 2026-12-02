"""The lexicon version the publish steps build against: one schema cache directory and its manifest.json.

BEXAR_SCHEMA_CACHE selects the directory (default _work/schema-cache-pinned, the manifest parts 1-5 used;
_work/schema-cache-latest holds the manifest Atlas requires from part 6 on). The Seed and Property
Improvement data-group keys (the root file names in every property) come from that manifest, so a
lexicon change is one directory, not a list of CIDs in each script.
"""
import hashlib
import json
import os

WORK = os.path.join(os.path.expanduser("~"), "bexar-data", "converted", "_work")
CACHE = os.path.abspath(os.path.expanduser(os.environ.get("BEXAR_SCHEMA_CACHE") or os.path.join(WORK, "schema-cache-pinned")))


def keys(cache=CACHE):
    """-> (Seed CID, Property_Improvement CID, manifest sha256) of the cache's manifest.json."""
    path = os.path.join(cache, "manifest.json")
    raw = open(path, "rb").read()
    m = json.loads(raw)
    return m["Seed"]["ipfsCid"], m["Property_Improvement"]["ipfsCid"], hashlib.sha256(raw).hexdigest()


SEED, PI, MANIFEST_SHA256 = keys()
