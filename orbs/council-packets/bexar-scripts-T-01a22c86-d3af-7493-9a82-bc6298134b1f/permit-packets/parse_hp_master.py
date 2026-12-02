"""Parse a Hollywood Park 'PROJECT MASTER REPORT' PDF text into permit rows.
usage: python3 -I parse_hp_master.py <pdf> <source_url> <out.csv>
Keeps building/improvement permits only; drops pet, pool passes, tree, sign, alarm,
backflow, C of O. No personal names are emitted (ISSUED TO / contractor fields ignored)."""
import csv, re, subprocess, sys

pdf, url, out = sys.argv[1:4]
text = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True).stdout
pages = text.split("\f")

DROP = re.compile(r"PET|SWP|SWIM|TREE|SIGN|ALARM|BACKFLOW|CERTIFICATE OF OCC|EMPLOYEE PASS|PUNCH CARD|GARAGE|ESTATE SALE", re.I)
rows, all_types = [], {}
cur = None
for pno, page in enumerate(pages, 1):
    for line in page.splitlines():
        m = re.match(r"\s*PROJECT:\s*(\d+)\s+-\s+(.*?)\s{2,}TYPE:\s*(.*)$", line)
        if m:
            cur = {"num": m.group(1), "desc": m.group(2).strip(), "type": re.sub(r"\s+", " ", m.group(3)).strip(), "page": pno}
            all_types[cur["desc"]] = all_types.get(cur["desc"], 0) + 1
            continue
        if cur is None:
            continue
        m = re.match(r"\s*PROPERTY:\s*(.+?)\s*$", line)
        if m and "addr" not in cur:
            cur["addr"] = re.sub(r"\s+", " ", m.group(1))
            continue
        m = re.search(r"APPLIED DATE:\s*([\d/]+)\s+ISSUED DATE:\s*([\d/]+)", line)
        if m and "issued" not in cur:
            cur["applied"], cur["issued"] = m.group(1), m.group(2)
            if not DROP.search(cur["desc"] + " " + cur["type"]):
                rows.append(cur)
            continue
        m = re.match(r"\s*SEGMENT:\s*.+?\s+-\s+(.+?)\s*$", line)
        # first work segment; BCAD rows are appraisal-district notifications, not the work
        if m and "issued" in cur and "segment" not in cur and "BEXAR COUNTY APPRAISAL" not in m.group(1):
            cur["segment"] = m.group(1)

with open(out, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["city", "address", "permit_number", "type", "date", "source_url", "page"])
    for r in rows:
        mo, d, y = r["issued"].split("/")
        w.writerow(["Hollywood Park", r["addr"], "HP-PKT-" + r["num"], (r["desc"] + " / " + r.get("segment", "")).title().rstrip(" /"), f"{y}-{int(mo):02d}-{int(d):02d}", url, r["page"]])
print("all projects by description:", sum(all_types.values()), all_types, file=sys.stderr)
print("kept:", len(rows), file=sys.stderr)
