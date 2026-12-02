#!/bin/bash
# Balcones Heights gap re-run (2026-12-01): the sender's pipeline (T-01a22b48-6c36) over all 134 packets, with
# - bh_parse.py / bh_monthly.py extended for the 2025-26 Cloudpermit "Permit Report" / "Permit Inspection Report" headers;
# - two image-only inspection-log pages (Feb 2017 p151, May 2017 p101), which OCR cannot read, transcribed from the page
#   images into raw/bh/transcribed_inspections.tsv and appended to parsed_inspections.jsonl (transcribed=true).
set -e
B=$(cd "$(dirname "$0")/.." && pwd); R=$B/raw/bh; P=~/bexar-data/pdfenv/bin/python
cd /tmp
$P -I $B/scripts/bh_parse.py $R
$P -I - "$R" <<'EOF'
import csv, json, sys
R = sys.argv[1]
rec = {json.loads(l)["file"]: json.loads(l) for l in open(f"{R}/packets/receipts.jsonl")}
with open(f"{R}/parsed_inspections.jsonl", "a") as f:
    for t in csv.DictReader(open(f"{R}/transcribed_inspections.tsv"), delimiter="\t"):
        f.write(json.dumps(dict(packet_url=rec[t["packet_file"]]["url"], packet_file=t["packet_file"], embedded=None,
                                page=int(t["page"]), inspection_date=t["inspection_date"], permit_no=t["permit_no"],
                                inspection_type=t["inspection_type"], address_text=t["address_text"], transcribed=True,
                                row_text=" | ".join((t["inspection_date"], t["permit_no"], t["inspection_type"], t["address_text"])))) + "\n")
EOF
$P -I $B/scripts/bh_monthly.py $R
$P -I $B/scripts/bh_stage.py $R $B/staged/bh_v3.jsonl
