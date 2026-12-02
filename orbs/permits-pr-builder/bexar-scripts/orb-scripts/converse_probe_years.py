"""Paced IssuedOn range-count probe for Converse SmartGov, reusing harvest.py's fetch helpers.

Usage: converse_probe_years.py OUTDIR "MM/DD/YYYY To MM/DD/YYYY" ...
One worker, GAP (default 5) seconds between requests. Appends {IssuedOn, results} to OUTDIR/counts.jsonl.
"""
import json, os, sys

out, ranges = sys.argv[1], sys.argv[2:]
os.environ.setdefault("GAP", "5")
src = os.path.expanduser("~/bexar-in/next/converse/x/data/harvest.py")
helpers = open(src).read().split("done_path =")[0]  # helpers only, not the day loop
sys.argv = [src, out]
g = {"__name__": "probe"}
exec(compile(helpers, src, "exec"), g)
g["fetch"](g["ADV"] + "?_conv=1", None, "probe-form")
for r in ranges:
    name = "probe-" + r.replace("/", "").replace(" ", "")
    page = g["fetch"](g["ADV"] + "/Search", {"_conv": "1", "Module": "Permitting", "IssuedOn": r,
                      "_applicationSearchPage": "0", "__submitFormValidator__": g["validator"]()}, name)
    n = g["result_count"](page, name)
    with open(out + "/counts.jsonl", "a") as f:
        f.write(json.dumps({"IssuedOn": r, "results": n}) + "\n")
    print(r, n, flush=True)
