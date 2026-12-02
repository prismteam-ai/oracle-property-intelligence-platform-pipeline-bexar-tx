"""Send every county's reference records to Persist: county, county_profile and county_market_scope.

  python3 county-coverage/persist_feed.py [--references missing|all|none] [--post] [--out <dir>]

What it sends, all in the Elephant lexicon Model publishes (county-coverage/persist/elephant-lexicon.extract.json):
county, county_profile and county_market_scope ('opendoor') for every U.S. county in
reference/us-county-population.csv, from that file, parcel-counts.csv and reference/opendoor-schedule.csv. A record's
as_of comes from county-coverage/persist/county-reference-pins.json, keyed by a digest of its own values, so an
unchanged county never gets a new vertex. A changed county has no pin: the run stops before sending anything, and
`persist_feed.py repin --as-of <date>` pins it (the CI test asks for that in the PR that changes the file).

It sends no county_pipeline_snapshot: Persist holds only figures it can count from its own records, and the mining
stages (mined, validated, merged) are copies of the pipeline's numbers. The snapshots an earlier version loaded
(2026-11-17) stay in Persist, unused; nothing reads them.

Every vertex uses Persist's contentHash identity, so sending the same record twice adds nothing. Before anything is
sent, every row is checked against the lexicon extract and against the names Persist reserves for its metric
projection (county-coverage/persist/metric-projection-reserved.json); then the rows go to POST /persist/ingest-async in
GraphSON batches under 4 MB, each county with its own records so every edge travels with both ends. Without --post
nothing is sent (a dry run; --out writes the bodies). PRISM_URL and PRISM_API_KEY come from the environment.
"""
import argparse, csv, hashlib, json, os, random, re, sys, time
import urllib.error, urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from opendoor_sql import STATES  # noqa: E402

PERSIST_DIR = os.path.join(HERE, 'persist')
LEXICON = os.path.join(PERSIST_DIR, 'elephant-lexicon.extract.json')
RESERVED = os.path.join(PERSIST_DIR, 'metric-projection-reserved.json')
PINS = os.path.join(PERSIST_DIR, 'county-reference-pins.json')
POPULATION = os.path.join(HERE, 'reference', 'us-county-population.csv')
PARCELS = os.path.join(HERE, 'parcel-counts.csv')
SCHEDULE = os.path.join(HERE, 'reference', 'opendoor-schedule.csv')

MAX_BODY_BYTES = 4_000_000  # Persist's API Lambda takes a 6 MB invoke and the proxy escapes the body: stay under 4 MB
# County reference records. The texts are those of the first load (2026-11-17); {at} names the repository revision
# the values were read at, or the date they were pinned for a later pin without a revision.
POPULATION_AS_OF = '2025-07-01'
POPULATION_SOURCE = ('U.S. Census Bureau, Population Division, County Population Totals Vintage 2025 '
                     '(co-est2025-alldata.csv, POPESTIMATE2025, SUMLEV 050), via meet-backfill-progress-report '
                     'county-coverage/reference/us-county-population.csv {at}')
PARCEL_SOURCE = '{source} (meet-backfill-progress-report county-coverage/parcel-counts.csv {at})'
SCOPE_SOURCE = ('Opendoor County Delivery Schedule - Counties, Active Operations = Yes, matched on state and Census '
                'county name (meet-backfill-progress-report county-coverage/reference/opendoor-schedule.csv {at})')
# Reviewed overrides of parcel_count_source (2026-11-17); the count and its year stay as parcel-counts.csv gives them.
PARCEL_SOURCE_OVERRIDES = {
    '17161': ('Rock Island County Assessment Office 2021 Annual Report (figure via search snippet; unverified). '
              'Cross-check: Assessor EAV Report by Tax District, tax year 2022, 63,732 assessed parcels over 18 townships'),
}
REFERENCE_KINDS = ('county_profile', 'county_market_scope')


class FeedError(Exception):
    pass


# ---------------------------------------------------------------- county reference records

def parcel_count_as_of(source):
    """The year the official count refers to, as its source states it, as January 1 of that year; None if not stated."""
    m = re.search(r'\b(20\d\d) (County Profiles|Annual Report)', source) or re.search(r'"Number of parcels"" (20\d\d)', source)
    return f'{m.group(1)}-01-01' if m else None


def _read(path, **kw):
    with open(path, newline='', **kw) as f:
        return list(csv.DictReader(f))


def reference_values(population=POPULATION, parcels=PARCELS, schedule=SCHEDULE):
    """Per FIPS, the county_profile and county_market_scope values without as_of, sources holding '{at}'."""
    par = {(r['state'], r['county']): r for r in _read(parcels)}
    sched = {(STATES.get(r['State']), r['County'].strip().lower()): r for r in _read(schedule, encoding='utf-8-sig')}
    out = {}
    for p in _read(population):
        f = p['fips']
        profile = {'county_identifier': f, 'population': int(p['population']), 'population_as_of': POPULATION_AS_OF,
                   'population_source': POPULATION_SOURCE}
        q = par.get((p['state'], p['county']))
        if q and q['official_parcels'].strip():
            profile['official_parcel_count'] = int(q['official_parcels'])
            year = parcel_count_as_of(q['source'])
            if year:
                profile['parcel_count_as_of'] = year
            profile['parcel_count_source'] = PARCEL_SOURCE_OVERRIDES.get(f) or PARCEL_SOURCE.format(source=q['source'], at='{at}')
        s = sched.get((p['state'], p['name'].strip().lower()))
        scope = {'county_identifier': f, 'scope_name': 'opendoor', 'in_scope': bool(s and s['Active Operations'] == 'Yes'),
                 'scope_source': SCOPE_SOURCE}
        out[f] = {'county_profile': profile, 'county_market_scope': scope}
    return out


def value_digest(values):
    return hashlib.sha256(json.dumps(values, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def _at(pin):
    return f"@{pin['revision']}" if pin.get('revision') else f"as pinned {pin['as_of']}"


def _finish(values, pin):
    """The record's values with its pin's as_of, and '{at}' in its sources resolved; parcel source cut to 1024."""
    row = {k: (v.replace('{at}', _at(pin)) if isinstance(v, str) else v) for k, v in values.items()}
    if 'parcel_count_source' in row:
        row['parcel_count_source'] = row['parcel_count_source'][:1024]
    row['as_of'] = pin['as_of']
    return row


def load_pins(path=PINS):
    with open(path) as f:
        pins = json.load(f)
    by = {}
    for kind in REFERENCE_KINDS:
        for group in pins[kind]:
            for fips, digest in group['digests'].items():
                by[(kind, fips, digest)] = {'as_of': group['as_of'], 'revision': group.get('revision')}
    return by


def unpinned(values=None, pins=None):
    """Every (kind, fips) whose current values have no pin: what a reference-file change left to pin."""
    values = values if values is not None else reference_values()
    pins = pins if pins is not None else load_pins()
    return sorted((kind, f) for f, recs in values.items() for kind in REFERENCE_KINDS
                  if (kind, f, value_digest(recs[kind])) not in pins)


def reference_rows(values=None, pins=None):
    """county, county_profile and county_market_scope rows for every county, each with its pinned as_of."""
    values = values if values is not None else reference_values()
    pins = pins if pins is not None else load_pins()
    missing = unpinned(values, pins)
    if missing:
        raise FeedError(f'{len(missing)} county reference records have no pin, e.g. {missing[:3]}: run '
                        '`python3 county-coverage/persist_feed.py repin --as-of <UTC date of the change>` and commit '
                        'county-coverage/persist/county-reference-pins.json')
    out = []
    for f in sorted(values):
        out.append({'~id': f'county:{f}', '~label': 'county', 'county_identifier': f})
        for kind in REFERENCE_KINDS:
            pin = pins[(kind, f, value_digest(values[f][kind]))]
            row = _finish(values[f][kind], pin)
            key = f"{f}:opendoor:{row['as_of']}" if kind == 'county_market_scope' else f"{f}:{row['as_of']}"
            out.append({'~id': f'{kind}:{key}', '~label': kind, **row})
    return out


def repin(as_of, revision=None, path=PINS):
    """Pins every unpinned record at as_of (and revision, when given). Existing pins stay, so unchanged counties keep
    their vertex; a county whose values changed gets a new record dated as_of."""
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', as_of):
        raise FeedError(f'--as-of must be a date like 2026-11-17, not {as_of}')
    values = reference_values()
    with open(path) as f:
        pins = json.load(f)
    added = 0
    for kind, f in unpinned(values, load_pins(path)):
        groups = pins[kind]
        group = next((g for g in groups if g['as_of'] == as_of and g.get('revision') == revision), None)
        if group is None:
            group = {'as_of': as_of, **({'revision': revision} if revision else {}), 'digests': {}}
            groups.append(group)
        group['digests'][f] = value_digest(values[f][kind])
        group['digests'] = dict(sorted(group['digests'].items()))
        added += 1
    with open(path, 'w') as fh:
        json.dump(pins, fh, indent=1, sort_keys=False)
        fh.write('\n')
    return added


# ---------------------------------------------------------------- checks

def load_lexicon(path=LEXICON):
    with open(path) as f:
        return json.load(f)


def load_reserved(path=RESERVED):
    with open(path) as f:
        return json.load(f)


EDGE_FOR = {'county_profile': 'county_has_county_profile', 'county_market_scope': 'county_has_county_market_scope'}


def _date_time(v):
    return isinstance(v, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z', v) is not None


def _date(v):
    if not (isinstance(v, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', v)):
        return False
    try:
        datetime.strptime(v, '%Y-%m-%d')
        return True
    except ValueError:
        return False


def check_row(row, lexicon):
    """What Persist's lexicon validation would refuse in one vertex row."""
    rule = lexicon['vertices'].get(row['~label'])
    if rule is None:
        return [f"{row['~id']}: {row['~label']} is not a vertex in the lexicon extract"]
    errors = []
    for k, v in row.items():
        if k.startswith('~'):
            continue
        p = rule['properties'].get(k)
        if p is None:
            errors.append(f'{k}: not declared')
            continue
        t = p.get('type')
        if t == 'integer' and not (isinstance(v, int) and not isinstance(v, bool)):
            errors.append(f'{k}: not an integer')
        elif t == 'string' and not isinstance(v, str):
            errors.append(f'{k}: not a string')
        elif t == 'boolean' and not isinstance(v, bool):
            errors.append(f'{k}: not a boolean')
        if isinstance(v, (int, float)) and not isinstance(v, bool) and 'minimum' in p and v < p['minimum']:
            errors.append(f"{k}: below {p['minimum']}")
        if isinstance(v, str):
            if 'minLength' in p and len(v) < p['minLength']:
                errors.append(f'{k}: shorter than {p["minLength"]}')
            if 'maxLength' in p and len(v) > p['maxLength']:
                errors.append(f'{k}: longer than {p["maxLength"]}')
            if 'pattern' in p and not re.search(p['pattern'], v):
                errors.append(f"{k}: does not match {p['pattern']}")
            if p.get('format') == 'date-time' and not _date_time(v):
                errors.append(f'{k}: not a UTC date-time')
            if p.get('format') == 'date' and not _date(v):
                errors.append(f'{k}: not a date')
        if 'enum' in p and v not in p['enum']:
            errors.append(f'{k}: {v!r} not in enum')
    for k in rule.get('required', []):
        if k not in row:
            errors.append(f'{k}: required')
    return [f"{row['~id']}: {e}" for e in errors]


def reserved_names(row, reserved):
    """Labels and property keys Persist keeps for its metric projection (ingest answers 400 for them)."""
    label = row['~label']
    is_edge = '~from' in row
    errors = []
    if (label in reserved['edgeLabels'] or label.endswith(reserved['edgeLabelSuffix'])) if is_edge \
            else label in reserved['vertexLabels']:
        errors.append(f'label {label} is reserved by Persist')
    errors += [f'property {k} is reserved by Persist' for k in row if not k.startswith('~') and k in reserved['propertyKeys']]
    return [f"{row['~id']}: {e}" for e in errors]


def lexicon_reserved(lexicon, reserved):
    """Reserved names the lexicon extract itself declares: every row using one would be refused."""
    out = [f'{t}: reserved vertex label' for t in lexicon['vertices'] if t in reserved['vertexLabels']]
    out += [f'{t}: reserved edge label' for t in lexicon['edges']
            if t in reserved['edgeLabels'] or t.endswith(reserved['edgeLabelSuffix'])]
    out += [f'{t}.{k}: reserved property' for t, r in lexicon['vertices'].items() for k in r['properties']
            if k in reserved['propertyKeys']]
    return out


# ---------------------------------------------------------------- GraphSON batches

def graphson_value(v):
    if isinstance(v, bool) or isinstance(v, str):
        return v
    if isinstance(v, int) and abs(v) <= 2 ** 53 - 1:
        return {'@type': 'g:Int64', '@value': v}
    if isinstance(v, float) and v == v and v not in (float('inf'), float('-inf')) and not v.is_integer():
        return {'@type': 'g:Double', '@value': v}
    raise FeedError(f'unsupported value {v!r}')


class GraphBatch:
    """GraphSON v3 with local Int64 ids; Persist replaces them with contentHash ids. Same shape as the Atlas county
    loader's GraphBatch (transform-atlas-county-configuration src/ingest.ts)."""

    def __init__(self):
        self.vertices, self.edges, self.ids, self.next = [], [], {}, 1

    def _id(self):
        i = self.next
        self.next += 1
        return {'@type': 'g:Int64', '@value': i}

    def add_vertex(self, row):
        if row['~id'] in self.ids:
            return
        vid = self._id()
        props = {}
        for k in sorted(row):
            if k.startswith('~') or row[k] is None:
                continue
            props[k] = [{'@type': 'g:VertexProperty', '@value': {'id': self._id(), 'label': k, 'value': graphson_value(row[k])}}]
        self.ids[row['~id']] = (vid['@value'], row['~label'])
        self.vertices.append({'@type': 'g:Vertex', '@value': {'id': vid, 'label': row['~label'], 'properties': props}})

    def add_edge(self, label, from_id, to_id):
        (fo, fl), (to, tl) = self.ids[from_id], self.ids[to_id]
        self.edges.append({'@type': 'g:Edge', '@value': {
            'id': self._id(), 'label': label, 'outV': {'@type': 'g:Int64', '@value': fo}, 'outVLabel': fl,
            'inV': {'@type': 'g:Int64', '@value': to}, 'inVLabel': tl}})

    def body(self):
        return json.dumps({'@type': 'tinker:graph', '@value': {'vertices': self.vertices, 'edges': self.edges}},
                          separators=(',', ':'), ensure_ascii=False)


def county_groups(rows):
    """Rows grouped by county: the county vertex first, then its records (and the edges built from them)."""
    groups = {}
    for r in rows:
        groups.setdefault(r['county_identifier'], []).append(r)
    for f in sorted(groups):
        own = [r for r in groups[f] if r['~label'] != 'county']
        yield f, [{'~id': f'county:{f}', '~label': 'county', 'county_identifier': f}] + own


def build_batch(groups):
    b = GraphBatch()
    for _, rows in groups:
        county, records = rows[0], rows[1:]
        b.add_vertex(county)
        for r in records:
            b.add_vertex(r)
            b.add_edge(EDGE_FOR[r['~label']], county['~id'], r['~id'])
    return b.body()


def batches(rows, max_bytes=MAX_BODY_BYTES):
    """GraphSON bodies, whole counties per body, each under max_bytes. A body is built only when the counties' own
    sizes (scaled by how much a full body adds: longer local ids) say it may be full, then checked exactly."""
    out, current, alone, ratio = [], [], 0, 1.0
    for g in county_groups(rows):
        size = len(build_batch([g]).encode())
        if size > max_bytes:
            raise FeedError(f'county {g[0]}: its records alone are over {max_bytes} bytes')
        if current and (alone + size) * ratio > max_bytes * 0.98:
            actual = len(build_batch(current + [g]).encode())
            ratio = max(ratio, actual / (alone + size))
            if actual > max_bytes:
                out.append(build_batch(current))
                current, alone = [], 0
        current.append(g)
        alone += size
    if current:
        out.append(build_batch(current))
    for b in out:
        if len(b.encode()) > max_bytes:  # cannot happen: every body was measured before it grew past the cap
            raise FeedError(f'a body of {len(b.encode())} bytes is over {max_bytes}')
    return out


def check_all(rows, lexicon=None, reserved=None):
    """Every lexicon and reserved-name problem in the rows and in the extract; empty means safe to send."""
    lexicon = lexicon or load_lexicon()
    reserved = reserved or load_reserved()
    errors = lexicon_reserved(lexicon, reserved)
    ids = set()
    for r in rows:
        errors += check_row(r, lexicon) + reserved_names(r, reserved)
        if r['~label'] != 'county':
            if r['~id'] in ids:
                errors.append(f"{r['~id']}: duplicate id")
            ids.add(r['~id'])
            edge = EDGE_FOR.get(r['~label'])
            if edge not in lexicon['edges']:
                errors.append(f"{r['~id']}: edge {edge} is not in the lexicon extract")
            errors += reserved_names({'~id': f"{edge}:{r['~id']}", '~label': edge, '~from': '', '~to': ''}, reserved)
    return errors


# ---------------------------------------------------------------- Persist

def _request(url, key, body=None, timeout=60):
    req = urllib.request.Request(url, data=body.encode() if body is not None else None,
                                 method='POST' if body is not None else 'GET',
                                 headers={'content-type': 'application/json', 'x-api-key': key})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.read().decode(), resp.headers


def gremlin(base, key, query, opener=_request):
    status, text, _ = opener(f'{base}/persist/gremlin', key, json.dumps({'gremlin': query}))
    data = json.loads(text)
    if status != 200 or not data.get('ok'):
        raise FeedError(f'/persist/gremlin answered {status}: {text[:500]}')
    return data['data']['results']


def _date_of(v):
    """as_of as Persist returns it (epoch ms for a date) or as sent, as YYYY-MM-DD."""
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v / 1000, timezone.utc).strftime('%Y-%m-%d')
    return str(v)[:10]


def held_references(base, key, opener=_request):
    """(kind, fips, as_of) of every county_profile and opendoor county_market_scope Persist holds."""
    held = set()
    for kind, extra in (('county_profile', ''), ('county_market_scope', ".has('scope_name','opendoor')")):
        q = f"g.V().hasLabel('{kind}'){extra}.project('f','a').by(values('county_identifier')).by(values('as_of'))"
        held |= {(kind, r['f'], _date_of(r['a'])) for r in gremlin(base, key, q, opener)}
    return held


MAX_ATTEMPTS = 8


def post(base, key, body, opener=_request, sleep=time.sleep, log=print):
    """POST one body to /persist/ingest-async until 202, retrying network errors, 429 and 5xx with capped, jittered
    backoff (and Retry-After). Resending is safe: contentHash ids make a duplicate load add nothing."""
    url = f'{base}/persist/ingest-async'
    for attempt in range(1, MAX_ATTEMPTS + 1):
        status, text, retry_after = 0, '', None
        try:
            status, text, headers = opener(url, key, body)
            retry_after = headers.get('retry-after') if headers else None
        except urllib.error.HTTPError as e:
            status, text = e.code, e.read().decode(errors='replace')
            retry_after = e.headers.get('retry-after') if e.headers else None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            text = str(e)
        if status == 202:
            data = json.loads(text).get('data') or {}
            if not isinstance(data.get('requestId'), str):
                raise FeedError(f'ingest-async answered 202 without data.requestId: {text[:500]}')
            return data['requestId']
        if not (status == 0 or status == 429 or status >= 500) or attempt == MAX_ATTEMPTS:
            raise FeedError(f"ingest-async answered {status or 'no response'}: {text[:2000]}")
        wait = min(60.0, 2.0 ** attempt) * (0.5 + random.random() / 2)
        try:
            wait = max(wait, float(retry_after or 0))
        except ValueError:
            pass
        log(f"ingest-async {status or 'unreachable'}; retry {attempt}/{MAX_ATTEMPTS - 1} in {wait:.0f}s")
        sleep(wait)


# ---------------------------------------------------------------- CLI

def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = a.add_subparsers(dest='command')
    r = sub.add_parser('repin', help='pin county reference records whose values changed')
    r.add_argument('--as-of', required=True, help='UTC date of the reference-file change')
    r.add_argument('--revision', help='the commit the values can be read at, when already known')
    a.add_argument('--references', choices=['missing', 'all', 'none'], default='missing',
                   help='county reference records: those Persist lacks (default; reads Persist), all, or none')
    a.add_argument('--post', action='store_true', help='send to PRISM_URL/persist/ingest-async (else a dry run)')
    a.add_argument('--pause', type=float, default=1.0, help='seconds between posts')
    a.add_argument('--out', help='write each body and summary.json here')
    args = a.parse_args(argv)

    if args.command == 'repin':
        print(f'pinned {repin(args.as_of, args.revision)} records')
        return 0

    base = os.environ.get('PRISM_URL', '').rstrip('/')
    key = os.environ.get('PRISM_API_KEY', '')
    if (args.post or args.references == 'missing') and not (base and key):
        raise FeedError('PRISM_URL and PRISM_API_KEY are required to read or post to Persist')

    rows = []
    references = 0
    if args.references != 'none':
        refs = reference_rows()
        if args.references == 'missing':
            held = held_references(base, key)
            refs = [x for x in refs if x['~label'] == 'county'
                    or (x['~label'], x['county_identifier'], x['as_of']) not in held]
            wanted = {x['county_identifier'] for x in refs if x['~label'] != 'county'}
            refs = [x for x in refs if x['~label'] != 'county' or x['county_identifier'] in wanted]
        references = sum(1 for x in refs if x['~label'] != 'county')
        rows += refs

    errors = check_all(rows)
    if errors:
        raise FeedError(f'{len(errors)} problems, nothing sent:\n' + '\n'.join(errors[:50]))
    bodies = batches(rows) if any(r['~label'] != 'county' for r in rows) else []
    summary = {'reference_records': references, 'counties': len({r['county_identifier'] for r in rows}),
               'batches': len(bodies), 'bytes': [len(b.encode()) for b in bodies],
               'sha256': [hashlib.sha256(b.encode()).hexdigest() for b in bodies], 'posted': [], 'dry_run': not args.post}
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        for i, b in enumerate(bodies):
            with open(os.path.join(args.out, f'batch-{i:05d}.json'), 'w') as f:
                f.write(b)
    if args.post:
        for i, b in enumerate(bodies):
            if i:
                time.sleep(args.pause)
            summary['posted'].append(post(base, key, b))
            print(f"batch {i + 1}/{len(bodies)} queued: {summary['posted'][-1]}")
    if args.out:
        with open(os.path.join(args.out, 'summary.json'), 'w') as f:
            json.dump(summary, f, indent=1)
    print(json.dumps({k: v for k, v in summary.items() if k != 'sha256'}))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except FeedError as e:
        print(f'::error::{e}' if os.environ.get('GITHUB_ACTIONS') else f'error: {e}', file=sys.stderr)
        sys.exit(1)
