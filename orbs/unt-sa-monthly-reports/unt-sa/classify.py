"""Flag "BUILDINGS $100,000 AND OVER" pages by OCR of the page's top third.

usage: python3 -I classify.py  -> appends to classified.tsv (cov, ark, seq, flag, title) for every
downloaded image in pages_todo.tsv not yet classified.
"""
import os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'classified.tsv')
done = {tuple(l.split('\t')[1:3]) for l in open(OUT)} if os.path.exists(OUT) else set()
for line in open(os.path.join(HERE, 'pages_todo.tsv')):
    cov, ark, seq, label = line.rstrip('\n').split('\t')
    if (ark, seq) in done:
        continue
    p = fetch.path_for(f'https://texashistory.unt.edu/iiif/ark:/67531/{ark}/m1/{seq}/full/max/0/default.jpg')
    if not os.path.exists(p):
        continue
    t = subprocess.run(f"magick '{p}' -colorspace gray -gravity north -crop 100%x40%+0+0 +repage -resize 150% png:- | tesseract - - --psm 6",
                       shell=True, capture_output=True, text=True).stdout.upper()
    t = re.sub(r'\s+', ' ', t)
    flag = 'OVER' if re.search(r'AND [O0U]VER|[\$S]?1[O0]{2}[,.+ ]?[O0]{3} AND|BUILDINGS \S*1[O0][O0]', t) else ''
    with open(OUT, 'a') as f:
        f.write('\t'.join([cov, ark, seq, flag, t[:300]]) + '\n')
