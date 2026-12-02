"""Parse SmartGov ParcelDetail pages into rows: file, property_id (BCAD, Converse only), app number, type, status, submitted, issued.
usage: python -I sg-parse-detail.py <out.csv> <detail.html> ..."""
import csv, html, re, sys

def text_lines(path):
    s = open(path, encoding="utf-8", errors="replace").read()
    s = re.sub(r"<script.*?</script>", "", s, flags=re.S)
    return [l.strip() for l in html.unescape(re.sub(r"<[^>]+>", "\n", s)).replace("\xa0", " ").splitlines() if l.strip()]

out = csv.writer(open(sys.argv[1], "w", newline=""))
out.writerow(["file", "property_id", "app_number", "app_type", "status", "submitted", "issued"])
for f in sys.argv[2:]:
    L = text_lines(f)
    pid = ""
    for i, l in enumerate(L):
        if l == "Property ID:" and i + 1 < len(L):
            pid = L[i + 1]
    # application blocks: number, type, status, then "Submitted: ..."
    for i, l in enumerate(L):
        if l.startswith("Submitted:") and i >= 3:
            num, typ, st = L[i - 3], L[i - 2], L[i - 1]
            issued = L[i + 1][len("Issued:"):].strip() if i + 1 < len(L) and L[i + 1].startswith("Issued:") else ""
            out.writerow([f, pid, num, typ, st, l[len("Submitted:"):].strip(), issued])
