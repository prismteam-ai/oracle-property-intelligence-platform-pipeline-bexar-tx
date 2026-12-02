import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fetch, extract
for a in sys.argv[1:]:
    cov, ark, seq = a.split(':')
    url = f'https://texashistory.unt.edu/iiif/ark:/67531/{ark}/m1/{seq}/full/max/0/default.jpg'
    rows, _ = extract.vote(fetch.path_for(url))
    for r in rows:
        r.update(cov=cov, ark=ark, seq=int(seq), image_url=url); print(json.dumps(r), flush=True)
