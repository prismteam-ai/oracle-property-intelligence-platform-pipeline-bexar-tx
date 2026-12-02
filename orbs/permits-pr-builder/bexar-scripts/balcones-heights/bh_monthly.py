"""Parse Balcones Heights 'Monthly Permit Report' tables with word x-positions (pdfplumber).
Writes raw/bh/parsed_monthly.jsonl: permit_date, permit_no, permit_type, name, address_text, valuation."""
import json, os, re, glob, sys
import pdfplumber

ROOT = sys.argv[1]
rec = {json.loads(l)["file"]: json.loads(l) for l in open(f"{ROOT}/packets/receipts.jsonl")}
DATE = re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")


def docs():
    for f in sorted(glob.glob(f"{ROOT}/packets/*.pdf")):
        b = os.path.basename(f)
        emb = sorted(glob.glob(f"{ROOT}/portfolio/{b[:-4]}/*.pdf"))
        for e in (emb or [f]):
            yield rec[b], (os.path.basename(e) if emb else None), e


def cand_pages(path):
    txt = open(path + ".layout.txt", errors="ignore").read().split("\f")
    # 2025-26 Cloudpermit "Permit Report" pages print "Permit / Date / #" over two header lines.
    return [i for i, p in enumerate(txt) if "Valuation" in p and ("Address" in p)
            and (re.search(r"Permit\s+(#|Date)", p) or re.search(r"^\s*Permit Report\s*$", p, re.M))]


out = []
for r, emb, path in docs():
    if not os.path.exists(path + ".layout.txt"):
        continue
    pages = cand_pages(path)
    if not pages:
        continue
    with pdfplumber.open(path) as pdf:
        cols = None
        for i in pages:
            words = pdf.pages[i].extract_words(keep_blank_chars=False, use_text_flow=False, x_tolerance=1.5)
            lines = {}
            for w in words:
                lines.setdefault(round(w["top"] / 3), []).append(w)
            rows = [sorted(v, key=lambda w: w["x0"]) for k, v in sorted(lines.items())]
            cur = None
            for ws in rows:
                texts = [w["text"] for w in ws]
                line = " ".join(texts)
                if ("Job" in texts or "Valuation" in texts) and ("Address" in line or "Project/Busi" in line or "Project/Res" in line):
                    pb = [w for w in ws if w["text"].startswith(("Project/Busi", "Project/Res"))]  # Cloudpermit: Project/Resident/Business
                    val = next((w for w in ws if w["text"] in ("Job", "Valuation")), None)
                    typ = next((w for w in ws if w["text"] in ("Type", "Permit") and w["x0"] > 60), None)
                    if len(pb) >= 2 and val:
                        cols = dict(type=pb[0]["x0"] - 80, name=pb[0]["x0"] - 2, addr=pb[1]["x0"] - 2, val=val["x0"] - 25)
                        tw = next((w for w in ws if w["text"] == "Type"), None)
                        if tw:
                            cols["type"] = tw["x0"] - 2
                    continue
                if cols is None:
                    continue
                if DATE.match(texts[0]) and len(texts) > 1 and re.fullmatch(r"\d{3,5}", texts[1]):
                    if cur:
                        out.append(cur)
                    cur = dict(packet_url=r["url"], packet_file=r["file"], embedded=emb, page=i + 1,
                               permit_date=texts[0], permit_no=texts[1], _t=[], _n=[], _a=[], _v=[],
                               row_text=line)
                    ws = ws[2:]
                elif cur is None:
                    continue
                if re.search(r"^\$[\d,.]+$|Total|Page:", line):
                    if cur:
                        out.append(cur)
                        cur = None
                    continue
                for w in ws:
                    x = w["x0"]
                    k = "_v" if x >= cols["val"] else "_a" if x >= cols["addr"] else "_n" if x >= cols["name"] else "_t"
                    cur[k].append(w["text"])
            if cur:
                out.append(cur)

for o in out:
    o["permit_type"] = " ".join(o.pop("_t"))
    o["name"] = " ".join(o.pop("_n"))
    o["address_text"] = " ".join(o.pop("_a"))
    nm = o["name"].split()
    if nm and re.fullmatch(r"\d{2,5}", nm[-1]) and not re.match(r"\d", o["address_text"]):
        o["address_text"] = nm[-1] + " " + o["address_text"]
        o["name"] = " ".join(nm[:-1])
    v = o.pop("_v")
    o["valuation"] = v[0] if v else None
with open(f"{ROOT}/parsed_monthly.jsonl", "w") as f:
    for o in out:
        f.write(json.dumps(o) + "\n")
print("monthly rows", len(out))
