# Attach the packet text line(s) holding each permit number (pypdf text from the cited page).
import sys, re, pandas as pd
from pypdf import PdfReader
f, base, out = sys.argv[1:4]
d = pd.read_csv(f, dtype=str).fillna("")
cache = {}
def page_text(sf, pg):
    key = (sf, pg)
    if key not in cache:
        txt = []
        try:
            r = PdfReader(f"{base}/{sf}")
            for p in re.findall(r"\d+", pg) or []:
                i = int(p) - 1
                if 0 <= i < len(r.pages): txt.append(r.pages[i].extract_text() or "")
        except Exception as e: txt.append(f"ERR {e}")
        cache[key] = "\n".join(txt)
    return cache[key]
def lines(r):
    t = page_text(r.source_file, r.page)
    hit = [l.strip() for l in t.splitlines() if re.search(r"(?<![\w-])" + re.escape(r.ap_number) + r"(?![\w-])", l)]
    return " || ".join(hit)[:600]
d["packet_text"] = d.apply(lines, axis=1)
d.to_csv(out, index=False)
print(len(d), "with text", int((d.packet_text != "").sum()))
bad = d[(d.category == "") | d.category.str.startswith("BALCONES")]
print(bad[["ap_number", "category", "packet_text"]].to_string()[:3000])
