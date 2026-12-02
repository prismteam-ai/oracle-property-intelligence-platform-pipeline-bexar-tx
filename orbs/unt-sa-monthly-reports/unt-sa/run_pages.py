"""Classify downloaded pages and extract rows from "$100,000 AND OVER" pages.

usage: python3 run_pages.py [COV_PREFIX ...]   (e.g. 1993 1997-04); appends to raw.jsonl, skips done pages.
"""
import json, os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fetch, extract

TAG = os.environ.get('UNT_TAG', 'a')
RAW = os.path.join(HERE, f'raw_{TAG}.jsonl'); PAGES = os.path.join(HERE, f'pages_done_{TAG}.tsv')
done = {tuple(l.split('\t')[:2]) for l in open(PAGES)} if os.path.exists(PAGES) else set()
want = sys.argv[1:]
for line in open(os.path.join(HERE, 'pages_todo.tsv')):
    cov, ark, seq, label = line.rstrip('\n').split('\t')
    if (ark, seq) in done or (want and not any(cov.startswith(w) for w in want)):
        continue
    url = f'https://texashistory.unt.edu/iiif/ark:/67531/{ark}/m1/{seq}/full/max/0/default.jpg'
    p = fetch.path_for(url)
    if not os.path.exists(p):
        continue
    top = subprocess.run(f"magick '{p}' -colorspace gray -gravity north -crop 100%x45%+0+0 +repage -resize 150% png:- | tesseract - - --psm 6",
                         shell=True, capture_output=True, text=True).stdout.upper()
    over = bool(re.search(r'AND [O0U]VER|[\$S]?1[O0]{2}[,.+ ]?[O0]{3} [-~A]|BUILDINGS \S*1[O0][O0]', top))
    n = 0
    if over:
        rows, info = extract.vote(p)
        with open(RAW, 'a') as f:
            for r in rows:
                r.update(cov=cov, ark=ark, seq=int(seq), image_url=url)
                f.write(json.dumps(r) + '\n')
        n = len(rows)
    with open(PAGES, 'a') as f:
        f.write('\t'.join([ark, seq, cov, 'OVER' if over else '', str(n), re.sub(r'\s+', ' ', top)[:200]]) + '\n')
    print(cov, ark, seq, over, n, flush=True)
