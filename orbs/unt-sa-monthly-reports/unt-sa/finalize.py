"""Build the UNT-SA deliverable from raw_*.jsonl.

usage: python3 finalize.py OUTDIR
Writes OUTDIR/unt_sa_rows.jsonl (every extracted building/improvement row, linked or not),
OUTDIR/unt_sa_links.jsonl (linked rows only), OUTDIR/receipts.jsonl (portal fetches) and
OUTDIR/summary.json.
"""
import collections, glob, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
tmp = os.path.join(out, '_raw.jsonl')
# raw_fix.jsonl holds pages re-extracted after the skew fix; they replace earlier rows of the same page
fix = os.path.join(HERE, 'raw_fix.jsonl')
done_fix = os.path.join(HERE, 'pages_done_fix.tsv')
fixed = {(l.split('\t')[0], int(l.split('\t')[1])) for l in open(done_fix)} if os.path.exists(done_fix) else set()
with open(tmp, 'w') as f:
    for p in sorted(glob.glob(os.path.join(HERE, 'raw_*.jsonl'))):
        for l in open(p):
            r = json.loads(l)
            if p == fix or (r['ark'], r['seq']) not in fixed:
                f.write(l)
clean = subprocess.run([sys.executable, os.path.join(HERE, 'clean_link.py'), tmp], capture_output=True, text=True, check=True).stdout
os.unlink(tmp)
receipts = {}
for l in open(os.path.join(HERE, 'receipts.jsonl')):
    r = json.loads(l)
    if r['status'] == 200:
        receipts[r['url']] = r

# month gate: line-printer months (before Dec 1990) failed the hand check; other months need the
# OCR quality proxy (permit NNNNNL, valuation >= 100,000, house and street present) >= 0.85
LASER_FROM = '1990-12'
recs = [json.loads(l) for l in clean.splitlines()]
q = collections.defaultdict(lambda: [0, 0])
for r in recs:
    ok = bool(re.fullmatch(r'\d{5}[A-Z]', r['permit_number']) and (r['valuation_usd'] or 0) >= 100000
              and r['house_number'] and r['street_name'])
    q[r['cov']][0] += 1; q[r['cov']][1] += ok
month_quality = {k: round(ok / n, 2) for k, (n, ok) in sorted(q.items())}
included = {k for k, v in month_quality.items() if k >= LASER_FROM and v >= 0.85}
rows, seen = [], set()
stats = collections.Counter()
for r in recs:
    year = r['cov'][:4]
    stats['extracted'] += 1
    if r['cov'] not in included:
        stats['dropped_month_failed_quality_gate'] += 1
        continue
    if r['excluded']:
        stats['excluded_non_building'] += 1
        continue
    if not r['valuation_usd'] or r['valuation_usd'] < 100000:
        r['flags'] = ['valuation-unreadable']
    key = (year, r['permit_number'])
    if key in seen:  # corrected/duplicate report issues repeat permits
        stats['duplicate_in_set'] += 1
        continue
    seen.add(key)
    weak = [f for f in ('house', 'street') if r['agree'][f].startswith(('0/', '1/'))]
    if r['bcad_prop_id'] and weak:  # all three OCR renders disagreed on the address: do not link
        r['bcad_prop_id'], r['link_reason'], r['link_rule'] = None, 'ocr-disagreement', None
    rc = receipts.get(r['image_url'], {})
    item = f"https://texashistory.unt.edu/ark:/67531/{r['ark']}/m1/{r['seq']}/"
    rows.append(dict(
        source='UNT-SA',
        source_record_id=f"UNT-SA-{year}-{r['permit_number']}",
        permit_number=r['permit_number'],
        pid=r['bcad_prop_id'], rule=r['link_rule'], link_reason=r['link_reason'],
        report_month=r['cov'], permit_issue_date=r['date_iso'], date_precision=r['date_precision'],
        house_number=r['house_number'], street=r['street_name'], bldg_suite_plan=r['unit'],
        valuation_usd=r['valuation_usd'], owner=r['owner'], contractor=r['contractor'],
        work_description=r['desc'], improvement_type=r['improvement_type'],
        flags=r.get('flags', []), ocr_votes=r['agree'],
        source_http_request=dict(page=item, image=r['image_url'], fetched_at=rc.get('time'),
                                 http_status=rc.get('status'), sha256=rc.get('sha256')),
    ))
with open(os.path.join(out, 'unt_sa_rows.jsonl'), 'w') as f:
    for r in rows:
        f.write(json.dumps(r) + '\n')
linked = [r for r in rows if r['pid']]
with open(os.path.join(out, 'unt_sa_links.jsonl'), 'w') as f:
    for r in linked:
        f.write(json.dumps(r) + '\n')
with open(os.path.join(out, 'receipts.jsonl'), 'w') as f:
    f.write(open(os.path.join(HERE, 'receipts.jsonl')).read())
by_year = collections.Counter(r['report_month'][:4] for r in rows)
summary = dict(stats, month_quality=month_quality, months_excluded=sorted(set(month_quality) - included), rows=len(rows), linked_rows=len(linked), linked_properties=len({r['pid'] for r in linked}),
               link_reasons=collections.Counter(r['link_reason'] for r in rows if not r['pid']),
               months=sorted({r['report_month'] for r in rows}), rows_by_year=dict(sorted(by_year.items())),
               types=collections.Counter(r['improvement_type'] for r in linked))
json.dump(summary, open(os.path.join(out, 'summary.json'), 'w'), indent=1)
print(json.dumps(summary, indent=1))
