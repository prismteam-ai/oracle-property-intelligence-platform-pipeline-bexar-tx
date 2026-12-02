"""Build the three county-coverage CSVs (counties, classes, jobs) from cloud-reachable sources only.

Sources:
  Atlas main index.json and Publish PRs (open and merged)  GitHub, elephant-xyz/atlas (public), through `gh`
  CountyTables manifests (rows of every lexicon table)      public Filebase IPFS gateway, dag-json read as JSON
  local inputs (one file per mining machine)                mined counts, origin and held-county class rows the
                                                            county repair job exports (export_local_inputs.py),
                                                            merged across machines by merge_inputs.py
  parcel-counts.csv, county-fips.csv, held.json,            reviewed reference data in this directory, updated
  origins.csv, held-classes.csv                             by PR when a county is added

Properties with at least one sale, tax or permit record (the "<class>: properties" rows of classes.csv) are the
distinct properties in an archive's edge tables. Row counts are in the manifest; distinct counts are not, so they
come from the repair job's export (local-inputs.json, by manifest CID) or, with --count-properties and DuckDB
installed, from downloading the edge tables of a published archive once (cached by CID like the manifests). An
archive with neither has no count: the build never substitutes the row count.

"In the MCP" is the county's published Atlas main row count: the Elephant MCP serves Atlas main, so a county is
queryable once it is published there (until the next MCP sync picks up a fresh merge).

  python3 county-coverage/build_csvs.py --inputs county-coverage/local-inputs.json --out out/
  python3 county-coverage/build_csvs.py --inputs inputs/ --out out/     # every machine's *.json in inputs/, merged

Only the Python standard library and the GitHub CLI are used, so it runs as-is on a GitHub Actions runner.
"""
import argparse, csv, json, os, re, subprocess, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

import merge_inputs
import property_counts

HERE = os.path.dirname(os.path.abspath(__file__))
ATLAS = 'elephant-xyz/atlas'
GATEWAY = 'https://ipfs.filebase.io/ipfs'
RELATIONS = lambda table: '_has_' in table or table == 'properties'
# Display labels: sentence case, lexicon names with spaces (sales_history -> Sales history).
label = lambda text: text[:1].upper() + text[1:]
lexicon_label = lambda name: label(name.replace('_', ' '))
COUNTY_FIELDS = ['state', 'county', 'official_parcels', 'mined', 'passed_validation', 'in_atlas', 'in_mcp', 'stage',
                 'atlas_pr', 'parcels_source', 'origin', 'records_mined', 'records_in_mcp', 'data_groups', 'fips']


# ---------------------------------------------------------------- fetching

def gh_json(*args):
    for attempt in range(4):
        r = subprocess.run(['gh', *args], capture_output=True, text=True)
        if r.returncode == 0:
            return json.loads(r.stdout) if r.stdout.strip() else None
        time.sleep(5 * 2 ** attempt)
    raise RuntimeError(f'gh {" ".join(args)}: {r.stderr.strip()}')


def manifest_rows(cid, attempts=6):
    """Rows of every table in a CountyTables manifest; None if the gateway never answers."""
    for i in range(attempts):
        if i:
            time.sleep(5 * 2 ** i)
        try:
            with urllib.request.urlopen(f'{GATEWAY}/{cid}?format=raw', timeout=90) as r:
                m = json.loads(r.read())
            return {k: t.get('rows') for k, t in (m.get('tables') or {}).items()}
        except Exception:  # gateway 429s and timeouts: back off and retry
            continue
    return None


PROPERTIES = 'properties:'  # cache key prefix: 'properties:<manifest CID>' -> {class table: distinct properties}


def count_properties(groups, cache, budget_mb):
    """Fill the cache with the properties-with counts of archives it lacks, downloading at most `budget_mb` of edge
    tables this run (largest archives wait for a later run). Failures leave the count unknown."""
    left = budget_mb * 1_000_000
    for cid in sorted({g['tables'] for g in groups}):
        tables = cache.get(cid) or {}
        if PROPERTIES + cid in cache or not any(tables.get(edge) for edge in property_counts.EDGES.values()):
            continue
        try:
            counts, size = property_counts.remote(cid, left)
        except Exception as e:  # unknown stays unknown; the next run tries again
            print(f'property counts: {cid}: {e}')
            continue
        if counts is None:
            print(f'property counts: {cid} needs {size / 1e6:.0f} MB, over what is left of the budget')
            continue
        left -= size
        cache[PROPERTIES + cid] = counts
        print(f'property counts: {cid} {counts} ({size / 1e6:.0f} MB)')


def fetch(cache, count_budget_mb=None):
    """`cache` maps a manifest CID to its table rows. CIDs name content, so a cached entry never goes stale; only
    CIDs not seen before are fetched, and the dict is updated in place. With `count_budget_mb` it also counts the
    properties with at least one record of each class for archives the cache has no count for."""
    index = gh_json('api', f'repos/{ATLAS}/contents/index.json', '-H', 'Accept: application/vnd.github.raw')
    prs = gh_json('pr', 'list', '-R', ATLAS, '--state', 'open', '--limit', '100', '--search', 'Publish in:title',
                  '--json', 'number,createdAt,files,headRefOid,isDraft,reviewDecision,statusCheckRollup,title')
    for p in prs:
        path = next((f['path'] for f in p['files'] if re.match(r'^counties/[A-Z]{2}/[^/]+\.json$', f['path'])), None)
        p['county_file'] = gh_json('api', f'repos/{ATLAS}/contents/{path}?ref={p["headRefOid"]}',
                                   '-H', 'Accept: application/vnd.github.raw') if path else None
    merged = gh_json('pr', 'list', '-R', ATLAS, '--state', 'merged', '--limit', '60', '--search', 'Publish in:title',
                     '--json', 'number,files,mergedAt')
    groups = [{'source': 'atlas-main', 'state': c['state'], 'county': c['county'], 'group': g, 'tables': v['tables']}
              for c in index['counties'] for g, v in c['groups'].items()]
    # Merged but not yet published: county files on main whose groups the index does not have (yet).
    indexed = {(c['state'], c['county'], g): v['tables'] for c in index['counties'] for g, v in c['groups'].items()}
    tree = gh_json('api', f'repos/{ATLAS}/git/trees/main?recursive=1')
    for path in sorted(t['path'] for t in tree['tree'] if re.match(r'^counties/[A-Z]{2}/[^/]+\.json$', t['path'])):
        c = gh_json('api', f'repos/{ATLAS}/contents/{path}', '-H', 'Accept: application/vnd.github.raw')
        for g, v in c['groups'].items():
            if indexed.get((c['state'], c['county'], g)) != v['tables']:
                groups.append({'source': 'merged', 'state': c['state'], 'county': c['county'], 'group': g,
                               'tables': v['tables'], 'fips': c.get('fips')})
    for p in prs:
        c = p['county_file']
        if c:
            groups += [{'source': f'pr-{p["number"]}', 'state': c['state'], 'county': c['county'], 'group': g,
                        'tables': v['tables']} for g, v in c['groups'].items()]
    todo = sorted({g['tables'] for g in groups} - set(cache))
    with ThreadPoolExecutor(max_workers=4) as pool:  # four at a time, as the gateway tolerates
        for cid, rows in zip(todo, pool.map(manifest_rows, todo)):
            if rows is not None:
                cache[cid] = rows
    print(f'manifests: {len(groups)} groups, {len(todo)} fetched, {len(groups) - len(todo)} cached')
    if count_budget_mb is not None:
        if property_counts.available():
            count_properties(groups, cache, count_budget_mb)
        else:
            print('property counts: duckdb is not installed, unknown counts stay unknown')
    for g in groups:
        rows = cache.get(g['tables'])
        g['table_rows'] = rows
        g['properties_rows'] = None if rows is None else rows.get('properties')
        g['properties_with'] = cache.get(PROPERTIES + g['tables'])
    missing = [g for g in groups if g['table_rows'] is None]
    if missing:  # a partial build would silently drop counties: fail the run instead
        raise RuntimeError(f'{len(missing)} manifests unreachable, e.g. {missing[0]["tables"]}')
    return {'index': index, 'prs': prs, 'merged': merged, 'groups': groups}


# ---------------------------------------------------------------- building

def read_csv(name):
    with open(os.path.join(HERE, name)) as f:
        return list(csv.DictReader(f))


def reference():
    with open(os.path.join(HERE, 'held.json')) as f:
        held = json.load(f)
    return {
        'origins': {f'{r["state"]}/{r["county"]}': r['origin'] for r in read_csv('origins.csv')},
        'held_classes': [{'page': f'{r["state"]}/{r["county"]}', 'data_group': r['data_group'], 'class': r['class'],
                          'rows_mined': int(r['rows_mined'])} for r in read_csv('held-classes.csv')],
        'parcels': {f'{r["state"]}/{r["county"]}': r for r in read_csv('parcel-counts.csv')},
        'fips': {f'{r["state"]}/{r["county"]}': r['fips'] for r in read_csv('county-fips.csv')},
        'held': held,
    }


def validate_check(pr):
    return next((x for x in pr.get('statusCheckRollup') or [] if x.get('name') == 'validate'), None)


def validate_of(pr):
    v = validate_check(pr)
    return ((v.get('conclusion') or v.get('status') or '') if v else '').upper()


def since(event, timestamp):
    """'<event> <yyyy-mm-dd hh:mm> UTC; ' to start a next step with, or '' without a time. The county-coverage report
    reads this prefix back (regexp in its county_waits dataset) to say how long a county has waited at its stage."""
    t = (timestamp or '')[:16].replace('T', ' ')
    return f'{event} {t} UTC; ' if re.match(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$', t) else ''


def build(raw, local, ref):
    pages = lambda c: f'{c["state"]}/{c["county"]}'
    MERGED_SRC = 10 ** 9  # merged and waiting to publish: newer than main and than any PR
    main, pr_groups, pending, by_page = {}, {}, {}, {}
    for g in raw['groups']:
        page = pages(g)
        if g['source'] == 'atlas-main':
            main.setdefault(page, {})[g['group']] = g['properties_rows']
            src = 0
        elif g['source'] == 'merged':
            pending.setdefault(page, {})[g['group']] = g['properties_rows']
            src = MERGED_SRC
        else:
            pr_groups.setdefault(page, []).append((int(g['source'][3:]), g['group'], g['properties_rows']))
            src = int(g['source'][3:])
        if g['properties_rows'] is not None:
            by_page.setdefault(page, {}).setdefault(g['group'], []).append((src, g))

    prs, fips = {}, dict(ref['fips'])
    for p in raw['prs']:
        c = p.get('county_file')
        if not c:
            continue
        page = pages(c)
        if c.get('fips'):
            fips[page] = c['fips']  # Atlas's own code wins
        if page not in prs or p['number'] > prs[page]['number']:
            prs[page] = p
    merged, merged_at = {}, {}
    for p in raw['merged']:
        for f in p['files']:
            m = re.match(r'counties/([A-Z]{2})/([^/]+)\.json$', f['path'])
            if m and f'{m.group(1)}/{m.group(2)}' not in merged:
                merged[f'{m.group(1)}/{m.group(2)}'] = p['number']
                merged_at[f'{m.group(1)}/{m.group(2)}'] = p.get('mergedAt') or ''
    for c in raw['index']['counties']:
        if c.get('fips'):
            fips.setdefault(pages(c), c['fips'])
    for g in raw['groups']:
        if g.get('fips'):
            fips[pages(g)] = g['fips']

    # Funnel per county (build.py)
    lc = local.get('counties', {})
    funnel = {}
    for page in sorted(set(main) | set(pr_groups) | set(pending) | set(lc)):
        mg, rp, mp = main.get(page), lc.get(page, {}), pending.get(page)
        pg = sorted(pr_groups.get(page, []), key=lambda x: -x[0])
        published = passed = mined = None
        mining = False  # mined is an Oracle run's validated-so-far count, not a finished conversion
        # Properties are the county data group's property table only. Other groups (e.g. property_improvement)
        # carry permit stubs without parcel, tax or owner data, so they never count as property coverage.
        groups_present = set(mg or {}) | set(mp or {}) | {g for _, g, _ in pg}
        # A county whose own data group is converted locally (the export says so: mined_group 'county') is a normal
        # county even while Atlas holds only its permits.
        local_county = rp.get('mined') is not None and rp.get('mined_group') == 'county'
        permits_only = bool(groups_present) and 'county' not in groups_present and not local_county
        if mg:
            published = mg.get('county')
            passed = published
        open_pr = None
        if pg:
            n = pg[0][0]  # the newest PR
            p = next(x for x in raw['prs'] if x['number'] == n)
            v = next((rows for num, g, rows in pg if num == n and g == 'county'), None)
            open_pr = (n, 'county', v, validate_of(p))
        merged_rows = None
        if mp:
            merged_rows = mp.get('county')
        if open_pr and not mg and open_pr[3] == 'SUCCESS':
            passed = open_pr[2]
        if mp and not mg and not open_pr:
            passed = merged_rows  # merging requires a green validate
        if permits_only:
            mined = passed = published = None
        elif rp.get('mined') is not None:
            mined = rp['mined']
        elif mg:
            mined = published
        elif open_pr:
            mined = open_pr[2]
        elif mp:
            mined = merged_rows
        elif (rp.get('in_progress') or {}).get('validated'):
            # An Oracle run still mining: parcels validated so far (ready.json is written only after validation),
            # shown until the County group is packed and the finished count replaces it.
            mined, mining = rp['in_progress']['validated'], True
        in_mcp = published  # in the Atlas index; the MCP serves it after its next sync
        stage = ('Permits only' if permits_only
                 else 'In Atlas index' if in_mcp else 'Published, not in MCP' if mg and 'county' in mg
                 else 'Merged, publishing to Atlas' if mp and not open_pr
                 else 'PR open, validate passed' if passed
                 else 'PR open, validate failed' if open_pr and open_pr[3] == 'FAILURE'
                 else 'PR open, validate running' if open_pr
                 # No 'Held' stage: redistribution is allowed (decided 2026-11-14), so a county waiting on a
                 # consent or licence note shows the stage its data is really at. held.json keeps the notes.
                 else 'Mining (in progress)' if mining
                 else 'Converting' if rp.get('convert_in_progress')
                 else 'Converted, no PR' if mined else 'Not started / unknown')
        funnel[page] = {'mined': mined, 'passed': passed, 'published': published, 'in_mcp': in_mcp, 'stage': stage,
                        'permits_only': permits_only, 'in_progress': rp.get('in_progress') if mining else None}

    # Class rows (coverage_csvs.py): newest source per group, open PR beats main
    classes, groups_of, records = [], {}, {}
    for page, gs in by_page.items():
        fr = funnel.get(page)
        if not fr:
            continue
        groups_of[page] = ', '.join(lexicon_label(g) for g in sorted(gs))
        for grp, cands in gs.items():
            src, g = max(cands, key=lambda x: x[0])
            on_main = src == 0
            for t, n in g['table_rows'].items():
                if RELATIONS(t) or n is None:
                    continue
                live = n if on_main else 0  # rows in the Atlas index
                classes.append({'state': page[:2], 'county': page[3:], 'data_group': lexicon_label(grp),
                                'class': lexicon_label(t), 'rows_mined': n, 'rows_in_mcp': live})
                rec = records.setdefault(page, [0, 0]); rec[0] += n; rec[1] += live
    # Counties not in Atlas: class rows from the exported inputs, else from the reviewed reference file.
    exported = {c['page'] for c in local.get('classes', [])}
    for c in local.get('classes', []) + [c for c in ref.get('held_classes', []) if c['page'] not in exported]:
        page = c['page']
        if page in by_page or page not in funnel:
            continue
        classes.append({'state': page[:2], 'county': page[3:], 'data_group': lexicon_label(c['data_group']),
                        'class': lexicon_label(c['class']), 'rows_mined': c['rows_mined'], 'rows_in_mcp': 0})
        groups_of.setdefault(page, lexicon_label(c['data_group']))
        rec = records.setdefault(page, [0, 0]); rec[0] += c['rows_mined']

    # Mortgage index harvests (the machines' exported "mortgages"): one Mortgage / Loan row per county, whatever else is
    # known about it, since the harvest runs apart from the County data group. rows_mined is the loans harvested;
    # rows_in_mcp stays 0 until they are loaded.
    for page, m in sorted((local.get('mortgages') or {}).items()):
        if m.get('records'):
            classes.append({'state': page[:2], 'county': page[3:], 'data_group': 'Mortgage', 'class': 'Loan',
                            'rows_mined': m['records'], 'rows_in_mcp': 0})

    # Properties with at least one record of a class, as "<class>: properties" rows beside the row counts (rows_mined
    # and rows_in_mcp then hold properties). Mined comes from the county's own finished conversion when the export
    # has one, else from its newest archive; in the index from the archive on Atlas main. Unknown stays blank.
    for page in funnel:
        with_records = {}
        for grp, cands in by_page.get(page, {}).items():
            newest = max(cands, key=lambda x: x[0])[1]
            on_main = next((g for src, g in cands if src == 0), None)
            for cls in property_counts.EDGES:
                has = lambda g: bool(g and g['table_rows'].get(cls))
                if has(newest) or has(on_main):
                    known = lambda g: (g.get('properties_with') or {}).get(cls) if has(g) else 0
                    with_records[(grp, cls)] = [known(newest), known(on_main)]
        for cls, n in (lc.get(page, {}).get('properties_with') or {}).items():
            with_records.setdefault(('county', cls), [None, 0])[0] = n
        for (grp, cls), (mined, live) in sorted(with_records.items()):
            classes.append({'state': page[:2], 'county': page[3:], 'data_group': lexicon_label(grp),
                            'class': f'{lexicon_label(cls)}: properties', 'rows_mined': mined, 'rows_in_mcp': live})

    counties = []
    for page, fr in funnel.items():
        if not fr['mined'] and not fr['permits_only']:
            continue
        p, stage, passed = prs.get(page), fr['stage'], fr['passed']
        if fr['permits_only']:  # listed, but out of every property total
            fr = dict(fr, mined=0, passed=0)
            passed = 0
        elif not p and not fr['published'] and (page in merged or page in pending):
            stage, passed = 'Merged, publishing to Atlas', fr['passed'] or fr['mined']
        parcels = ref['parcels'].get(page, {})
        counties.append({
            'state': page[:2], 'county': page[3:], 'official_parcels': parcels.get('official_parcels', ''),
            'mined': fr['mined'], 'passed_validation': passed, 'in_atlas': fr['published'], 'in_mcp': fr['in_mcp'],
            'stage': stage, 'atlas_pr': p['number'] if p else merged.get(page, ''), 'parcels_source': parcels.get('source', '')[:300],
            'origin': lc.get(page, {}).get('origin') or ref.get('origins', {}).get(page, 'Internal re-mine (GIS)'),
            'records_mined': records.get(page, [''])[0], 'records_in_mcp': records.get(page, ['', ''])[1],
            'data_groups': groups_of.get(page, ''), 'fips': fips.get(page, '')})

    jobs = []
    for c in counties:
        page = f'{c["state"]}/{c["county"]}'
        p = prs.get(page)
        if c['stage'] == 'Permits only' or (c['in_atlas'] and not p):
            continue
        if not p and (page in merged or page in pending) and not c['in_atlas']:
            jobs.append({'job': f'#{merged[page]}' if page in merged else 'merged', 'kind': 'Merged, publishing', 'state': c['state'],
                         'county': c['county'], 'origin': c['origin'], 'properties': c['mined'],
                         'records': c['records_mined'],
                         'next_step': since('Merged', merged_at.get(page))
                         + 'Atlas publish copying the archive, then MCP sync'})
            continue
        if c['stage'] == 'Mining (in progress)' and not p:
            ip = funnel[page].get('in_progress') or {}
            seed = ip.get('seed_rows')
            jobs.append({'job': ip.get('job') or 'mining', 'kind': 'Mining', 'state': c['state'], 'county': c['county'],
                         'origin': c['origin'], 'properties': c['mined'], 'records': c['records_mined'],
                         'next_step': f'Mining: {c["mined"]:,} of {seed:,} parcels validated, then pack and upload'
                         if seed else 'Mining, then pack and upload'})
            continue
        if p:
            v, check = validate_of(p), validate_check(p) or {}
            if v == 'SUCCESS':
                kind = 'Merge validated PRs'
                nxt = since('Validated', check.get('completedAt')) + (
                    'Merge (approved)' if p.get('reviewDecision') == 'APPROVED' else 'Needs a code-owner approval')
            elif v == 'FAILURE':
                kind = 'Fix failed validation'
                nxt = since('Validate failed', check.get('completedAt')) + 'Rebuild the archive and re-run validate'
            else:
                kind = 'Finish validation'
                nxt = since('Validate started', check.get('startedAt') or p.get('createdAt')) + 'Validate running'
            job = f'#{p["number"]}'
        else:
            kind, nxt, job = 'Mined, not on Atlas', ref['held'].get(page, 'No PR yet'), 'No PR'
        jobs.append({'job': job, 'kind': kind, 'state': c['state'], 'county': c['county'], 'origin': c['origin'],
                     'properties': c['mined'], 'records': c['records_mined'], 'next_step': nxt})

    counties.sort(key=lambda c: (c['state'], c['county']))
    return {'counties': counties, 'classes': classes, 'jobs': jobs}


def write(tables, out):
    os.makedirs(out, exist_ok=True)
    fields = {'counties': COUNTY_FIELDS,
              'classes': ['state', 'county', 'data_group', 'class', 'rows_mined', 'rows_in_mcp'],
              'jobs': ['job', 'kind', 'state', 'county', 'origin', 'properties', 'records', 'next_step']}
    for name, rows in tables.items():
        with open(os.path.join(out, f'{name}.csv'), 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=fields[name], lineterminator='\n')
            w.writeheader()
            w.writerows({k: ('' if v is None else v) for k, v in r.items()} for r in rows)
        print(name, len(rows))


if __name__ == '__main__':
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    a.add_argument('--inputs', required=True, nargs='+', help='local-inputs files from export_local_inputs.py, or '
                   'directories of them (one per mining machine); several are merged by merge_inputs.py')
    a.add_argument('--out', required=True, help='directory for counties.csv, classes.csv, jobs.csv')
    a.add_argument('--raw', help='write the fetched sources here as JSON (for debugging and tests)')
    a.add_argument('--cache', help='manifest cache (CID -> table rows) to read and update; seeded from the inputs')
    a.add_argument('--count-properties', type=int, metavar='MB', help='count the properties with at least one sale, '
                   'tax or permit record for archives the inputs and the cache have no count for, downloading at most '
                   'this many megabytes of edge tables (needs duckdb)')
    args = a.parse_args()
    local = merge_inputs.read(args.inputs)
    print(merge_inputs.summary(local))
    cache = dict(local.get('manifests', {}))
    cache.update({PROPERTIES + cid: counts for cid, counts in local.get('property_counts', {}).items()})
    if args.cache and os.path.exists(args.cache):
        with open(args.cache) as f:
            cache.update(json.load(f))
    try:
        raw = fetch(cache, args.count_properties)
    finally:
        if args.cache:
            with open(args.cache, 'w') as f:
                json.dump(cache, f)
    if args.raw:
        with open(args.raw, 'w') as f:
            json.dump(raw, f)
    write(build(raw, local, reference()), args.out)
