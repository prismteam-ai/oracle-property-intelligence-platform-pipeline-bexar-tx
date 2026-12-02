"""Parse Leon Valley monthly permit reports (2021-2026 layouts) into rows:
file, permit, type, status, created, address.
Columns are sliced at the page header's offsets; the header carries over to later pages.
Status comes from keywords in the record block, since its column moves between layouts.
usage: pdfenv/python -I lv-parse.py <out.csv> <pdf> ..."""
import csv, re, sys
import pypdf

PNUM = re.compile(r"^\s{0,6}((?:[A-Z]{1,4}-)?20\d\d-\d+)\s")
STATUS = [("void", r"\bVoid"), ("cancelled", r"Cancel"), ("denied", r"Denied"), ("withdrawn", r"Withdrawn"),
          ("pending", r"Pending|Under Review|Awaiting"), ("closed", r"Closed|Complete"),
          ("issued", r"Issued"), ("open", r"\bOpen\b")]
out = csv.writer(open(sys.argv[1], "w", newline=""))
out.writerow(["file", "permit", "type", "status", "created", "address", "n_lines"])

def cut(lines, lo, hi):
    return " ".join(" ".join(l[lo:hi].split()) for l in lines).strip()

for f in sys.argv[2:]:
    hdr = None
    for p in pypdf.PdfReader(f).pages:
        lines = (p.extract_text(extraction_mode="layout") or "").splitlines()
        hdr = next((l for l in lines if "Project Type" in l and "Address" in l), hdr)
        if not hdr:
            continue
        cols = sorted((hdr.index(h), h) for h in ("Project Type", "Business Name", "Applicant Email", "Applicant", "Address",
                                                   "Status", "Created", "Issued", "Total Fees") if h in hdr)
        pos = dict((h, i) for i, h in cols)
        nxt = lambda h: next((i for i, x in cols if i > pos[h] + len(h)), len(hdr) + 40)
        prev = max((i, h) for i, h in cols if i < pos["Address"])[1]
        if prev == "Project Type":  # 2021-23 layout: the address column starts right after the type column
            t0, t1 = pos["Project Type"] - 6, pos["Project Type"] + len("Project Type") + 4
            a0 = t1
        else:
            t0, t1 = pos["Project Type"] - 6, nxt("Project Type") - 2
            a0 = pos["Address"] - 14
        a1 = min(nxt("Address") - 4, pos["Address"] + 48)
        idx = [i for i, l in enumerate(lines) if PNUM.match(l)]
        for k, i in enumerate(idx):
            lo = max(i - 3, (idx[k - 1] + i) // 2 + 1 if k else 0)
            hi = (i + idx[k + 1]) // 2 + 1 if k + 1 < len(idx) else min(len(lines), i + 4)
            blk = [l for l in lines[lo:hi] if "PERMIT TOTALS" not in l and not l.strip().startswith("Generated")]
            addr = re.sub(r"\s+", " ", cut(blk, a0, a1))
            rest = " ".join(" ".join(l[t1:].split()) for l in blk)
            st = next((s for s, rx in STATUS if re.search(rx, rest, re.I)), "unknown")
            m = re.search(r"\d{1,2}/\d{1,2}/20\d\d", lines[i][a1:])
            out.writerow([f, PNUM.match(lines[i]).group(1), cut(blk, t0, t1), st, m.group(0) if m else "", addr, len(blk)])
