import re
BAD = re.compile(r'\b(IRR|FT|PT|PART|REM|REMAINDER|THRU|ARB|TR|TRACT|RESUB|REPLAT|UNDIV|INT|AC|ACRES|SQ|E|W|N|S|NE|NW|SE|SW|OF|AND)\b|[&,;/]')
RX = re.compile(r'^(N?CB)\s*0*([0-9]+[A-Z]?)\s+(?:BLK|BLOCK)(?:\s+0*([0-9A-Z]+))?\s+LOT\s+0*([0-9]+[A-Z]?)(?:\s+(.*))?$')
QUAL = re.compile(r"[&,;']|\b(THRU|TO|AND|EXC|EXCEPT|OF|FT|IRR|PT|PTS|ARB|REM|LOT|LOTS|BLK|NCB|CB|P|N|S|E|W|NE|NW|SE|SW|ANNXATN|CLOSED|ALLEY)\b|^[0-9]")
def norm(s):
    """Return canonical 'NCB n BLK b LOT l' (or CB ...) or None for anything not a single whole lot."""
    if not s: return None
    s = s.upper().replace('\\"', '"')
    s = re.sub(r'\([^)]*\)', ' ', s)      # parenthesized subdivision names
    s = re.sub(r'"[^"]*"', ' ', s)        # quoted subdivision names
    s = s.replace('"', ' ')
    s = re.sub(r'\s+', ' ', s).strip()
    s = re.sub(r'^NBC\b', 'NCB', s)
    s = re.sub(r'\bBLOCK\b', 'BLK', s)
    s = re.sub(r'\s*,\s*(?=BLK\b)', ' ', s)  # 'NCB 17224 , BLK 2'
    s = re.sub(r'\s+(UT|UNIT|PH|PHASE)\b.*$', '', s) if False else s
    m = RX.match(s)
    if not m: return None
    if m.group(5) and QUAL.search(m.group(5)): return None   # trailing text must be a plain subdivision name
    return f'{m.group(1)} {m.group(2)} BLK {m.group(3) or "-"} LOT {m.group(4)}'
if __name__ == '__main__':
    for t in ['NCB 19128 BLK 130 LOT 11 (NORTHWEST CROSSING UT-40)', 'NCB 17224 (BABCOCK TERRACE SUBD), BLOCK 2 LOT 5',
              'NCB 11769  BLK    3 LOT 15  ', 'NCB 17293  BLK  25  LOT 37  "CARRIAGE HILLS PHASE 1A"',
              'CB 4451B (KALLISON RANCH PH1 UT-11B), BLOCK 47 LOT 17', 'NCB 16093 BLK 1 LOT 2, 3 & NW IRR 429.31 FT OF 1',
              'NCB 17302 BLK 37 LOT N IRR 54.5 FT OF 6 ARB 6D', 'NCB 12516 BLK 6 LOT 7', 'NCB 8205 BLK LOT 7', 'NCB  8406  BLK      LOT   35  ', 'NCB 17601 BLK 2 LOT 1 STONE OAK FIRESTATION SUBD', 'NCB 9674 BLK 5 LOT 11 THRU 24', 'NCB 16435 BLK 1 LOT 6 S A INTERNAT\'L AIRPORT UT-12', 'NCB 15419 BLK 10 LOT E 30 FT OF 32', 'NCB 8501 BLK H LOT 111E EXC NW TR 5 FT', 'NCB 8514 BLK 20 LOT 1&2', 'NCB 1234 BLK 5 LOT W 35 FT OF 7']:
        print(repr(norm(t)), '<-', t)
