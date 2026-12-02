# One provenance row per cited packet (from receipts, sha re-verified) + CG per-row printed description.
import sys, csv, json, hashlib, os
B = sys.argv[1]; out = sys.argv[2]
cited = []
for city, f, base in [("balcones-heights", "balcones-heights/bh_linked.csv", "balcones-heights/packets"), ("china-grove", "china-grove/cg_linked.csv", "china-grove")]:
    for sf in sorted({r["source_file"] for r in csv.DictReader(open(f"{B}/{f}"))}):
        cited.append((city, sf, f"{B}/{base}/{sf}"))
rows = []
for city, sf, p in cited:
    rc = json.load(open(p + ".receipt.json"))
    sha = hashlib.sha256(open(p, "rb").read()).hexdigest()
    rows.append({"city": city, "source_file": sf, "url": rc["url"], "final_url": rc.get("final_url", rc["url"]), "http_status": rc["http_status"],
                 "bytes": os.path.getsize(p), "sha256": sha, "sha256_matches_receipt": sha == rc["sha256"], "captured_at": rc["captured_at"],
                 "egress": rc.get("egress", ""), "meeting_date": rc.get("meeting_date", "")})
w = csv.DictWriter(open(f"{out}/packet_provenance.csv", "w", newline=""), fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
cg = []
for r in csv.DictReader(open(f"{B}/china-grove/cg_linked.csv")):
    if r["link"] != "linked" or r["prop_in_199"] == "True": continue
    cg.append({"ap_number": f"CG-{r['month']}-{r['address']}", "bcad_prop_id": r["prop_ids"], "month": r["month"], "address": r["address"],
               "applicant": r["applicant"], "description": r["description"], "source_file": r["source_file"], "page": r["page"]})
w = csv.DictWriter(open(f"{out}/cg_links_description.csv", "w", newline=""), fieldnames=list(cg[0])); w.writeheader(); w.writerows(cg)
print(len(rows), "packets; all sha match:", all(r["sha256_matches_receipt"] for r in rows), "| cg rows", len(cg), len({c["bcad_prop_id"] for c in cg}))
import collections; print(collections.Counter(c["description"] for c in cg).most_common(25))
