"""Parse Balcones Heights council packets: building inspection logs (permit # -> address) and
permit fee reports (permit # -> date/type/valuation). Writes raw/bh/parsed_inspections.jsonl,
raw/bh/parsed_fees.jsonl."""
import json, os, re, subprocess, glob, sys

ROOT = sys.argv[1]  # .../raw/bh
rec = {json.loads(l)["file"]: json.loads(l) for l in open(f"{ROOT}/packets/receipts.jsonl")}

DATE = r"(\d{1,2}/\d{1,2}/\d{2,4})"
insp_line = re.compile(r"^\s*" + DATE + r"\s+(\d{3,5})\s{2,}(.*)$")
fee_line = re.compile(r"^ *" + DATE + r" +(\d{3,5}) +(\S+(?: \S+)*?) +([\d,]+\.\d\d) +\$[\d,]+\.\d\d +" + DATE)
pay_line = re.compile(r"^ {0,12}(\d{3,5}) +(\S+(?: \S+)*) {2,}(\S+(?: \S+)*) {2,}(\S+(?: \S+)*) +" + DATE + r" +\d{6,}")
addr_start = re.compile(r"^\d{2,5}[A-Z]?\s+[A-Za-z0-9]")


def pages_of(pdf, embedded=None):
    cache = pdf + ".layout.txt"
    if not os.path.exists(cache):
        subprocess.run(["pdftotext", "-layout", pdf, cache], capture_output=True)
    return open(cache, errors="ignore").read().split("\f")


def docs():
    for f in sorted(glob.glob(f"{ROOT}/packets/*.pdf")):
        b = os.path.basename(f)
        r = rec[b]
        emb = sorted(glob.glob(f"{ROOT}/portfolio/{b[:-4]}/*.pdf"))
        if emb:
            for e in emb:
                yield r, os.path.basename(e), e
        else:
            yield r, None, f


rec_line = re.compile(r"^ *" + DATE + r" +(\d{3,5}) ")


def monthly(lines, r, emb, pno, out):
    """'Monthly Permit Report' tables (2021-2025): date, permit #, type, name, address, valuation."""
    cols, cur = None, None
    for ln in lines + [""]:
        if "Permit Type" in ln and "Address" in ln and "Valuation" in ln and "Name" in ln:
            cols = dict(type=ln.index("Permit Type"), name=ln.index("Name"), addr=ln.index("Address"),
                        val=ln.index("Valuation"))
            continue
        if "Type of" in ln and ln.count("Project/Busi") == 2 and "Job" in ln:  # iWorQ era
            first = ln.index("Project/Busi")
            cols = dict(type=ln.index("Type of"), name=first, addr=ln.index("Project/Busi", first + 1) + 1,
                        val=ln.index("Job") - 4)
            continue
        if cols is None:
            continue
        m = rec_line.match(ln)
        if m or not ln.strip():
            if cur:
                cur["address_text"] = " ".join(cur.pop("_a")).strip()
                cur["permit_type"] = " ".join(cur.pop("_t")).strip()
                out.append(cur)
                cur = None
        if m:
            cur = dict(packet_url=r["url"], packet_file=r["file"], embedded=emb, page=pno,
                       permit_date=m.group(1), permit_no=m.group(2), _a=[], _t=[],
                       valuation=ln[cols["val"] - 2:].split()[0] if ln[cols["val"] - 2:].split() else None,
                       row_text=ln.strip())
        if cur is not None and ln.strip():
            cur["_a"].append(ln[cols["addr"] - 1:cols["val"] - 3].strip())
            cur["_t"].append(ln[cols["type"] - 1:cols["name"] - 1].strip())


insp, fees, monthly_rows = [], [], []
for r, emb, path in docs():
    for pno, page in enumerate(pages_of(path), 1):
        lines = page.split("\n")
        if "Valuation" in page and "Address" in page:
            monthly(lines, r, emb, pno, monthly_rows)
        addr_col = None
        prev = []  # right-column lines since last record
        for ln in lines:
            if re.search(r"PERMIT\s*#", ln) and "ADDRESS" in ln:
                addr_col = ln.index("ADDRESS") - 6
                prev = []
                continue
            # 2025-26 Cloudpermit "Permit Inspection Report": Permit Date | Permit # | Inspection Type | Project/Resident/Business Address
            if "Permit #" in ln and "Inspection Type" in ln and "Project/Resident" in ln:
                addr_col = ln.index("Project/Resident") - 2
                prev = []
                continue
            if re.match(r"^\s*Permit Report\s*$", ln):  # a Cloudpermit permit table follows: not inspection rows
                addr_col = None
            if addr_col is not None:
                m = insp_line.match(ln)
                left, right = ln[:addr_col], ln[addr_col:].strip()
                if m and len(m.group(0)) > 0:
                    # address: same line if it starts with a number, else nearest preceding right-col line
                    cands = [right] + prev[::-1]
                    addr = next((c for c in cands if addr_start.match(c)), None)
                    insp.append(dict(packet_url=r["url"], packet_file=r["file"], embedded=emb, page=pno,
                                     inspection_date=m.group(1), permit_no=m.group(2),
                                     inspection_type=left[m.end(2):].strip() if len(left) > m.end(2) else m.group(3)[:40].strip(),
                                     address_text=addr, row_text=ln.strip()))
                    prev = []
                else:
                    if right:
                        prev.append(right)
                    if re.search(r"^\s*\d+\s+Inspections\s*$", ln) or "Payment Report" in ln or "Permit Fee Report" in ln:
                        addr_col = None
            m = fee_line.match(ln)
            if m:
                fees.append(dict(packet_url=r["url"], packet_file=r["file"], embedded=emb, page=pno,
                                 permit_date=m.group(1), permit_no=m.group(2), permit_type=m.group(3).strip(),
                                 valuation=m.group(4), row_text=ln.strip()))
                continue
            m = pay_line.match(ln) if len(ln) < 250 and re.search(r"\d{6,}", ln) else None
            if m:
                fees.append(dict(packet_url=r["url"], packet_file=r["file"], embedded=emb, page=pno,
                                 permit_date=None, payment_date=m.group(5), permit_no=m.group(1),
                                 permit_type=m.group(2).strip(), business_type=m.group(3).strip(),
                                 name=m.group(4).strip(), row_text=ln.strip()))

with open(f"{ROOT}/parsed_inspections.jsonl", "w") as f:
    for x in insp:
        f.write(json.dumps(x) + "\n")
with open(f"{ROOT}/parsed_fees.jsonl", "w") as f:
    for x in fees:
        f.write(json.dumps(x) + "\n")
with open(f"{ROOT}/parsed_monthly.jsonl", "w") as f:
    for x in monthly_rows:
        f.write(json.dumps(x) + "\n")
print("monthly", len(monthly_rows), "inspections", len(insp), "with addr", sum(1 for x in insp if x["address_text"]),
      "permits", len({x["permit_no"] for x in insp}), "fees", len(fees))
