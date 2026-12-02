"""Export the county-coverage inputs that only exist on the mining machine, and optionally push them.

The hourly workflow (.github/workflows/county-coverage.yml) builds the county-coverage CSVs from public sources
(Atlas on GitHub, CountyTables manifests through the public Filebase gateway) plus one file per mining machine
(county-coverage/local-inputs/<machine-id>.json on the inputs branch, merged by merge_inputs.py). It carries what
the county repair job records locally and nowhere else:

  counties.<ST/county>   mined properties of a finished full conversion of the county data group (convert-full.json
                         ok: true, stages.transform.properties), whether a full conversion is still running, the
                         repair job's status, who mined it (origin), and properties_with: how many of those
                         properties have at least one sale, tax or permit record, and finished_at: when that
                         conversion finished (the merge keeps the most recently finished one across machines)
  property_counts        the same "properties with at least one record" counts for every converted archive here
                         (full and sample), keyed by its CountyTables manifest CID, so the build knows them for an
                         archive once Atlas publishes it without downloading its Parquet files
  manifests              CountyTables manifest rows already fetched here (CID -> table rows), which seed the
                         build's cache so a slow public gateway cannot fail it
  classes                lexicon class rows of counties that are not in Atlas at all (not yet in a PR),
                         from the reviewed coverage dashboard
  mortgages              per county page, the mortgage (deed of trust) index records an Oracle runtime has
                         harvested: {records, windows_ready, windows_failed, reached, job, updated_at}, summed from
                         the count-checked window markers under artifacts/mortgage-index and artifacts/mortgage-window
  machine                id (COVERAGE_MACHINE_ID, else the short host name as a slug), host name, git user and
                         gh login of the machine that exported it

Machines that mine with the Oracle runtime (team kit skills/use-oracle/runtime, Restate) instead of the repair job
set ORACLE_DATA_DIRS (colon-separated; ORACLE_DATA_DIR for one) to its data directories. A county's run counts as
finished, and reports mined exactly like a finished full conversion, once its latest run manifest
(runs/<county>/<jobId>/manifest.json) passed every gate and its County group is packed (CAR and tables export in
publish/<county>/<jobId>/county/). Until then the county reports in_progress {validated, dead, seed_rows, job,
updated_at}, counted from the ready.json and dead.json files and the seed CSV, with convert_in_progress, and no
mined. Trial jobs (pilot-, smoke-, sample-, test-, dev-, or a seed other than seeds/<county>.csv) never count. The
county's state comes from ../docs/<county>-sources.yaml (its FIPS, else its state), else from county-fips.csv when
only one state has that county slug.

A county is mined only once its conversion has finished and passed: a conversion that is still hashing, stopped or
failed reports no count (convert_in_progress says whether one is running). Two Florida re-mines live beside an
earlier submission of the same county (pasco-fl-statewide, lake-fl-county); the re-mine wins once it has a passing
full conversion. The property counts need DuckDB (pip install duckdb); without it they are left out and the page
shows no count for them, never the row count.

  python3 county-coverage/export_local_inputs.py              # write county-coverage/local-inputs.json
  python3 county-coverage/export_local_inputs.py --push       # ...and commit it to local-inputs/<machine-id>.json
                                                              #    on the county-coverage-inputs branch

--push uses the GitHub CLI (gh) and only touches this machine's file on the county-coverage-inputs branch, which
nothing deploys from, so machines never overwrite each other. Nothing in the county repair job calls it: each mining
machine runs it on a schedule (hourly and at login) through the job county-coverage/install-autopush.sh installs,
which pushes only when the export changed. Run it by hand to publish a fresh conversion before the next hour.

Property counts are slow to compute, so the export reuses the counts of its previous output (by CID). When there is
no previous output on this machine, --push first seeds it from this machine's file on the inputs branch (or, before
this machine has one, the legacy single local-inputs.json) so a fresh clone does not drop counts it cannot redo.
"""
import argparse, base64, csv, io, json, os, re, socket, subprocess, sys
from datetime import datetime, timezone

import property_counts as property_counter

HOME = os.path.expanduser('~')
REPAIR = os.environ.get('COUNTY_REPAIR_DIR', f'{HOME}/code/prismteam/county-repair-job/repair')
MANIFESTS = os.environ.get('FUNNEL_MANIFESTS', f'{HOME}/code/property-funnel/raw/manifests.json')
DASHBOARD = os.environ.get('COVERAGE_DASHBOARD', f'{HOME}/code/property-funnel/coverage/atlas-coverage-dashboard.html')
REPO = 'prismteam-ai/meet-backfill-progress-report'
BRANCH = 'county-coverage-inputs'
LEGACY_PATH = 'county-coverage/local-inputs.json'  # the single file every machine shared before per-machine files
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'local-inputs.json')

# Repair directories whose names do not end in -<state>.
SLUGS = {'rock-island-county-il': ('IL', 'rock-island'), 'chester-county-pa': ('PA', 'chester')}
# Re-mines kept beside an earlier submission of the same county: they win once fully converted.
REMINES = {'pasco-fl-statewide': ('FL', 'pasco'), 'lake-fl-county': ('FL', 'lake')}


def machine_id(env=os.environ, host=None):
    """A stable slug naming this machine's inputs file: COVERAGE_MACHINE_ID, else the short host name."""
    raw = env.get('COVERAGE_MACHINE_ID') or (host or socket.gethostname()).split('.')[0]
    slug = re.sub(r'[^a-z0-9]+', '-', raw.lower()).strip('-')
    if not slug:
        sys.exit('cannot derive a machine id: set COVERAGE_MACHINE_ID')
    return slug


def machine_path(machine):
    return f'county-coverage/local-inputs/{machine}.json'


def run(*cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() or None if r.returncode == 0 else None


def machine():
    """Who exported: the machine id, host name, git user and gh login (the last two when available)."""
    m = {'id': machine_id(), 'hostname': socket.gethostname(),
         'git_user': run('git', 'config', '--global', 'user.name'), 'gh_login': run('gh', 'api', 'user', '--jq', '.login')}
    return {k: v for k, v in m.items() if v}


def page_of(directory):
    if directory in SLUGS or directory in REMINES:
        return '/'.join((SLUGS.get(directory) or REMINES[directory]))
    m = re.match(r'(.+)-([a-z]{2})$', directory)
    return f'{m.group(2).upper()}/{m.group(1)}' if m else None


def read_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def conversion(path, name):
    """(convert-<name>.json, its tables directory or None, its manifest CID or None) of a repair directory."""
    result = read_json(f'{path}/convert-{name}.json') or {}
    tables = f'{path}/convert-{name}/tables'
    root = ((result.get('stages') or {}).get('tables') or {}).get('root')
    return result, tables if os.path.isdir(tables) else None, root


def mtime_iso(path):
    return datetime.fromtimestamp(os.path.getmtime(path), timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def full_conversion(path):
    """The full conversion as conversion(path, 'full') returns it, also for the two layouts that write no
    convert-full.json (both counted as finished only once their archive is packed):
      merged     convert-full/part-NN runs merged into merged/county.car: merged/merge.json (properties, every part
                 of convert-full/parts-plan.json) and merged/tables-export.json (Maricopa AZ)
      transform  one transform whose result is convert-full/transform.json, packed into a CAR in convert-full/ or
                 publish/ (tables from publish/tables-export.json or convert-full/tables) (Gwinnett GA, Collin TX)
    """
    full = conversion(path, 'full')
    if full[0]:
        return full
    merge = read_json(f'{path}/merged/merge.json') or {}
    plan = read_json(f'{path}/convert-full/parts-plan.json') or {}
    if merge.get('properties') is not None and os.path.exists(f'{path}/merged/county.car') and (
            not plan.get('parts') or len(merge.get('parts') or []) >= plan['parts']):
        export = read_json(f'{path}/merged/tables-export.json') or {}
        tables = f'{path}/merged/tables'
        return ({'ok': True, 'finished_at': mtime_iso(f'{path}/merged/merge.json'),
                 'stages': {'transform': {'properties': merge['properties'], 'county_group': merge.get('root')},
                            'tables': {'root': export.get('root')}}},
                tables if os.path.isdir(tables) else None, export.get('root'))
    transform = read_json(f'{path}/convert-full/transform.json') or {}
    cars = [f for d in ('convert-full', 'publish') if os.path.isdir(f'{path}/{d}')
            for f in os.listdir(f'{path}/{d}') if f.endswith('.car')]
    if transform.get('properties') is not None and (cars or os.path.exists(f'{path}/publish/publish-uploaded.json')):
        export = read_json(f'{path}/publish/tables-export.json') or {}
        tables = next((t for t in (export.get('output'), f'{path}/convert-full/tables') if t and os.path.isdir(t)), None)
        return ({'ok': True, 'finished_at': mtime_iso(f'{path}/convert-full/transform.json'),
                 'stages': {'transform': transform, 'tables': {'root': export.get('root')}}},
                tables, export.get('root'))
    return full


def repair_record(path, directory, count):
    """One repair directory's record. `count(tables_dir, root)` returns the properties-with counts, or None."""
    r = {'repair_dir': directory}
    job = read_json(f'{path}/job.json') or {}
    if job.get('status'):
        r['job_status'] = job['status']
    full, tables, root = full_conversion(path)
    transform = (full.get('stages') or {}).get('transform') or {}
    # Only the county data group's properties are county coverage: a permits-only conversion mines none.
    county_group = 'county_group' in transform or 'property_improvement_group' not in transform
    if full.get('ok') is True and county_group and transform.get('properties') is not None:
        r['mined'], r['mined_group'] = transform['properties'], 'county'
        r['finished_at'] = full.get('finished_at') or mtime_iso(f'{path}/convert-full.json')
        counts = count(tables, root) if tables else None
        if counts is not None:
            r['properties_with'] = counts
    started = os.path.isdir(f'{path}/convert-full') or os.path.exists(f'{path}/convert-full.lock')
    r['convert_in_progress'] = started and full.get('ok') is None
    return r


def repair_records(root, count=lambda tables, cid: None):
    counties, remines = {}, {}
    for d in (sorted(os.listdir(root)) if os.path.isdir(root) else []):
        p = os.path.join(root, d)
        page = page_of(d)
        if not os.path.isdir(p) or d == 'completion' or page is None:
            continue
        (remines if d in REMINES else counties)[page] = repair_record(p, d, count)
    for page, r in remines.items():
        earlier = counties.get(page)
        if earlier is None or 'mined' in r:
            if earlier:  # the repair job's status and Atlas PR belong to the earlier submission's page
                r = dict({k: earlier[k] for k in ('job_status',) if k in earlier}, **r)
            counties[page] = r
        elif r['convert_in_progress']:
            earlier['convert_in_progress'] = True
    return counties


# ---------------------------------------------------------------- Oracle runtime (Restate) data directories
#
# Machines that mine with the Oracle runtime (team kit skills/use-oracle/runtime) have no repair directory. Their
# DATA_DIR holds, per county slug (no state) and job id:
#   seeds/<county>.csv                                    header + one row per parcel
#   artifacts/appraisal/<county>/<jobId>/<parcel>/         ready.json once validated, dead.json when given up
#   runs/<county>/<jobId>/manifest.json                    npm run reconcile: completion gates and counts
#   groups/<county>/<jobId>/county/<parcel>.zip            the assembled County data group
#   publish/<county>/<jobId>/county/                       <county>-county.car, tables/, tables-export.json
# and ../docs/<county>-sources.yaml names the county's state and FIPS.

# Job ids of trial runs: never a county's full run, whatever seed they used.
SAMPLE_JOB = re.compile(r'^(pilot|smoke|sample|test|dev)([-_.]|$)', re.I)
# A job with no run manifest yet counts as the county's run only when it is named as a full run (full-<date>):
# without a manifest nothing says which seed it ran on, and a small check job (skipcheck-, fc-...) must never
# become the county's in-progress run.
FULL_JOB = re.compile(r'^full([-_.]|$)', re.I)
COUNTY_FIPS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'county-fips.csv')


def oracle_data_dirs(env=os.environ):
    """ORACLE_DATA_DIRS (colon-separated), else ORACLE_DATA_DIR: the Oracle runtime data directories to read."""
    raw = env.get('ORACLE_DATA_DIRS') or env.get('ORACLE_DATA_DIR') or ''
    return [os.path.abspath(os.path.expanduser(d)) for d in raw.split(':') if d.strip()]


def subdirs(path):
    try:
        return sorted(e.name for e in os.scandir(path) if e.is_dir())
    except OSError:
        return []


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def sources_yaml(data_dir, county):
    """(state, fips) from the top-level keys of ../docs/<county>-sources.yaml (or docs/ inside the data directory),
    read with a regex so the export needs no YAML library; (None, None) without the file."""
    for path in (os.path.join(os.path.dirname(data_dir), 'docs', f'{county}-sources.yaml'),
                 os.path.join(data_dir, 'docs', f'{county}-sources.yaml')):
        try:
            with open(path) as f:
                text = f.read()
        except OSError:
            continue
        key = lambda k: (re.search(rf'^{k}:[ \t]*["\']?([^"\'#\s]+)', text, re.M) or [None, None])[1]
        state, fips = key('state'), key('fips')
        return (state.upper() if state and re.fullmatch(r'[A-Za-z]{2}', state) else None,
                fips if fips and re.fullmatch(r'\d{5}', fips) else None)
    return None, None


def county_fips_rows(path=COUNTY_FIPS):
    try:
        with open(path) as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


def oracle_page(data_dir, county, fips_rows):
    """The county page (ST/county) of an Oracle county slug. The sources file's FIPS names the Atlas slug through
    county-fips.csv; else its state plus the slug; else county-fips.csv when exactly one state has that slug."""
    state, fips = sources_yaml(data_dir, county)
    if fips:
        hit = [r for r in fips_rows if r['fips'] == fips]
        if len(hit) == 1:
            return f'{hit[0]["state"]}/{hit[0]["county"]}'
    if state:
        return f'{state}/{county}'
    hit = [r for r in fips_rows if r['county'] == county]
    return f'{hit[0]["state"]}/{county}' if len(hit) == 1 else None


def parcel_files(job_dir):
    """(validated, dead, newest change as epoch seconds or None) of an appraisal job: parcel directories holding
    ready.json or dead.json. Counted from directory listings only (no file is opened)."""
    ready = dead = 0
    newest = None
    try:
        parcels = os.scandir(job_dir)
    except OSError:
        return 0, 0, None
    with parcels:
        for p in parcels:
            if not p.is_dir():
                continue
            try:
                names = {e.name for e in os.scandir(p.path)}
                mtime = p.stat().st_mtime
            except OSError:
                continue
            ready += 'ready.json' in names
            dead += 'ready.json' not in names and 'dead.json' in names
            newest = mtime if newest is None else max(newest, mtime)
    return ready, dead, newest


def csv_rows(path):
    """Data rows of a CSV (lines after the header), counted without parsing; None when the file is missing."""
    try:
        with open(path, 'rb') as f:
            lines, last = 0, b'\n'
            while chunk := f.read(1 << 20):
                lines += chunk.count(b'\n')
                last = chunk[-1:]
    except OSError:
        return None
    lines += last != b'\n'  # a last line without a newline
    return max(lines - 1, 0)


# Gates that may still be not_started when the County group is published: the permit pass is its own data group
# and runs after appraisal (reconcile reports permits_complete as not_started until it does).
OPTIONAL_GATES = {'permits_complete'}
# The appraisal completion gate reconcile writes for every run: every seed row is ready, dead or invalid. A manifest
# without it (for example only permit gates) never says the County group is complete.
REQUIRED_GATES = {'seed_complete'}


def manifest_passed(manifest):
    """The County completion gate passed and every other gate passed; only an optional gate (the permit pass) may
    be not_started."""
    gates = manifest.get('gates') or []
    passed = {g.get('name') for g in gates if g.get('status') == 'pass'}
    return REQUIRED_GATES <= passed and not manifest.get('failedGates') and all(
        g.get('status') == 'pass' or (g.get('name') in OPTIONAL_GATES and g.get('status') == 'not_started')
        for g in gates)


def seed_of(data_dir, county, manifest):
    """(path of the seed the job ran on, whether it is the county's own seeds/<county>.csv)."""
    own = os.path.join(data_dir, 'seeds', f'{county}.csv')
    seed = ((manifest or {}).get('seed') or {}).get('path')
    if not seed:
        return own, True  # unknown: the caller requires a full-<date> name (see seed_known)
    seed = seed if os.path.isabs(seed) else os.path.join(data_dir, seed)
    return seed, os.path.normpath(seed) == os.path.normpath(own)


def packed_group(data_dir, county, job):
    """The packed County data group of a job: {tables, root, rows, finished_at} once its CAR and its tables export
    are both in publish/<county>/<job>/county/, else None."""
    out = os.path.join(data_dir, 'publish', county, job, 'county')
    export_json = os.path.join(out, 'tables-export.json')
    try:
        car = any(n.endswith('.car') for n in os.listdir(out))
    except OSError:
        return None
    body = read_json(export_json) or {}
    if not car or not body.get('root'):
        return None
    tables = next((t for t in (body.get('output'), os.path.join(out, 'tables')) if t and os.path.isdir(t)), None)
    rows = {k: t.get('rows') for k, t in (body.get('tables') or {}).items() if isinstance(t, dict)}
    return {'tables': tables, 'root': body['root'], 'rows': rows, 'finished_at': mtime_iso(export_json)}


def group_properties(data_dir, county, job, packed, manifest):
    """Properties in the packed County group: the export's properties table, else the assembled parcel archives."""
    n = packed['rows'].get('properties')
    if n is not None:
        return n
    try:
        return sum(1 for e in os.scandir(os.path.join(data_dir, 'groups', county, job, 'county'))
                   if e.name.endswith('.zip'))
    except OSError:
        return ((manifest.get('groups') or {}).get('assembly') or {}).get('parcels')


def oracle_county(data_dir, county, count):
    """(record, {manifest CID: table rows}) of one Oracle county, or (None, rows) when it has no county run.

    The newest finished full job (the county's own seed, the latest run manifest passed, the County group packed)
    gives mined, finished_at and properties_with. A full job that has not finished (and is newer than the finished
    one) gives in_progress from file counts and convert_in_progress; it never gives mined. Trial jobs (pilot-,
    smoke-..., another seed, or no run manifest and not named full-...) only add their archives' property counts
    and manifest rows."""
    finished, running, manifests = [], [], {}
    jobs = sorted(set(subdirs(os.path.join(data_dir, 'artifacts', 'appraisal', county)))
                  | set(subdirs(os.path.join(data_dir, 'runs', county))))
    for job in jobs:
        manifest = read_json(os.path.join(data_dir, 'runs', county, job, 'manifest.json'))
        seed, own_seed = seed_of(data_dir, county, manifest)
        packed = packed_group(data_dir, county, job)
        if packed:
            if packed['rows']:
                manifests[packed['root']] = packed['rows']
            counts = count(packed['tables'], packed['root']) if packed['tables'] else None
        seed_known = bool(((manifest or {}).get('seed') or {}).get('path'))
        if SAMPLE_JOB.match(job) or not own_seed or (not seed_known and not FULL_JOB.match(job)):
            continue
        if packed and manifest and manifest_passed(manifest):
            mined = group_properties(data_dir, county, job, packed, manifest)
            if mined is not None:
                finished.append({'job': job, 'mined': mined, 'finished_at': packed['finished_at'], 'counts': counts})
                continue
        ready, dead, newest = parcel_files(os.path.join(data_dir, 'artifacts', 'appraisal', county, job))
        changed = [t for t in (newest, *(os.path.getmtime(p) for p in (
            os.path.join(data_dir, 'runs', county, job, 'manifest.json'),
            os.path.join(data_dir, 'artifacts', 'appraisal', county, job)) if os.path.exists(p))) if t is not None]
        running.append({'validated': ready, 'dead': dead, 'seed_rows': csv_rows(seed), 'job': job,
                        'updated_at': iso(max(changed)) if changed else None})
    if not finished and not running:
        return None, manifests
    r = {}
    done = max(finished, key=lambda f: (f['finished_at'], f['job'])) if finished else None
    if done:
        r.update({'oracle_job': f'{county}/{done["job"]}', 'mined': done['mined'], 'mined_group': 'county',
                  'finished_at': done['finished_at']})
        if done['counts'] is not None:
            r['properties_with'] = done['counts']
    later = [j for j in running if not done or (j['updated_at'] or '') > done['finished_at']]
    if later:  # the run with the most parcels done, then the most recently changed
        current = max(later, key=lambda j: (j['validated'] + j['dead'], j['updated_at'] or '', j['job']))
        r['in_progress'] = current
        r.setdefault('oracle_job', f'{county}/{current["job"]}')
    r['convert_in_progress'] = bool(later)
    return r, manifests


def oracle_records(data_dirs, count=lambda tables, cid: None, fips_rows=None):
    """({page: record}, {manifest CID: table rows}) of every county in the Oracle data directories. When two
    directories report one county, the newest finished run gives the count and the most recently changed in-progress
    run gives the progress (within one directory, oracle_county already picked the run with the most parcels done)."""
    fips_rows = county_fips_rows() if fips_rows is None else fips_rows
    counties, manifests = {}, {}
    for data_dir in data_dirs:
        for county in subdirs(os.path.join(data_dir, 'artifacts', 'appraisal')):
            r, rows = oracle_county(data_dir, county, count)
            manifests.update(rows)
            if r is None:
                continue
            page = oracle_page(data_dir, county, fips_rows)
            if page is None:
                print(f'{data_dir}: no state for Oracle county {county} (add docs/{county}-sources.yaml with '
                      f'state and fips); left out', file=sys.stderr)
                continue
            counties[page] = combine(counties.get(page), r)
    return counties, manifests


# Mortgage index harvests (team kit src/mortgage): one directory per county and job under each of these, each with
# windows/<from>-<to>.jsonl and a .ready.json marker whose rows match the portal's own count. Jobs that only add
# other document types (an "extra" job) and trial jobs are not the county's mortgage count.
MORTGAGE_ROOTS = ('mortgage-index', 'mortgage-window')
MORTGAGE_SKIP_JOB = re.compile(r'(^|[-_.])(pilot|smoke|sample|test|dev|check|extra)([-_.]|$)', re.I)


def mortgage_job(job_dir):
    """Totals of one mortgage harvest job: ready rows, ready and failed windows, the last ready day, the state."""
    windows = os.path.join(job_dir, 'windows')
    ready = failed = rows = 0
    reached = state = updated = None
    names = sorted(os.listdir(windows)) if os.path.isdir(windows) else []
    failed = sum(1 for n in names if n.endswith('.failed.json')
                 and not os.path.exists(os.path.join(windows, n[:-len('.failed.json')] + '.ready.json')))
    markers = []
    for name in names:
        span = re.fullmatch(r'(\d{8})-(\d{8})\.ready\.json', name)
        marker = read_json(os.path.join(windows, name)) if span else None
        if marker and isinstance(marker.get('rows'), int):
            markers.append((span.group(1), span.group(2), name, marker))
    # A harvest resumed with a later end date can leave a window that another ready window covers: count each day
    # once, keeping the widest window that starts first and dropping any window that overlaps one already kept.
    kept, last_to = [], ''
    for start, end, name, marker in sorted(markers, key=lambda m: (m[0], -int(m[1]))):
        if start <= last_to:
            continue
        kept.append((start, end, name, marker))
        last_to = end
    for start, end, name, marker in kept:
        path = os.path.join(windows, name)
        ready += 1
        rows += marker['rows']
        last = end
        if re.fullmatch(r'\d{8}', last) and (reached is None or last > reached):
            reached = last
        updated = max(updated or '', marker.get('readyAt') or '') or updated
        if state is None and marker['rows'] > 0:
            data = path[:-len('.ready.json')] + '.jsonl'
            try:
                with open(data, encoding='utf-8') as f:
                    state = (json.loads(f.readline()) or {}).get('state')
            except (OSError, ValueError):
                pass
    return {'records': rows, 'windows_ready': ready, 'windows_failed': failed,
            'reached': f'{reached[:4]}-{reached[4:6]}-{reached[6:]}' if reached else None,
            'updated_at': updated or None, 'state': state}


def oracle_mortgages(data_dirs, fips_rows=None):
    """Per county page, the mortgage index harvest with the most records on this machine's Oracle data dirs."""
    fips_rows = county_fips_rows() if fips_rows is None else fips_rows
    found = {}
    for data_dir in data_dirs:
        for root in MORTGAGE_ROOTS:
            base = os.path.join(data_dir, 'artifacts', root)
            for county in subdirs(base):
                for job in subdirs(os.path.join(base, county)):
                    if MORTGAGE_SKIP_JOB.search(job):
                        continue
                    totals = mortgage_job(os.path.join(base, county, job))
                    if not totals['windows_ready']:
                        continue
                    state = totals.pop('state')
                    page = f'{state}/{county}' if state else oracle_page(data_dir, county, fips_rows)
                    if not page:
                        print(f'mortgage harvest {county}/{job}: no state, left out', file=sys.stderr)
                        continue
                    totals['job'] = job
                    if page not in found or totals['records'] > found[page]['records']:
                        found[page] = totals
    return dict(sorted(found.items()))


def combine(a, b):
    """One machine's record of a county from two sources (repair job, Oracle data directories): the count of the
    newer finished conversion, the newer in-progress run, convert_in_progress when either converts."""
    if not a or not b:
        return a or b
    count = lambda r: (r.get('mined') is not None, r.get('finished_at') or '')
    first, second = sorted((a, b), key=count)
    out = dict(first)
    out.update({k: v for k, v in second.items() if v is not None})
    if second.get('mined') is not None:
        for k in ('properties_with',):
            if k not in second:
                out.pop(k, None)
    progress = [r['in_progress'] for r in (a, b) if r.get('in_progress')]
    if progress:
        out['in_progress'] = max(progress, key=lambda p: p.get('updated_at') or '')
    out['convert_in_progress'] = bool(a.get('convert_in_progress') or b.get('convert_in_progress'))
    # Keep a repair-job conversion visible on its own: the merge drops stale Oracle progress, never this.
    if any(r.get('repair_dir') and r.get('convert_in_progress') for r in (a, b)):
        out['repair_convert_in_progress'] = True
    return out


def property_counts(root, previous):
    """({manifest CID: counts} for every converted archive under `root`, the counter repair_record uses).
    Counts already in the last export are reused: a CID names its content."""
    counts = dict(previous)
    have = property_counter.available()

    def count(tables, cid):
        if cid and cid in counts:
            return counts[cid]
        if not have:
            return None
        found = property_counter.local(tables)
        if cid:
            counts[cid] = found
        return found
    for d in (sorted(os.listdir(root)) if os.path.isdir(root) else []):
        p = os.path.join(root, d)
        if os.path.isdir(p) and page_of(d):
            for name in ('full', 'sample'):
                result, tables, cid = full_conversion(p) if name == 'full' else conversion(p, name)
                if tables and cid and result.get('ok') is True:
                    count(tables, cid)
    return counts, count


def dashboard_blocks(path):
    with open(path) as f:
        html = f.read()
    block = lambda n: list(csv.DictReader(io.StringIO(re.search(rf'id="csv-{n}">\n(.*?)</script>', html, re.S).group(1))))
    return block('pagegroups'), block('classes')


def export():
    by_cid, count = property_counts(REPAIR, (read_json(OUT) or {}).get('property_counts', {}))
    if not property_counter.available():
        print('duckdb is not installed: property counts are left out (pip install duckdb)', file=sys.stderr)
    counties = repair_records(REPAIR, count)
    oracle_dirs = oracle_data_dirs()
    oracle, oracle_manifests = oracle_records(oracle_dirs, count)
    for page, r in oracle.items():
        counties[page] = combine(counties.get(page), r)
    if not os.path.isdir(REPAIR) and not oracle_dirs:
        print(f'no county repair directory at {REPAIR} and no ORACLE_DATA_DIRS: nothing mined to export',
              file=sys.stderr)
    # Origin and held-county class rows now live in origins.csv and held-classes.csv. The old coverage
    # dashboard, when present on this machine, still adds them; without it the export carries only what
    # the repair job records.
    groups, classes = dashboard_blocks(DASHBOARD) if os.path.exists(DASHBOARD) else ([], [])
    for g in groups:
        counties.setdefault(g['page'], {})
        if g.get('origin'):
            counties[g['page']]['origin'] = g['origin']
    manifests = {}
    seen = read_json(MANIFESTS) or {}
    for g in seen.get('groups', []):
        if g.get('table_rows'):
            manifests[g['tables']] = g['table_rows']
    manifests.update(oracle_manifests)
    return {
        'manifests': dict(sorted(manifests.items())),
        'property_counts': dict(sorted(by_cid.items())),
        'exported_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'counties': dict(sorted(counties.items())),
        'classes': [{'page': c['page'], 'data_group': c['group'], 'class': c['cls'], 'rows_mined': int(c['catalog'])}
                    for c in classes if c.get('catalog')],
        'mortgages': oracle_mortgages(oracle_dirs),
        'machine': machine(),
    }


def gh(*args, data=None):
    return subprocess.run(['gh', *args], input=data, capture_output=True, text=True, check=False)


def ensure_branch():
    """Create the inputs branch from main the first time."""
    if gh('api', f'repos/{REPO}/git/ref/heads/{BRANCH}').returncode == 0:
        return
    main = json.loads(gh('api', f'repos/{REPO}/git/ref/heads/main').stdout)['object']['sha']
    made = gh('api', '-X', 'POST', f'repos/{REPO}/git/refs', '-f', f'ref=refs/heads/{BRANCH}', '-f', f'sha={main}')
    if made.returncode != 0:
        sys.exit(f'could not create branch {BRANCH}: {made.stderr.strip()}')


def fetch(path):
    """(body, blob sha) of a file on the inputs branch, or (None, None)."""
    current = gh('api', f'repos/{REPO}/contents/{path}?ref={BRANCH}')
    if current.returncode != 0:
        return None, None
    meta = json.loads(current.stdout)
    content = meta.get('content') or ''
    if not content and meta.get('size'):  # over 1 MB the contents API leaves content out
        raw = gh('api', f'repos/{REPO}/contents/{path}?ref={BRANCH}', '-H', 'Accept: application/vnd.github.raw')
        return (json.loads(raw.stdout) if raw.returncode == 0 else None), meta['sha']
    return json.loads(base64.b64decode(content)), meta['sha']


def seed(machine):
    """Write this machine's last pushed export (else the legacy shared file) to OUT when OUT is missing, so its
    property counts are reused instead of recounted or dropped."""
    if (read_json(OUT) or {}).get('property_counts'):
        return
    for path in (machine_path(machine), LEGACY_PATH):
        body, _ = fetch(path)
        if body and body.get('property_counts'):
            with open(OUT, 'w') as f:
                f.write(json.dumps(body, indent=1) + '\n')
            print(f'seeded {len(body["property_counts"])} property counts from {path} on {BRANCH}')
            return


def push(body, retire_legacy=False):
    """Commit this machine's export to local-inputs/<machine-id>.json on the inputs branch when it changed."""
    ensure_branch()
    path = machine_path(body['machine']['id'])
    old, sha = fetch(path)
    same = lambda a, b: {k: v for k, v in a.items() if k != 'exported_at'} == {k: v for k, v in b.items() if k != 'exported_at'}
    if old is not None and same(old, body):
        print(f'local inputs unchanged; nothing pushed to {path}')
    else:
        payload = {'message': f'County coverage local inputs from {body["machine"]["id"]}, {body["exported_at"]}',
                   'branch': BRANCH, 'content': base64.b64encode((json.dumps(body, indent=1) + '\n').encode()).decode()}
        if sha:
            payload['sha'] = sha
        put = gh('api', '-X', 'PUT', f'repos/{REPO}/contents/{path}', '--input', '-', data=json.dumps(payload))
        if put.returncode != 0:
            sys.exit(f'push failed: {put.stderr.strip()}')
        print(f'pushed {path} to {BRANCH}')
    if retire_legacy:
        _, legacy = fetch(LEGACY_PATH)
        if legacy:
            gone = gh('api', '-X', 'DELETE', f'repos/{REPO}/contents/{LEGACY_PATH}', '-f', f'branch={BRANCH}',
                      '-f', f'sha={legacy}', '-f', f'message=Retire the shared {LEGACY_PATH}: {path} replaces it')
            if gone.returncode != 0:
                sys.exit(f'could not delete {LEGACY_PATH}: {gone.stderr.strip()}')
            print(f'deleted the legacy {LEGACY_PATH} from {BRANCH}; {path} replaces it')


if __name__ == '__main__':
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    a.add_argument('--push', action='store_true', help=f'commit to local-inputs/<machine-id>.json on the {BRANCH} '
                   f'branch of {REPO}')
    a.add_argument('--retire-legacy', action='store_true', help=f'with --push: delete the shared {LEGACY_PATH} from '
                   f'{BRANCH} once this machine\'s own file is there (only the machine that used to push it)')
    args = a.parse_args()
    if args.push:
        seed(machine_id())
    body = export()
    with open(OUT, 'w') as f:
        f.write(json.dumps(body, indent=1) + '\n')
    print(f'{len(body["counties"])} counties ({sum(1 for c in body["counties"].values() if "mined" in c)} mined, '
          f'{sum(1 for c in body["counties"].values() if c.get("in_progress"))} Oracle runs in progress), '
          f'{len(body["classes"])} class rows, {len(body["manifests"])} manifests, '
          f'{len(body["property_counts"])} archives with property counts -> {OUT}')
    if args.push:
        push(body, args.retire_legacy)
