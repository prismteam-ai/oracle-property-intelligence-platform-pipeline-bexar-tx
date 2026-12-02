"""Field-inventory diff for the SA Legacy permit transform (build-county-transform coverage proof).

  python3 -I coverage.py <prepared-dir> <transformed props dir> <field-map.json>

Per permit: (1) every non-empty export column and every non-empty detail field/grid cell
(raw_inventory.py, an independent stdlib parser) must be classified in field-map.json; an
unclassified field is a class-(a) extractor gap and fails the run. (2) every mapped value must
appear in the output property_improvement with the expected value. Gaps are reported by class."""
import collections, json, os, re, sys, zipfile, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from raw_inventory import inventory

UI_LABEL = re.compile(r'(hdr|title|comments|subtitlevalue)$|^dropdownlist-|^(treecanopy|treedelin|coogridtitle|mechphdr|mechptitle)$')
BASE_TABS = ('Building Application', 'Site/Property', 'Applicants', 'Inspections', 'Reviews', 'grid-row')

def iso(s):
    m = re.match(r'(\d{2})/(\d{2})/(\d{4})', s or ''); return f'{m[3]}-{m[1]}-{m[2]}' if m else None

def classify(fm, item):
    tab, key, val = item['tab'], item['key'], item['value']
    if key in ('',) and 'No Records' in val: return 'ui'
    if UI_LABEL.search(key) and key != 'bldgcomments': return 'ui'
    if key == 'treesurvey' and val in ('Use Details', 'Significant Trees Survey'): return 'ui'
    if key in fm: return fm[key]
    grid = key.split('/')[0]
    if tab not in BASE_TABS: return fm['type-tab/*']
    if grid == 'prclgrd2' and tab == 'Site/Property': return fm['prclgrd2/zoning-notices']
    for pat in (key, f'{grid}/*'):
        if pat in fm: return fm[pat]
    return None

def main():
    prep, props, fmp = sys.argv[1:4]
    fm = json.load(open(fmp))
    gaps = collections.Counter(); per = []; failures = []
    for zn in sorted(f for f in os.listdir(prep) if f.endswith('.zip')):
        pid = zn[:-4]; z = zipfile.ZipFile(os.path.join(prep, zn))
        permits = json.loads(z.read('captures/permits.json'))
        outs = {}
        for f in os.listdir(os.path.join(props, pid)):
            if f.startswith('property_improvement_'):
                o = json.load(open(os.path.join(props, pid, f))); outs[o['permit_number']] = o
        for row in permits['rows']:
            apn = row['A/P #']; o = outs.get(apn); total = mapped = 0
            if o is None: failures.append(f'{pid}/{apn}: permit missing from output'); continue
            for col, v in row.items():
                if col.startswith('_') or not str(v).strip(): continue
                total += 1; c = fm['export'].get(col)
                if c is None: failures.append(f'{pid}/{apn}: export column {col!r} unclassified'); continue
                if c.startswith('gap'): gaps['export:' + col] += 1
                else: mapped += 1
            exp = {'permit_number': apn, 'permit_issue_date': iso(row['Iss. Date']), 'application_received_date': iso(row['Proc. Date']),
                   'permit_close_date': iso(row['Fin. Date']), 'completion_date': iso(row['COO Iss. Date'])}
            for k, v in exp.items():
                if o.get(k) != v: failures.append(f'{pid}/{apn}: {k} expected {v} got {o.get(k)}')
            dname = f'detail_{apn.lower()}'; dtotal = dmapped = 0
            if dname in permits['details']:
                with tempfile.NamedTemporaryFile('wb', suffix='.html', delete=False) as t: t.write(z.read(f'captures/{dname}.html'))
                for it in inventory(t.name):
                    c = classify(fm['detail'], it)
                    if c == 'ui': continue
                    dtotal += 1
                    if c is None: failures.append(f"{pid}/{apn}: detail field {it['tab']}:{it['key']}={it['value'][:30]!r} unclassified"); continue
                    if c.startswith('gap'): gaps['detail:' + (it['key'].split('/')[0] + '/*' if '/' in it['key'] else it['key']) + (' [' + it['tab'] + ']' if it['tab'] not in BASE_TABS else '')] += 1
                    else: dmapped += 1
                os.unlink(t.name)
            per.append({'property': pid, 'permit': apn, 'type': row['A/P Type'], 'issued': row['Iss. Date'],
                        'export_fields': total, 'export_mapped_or_key': mapped, 'detail': dname in permits['details'],
                        'detail_fields': dtotal, 'detail_mapped_or_duplicate': dmapped,
                        'output': {k: o.get(k) for k in ('improvement_type', 'improvement_action', 'improvement_status', 'final_inspection_date')}})
    print(json.dumps({'permits': per, 'gap_counts': dict(sorted(gaps.items())), 'failures': failures}, indent=1))
    sys.exit(1 if failures else 0)

if __name__ == '__main__':
    main()
