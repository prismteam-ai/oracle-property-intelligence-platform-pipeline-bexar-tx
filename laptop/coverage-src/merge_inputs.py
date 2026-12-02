"""Merge the local inputs of every mining machine into the one local-inputs body the build reads.

Each machine that mines counties pushes its own export to county-coverage/local-inputs/<machine-id>.json on the
county-coverage-inputs branch (export_local_inputs.py --push). The hourly build fetches them all, plus the legacy
single county-coverage/local-inputs.json while it still exists, and merges them here:

  manifests, property_counts  unions keyed by manifest CID (a CID names its content, so machines cannot disagree;
                              a known count is never replaced by a missing one)
  counties                    one record per county page. The county's count (mined, mined_group, properties_with,
                              finished_at) comes from the machine whose full conversion finished most recently; a
                              machine without a count never blanks one another machine has. The other fields
                              (job_status, origin, repair_dir) come from that same machine when it has them, else
                              from the most recently exported file that does. convert_in_progress is true when any
                              machine is converting the county. in_progress (an Oracle runtime run that has not
                              finished: validated, dead, seed_rows, job, updated_at) comes from the machine whose
                              run changed most recently; it never touches the count, and one no newer than the
                              county's finished count is dropped (that run is over), with its convert_in_progress.
  mortgages                   per county, the mortgage index harvest with the most records on any machine
  classes                     class rows of counties not in Atlas, per county page from the most recently exported
                              file that has rows for it
  machines                    who exported what and when, for the log and for debugging

No file is dropped for age: a machine that stopped mining still holds the only record of what it converted.

  python3 county-coverage/merge_inputs.py inputs/ -o county-coverage/local-inputs.json
"""
import argparse, glob, json, os, sys

COUNT_FIELDS = ('mined', 'mined_group', 'properties_with', 'finished_at')
PROGRESS_FIELDS = ('in_progress',)


def load(paths):
    """[(name, body)] from files and directories (every *.json directly inside a directory), sorted by name."""
    files = []
    for p in paths:
        files += sorted(glob.glob(os.path.join(p, '*.json'))) if os.path.isdir(p) else [p]
    out = []
    for f in files:
        with open(f) as fh:
            body = json.load(fh)
        name = (body.get('machine') or {}).get('id') or os.path.splitext(os.path.basename(f))[0]
        out.append((name, body))
    return out


def merge(bodies):
    """One local-inputs body from [(name, body)]; a single body comes back with the same counts and classes."""
    bodies = sorted(bodies, key=lambda nb: (nb[1].get('exported_at') or '', nb[0]))  # oldest export first
    manifests, by_cid, classes_by_page, records, mortgages = {}, {}, {}, {}, {}
    for name, b in bodies:
        # Mortgage harvests: per county, the machine's harvest with the most records.
        for page, m in (b.get('mortgages') or {}).items():
            if page not in mortgages or (m.get('records') or 0) > (mortgages[page].get('records') or 0):
                mortgages[page] = m
        manifests.update(b.get('manifests') or {})
        for cid, counts in (b.get('property_counts') or {}).items():
            if counts is not None or cid not in by_cid:
                by_cid[cid] = counts
        rows = {}
        for c in b.get('classes') or []:
            rows.setdefault(c['page'], []).append(c)
        classes_by_page.update(rows)  # a newer export replaces a county's rows as a whole
        for page, r in (b.get('counties') or {}).items():
            records.setdefault(page, []).append(r)
    counties = {}
    for page, rs in records.items():
        merged = {}
        for r in rs:  # oldest export first: the newest export's descriptive fields win
            merged.update({k: v for k, v in r.items() if k not in COUNT_FIELDS + PROGRESS_FIELDS and v is not None})
        mined = [r for r in rs if r.get('mined') is not None]
        winner = None
        if mined:
            # max keeps the first of equal keys; reversed so a tie goes to the newer export
            winner = max(reversed(mined), key=lambda r: r.get('finished_at') or '')
            merged.update({k: v for k, v in winner.items() if k not in PROGRESS_FIELDS and v is not None})
            for k in COUNT_FIELDS:
                if k not in winner:
                    merged.pop(k, None)
        # An in-progress run older than the finished count it would describe is over (or superseded): dropped,
        # and its convert_in_progress with it. A newer one (a re-mine) is kept beside the count.
        stale = lambda r: bool(winner and r.get('in_progress')
                               and (r['in_progress'].get('updated_at') or '') <= (winner.get('finished_at') or ''))
        progress = [r['in_progress'] for r in rs if r.get('in_progress') and not stale(r)]
        if progress:
            merged['in_progress'] = max(reversed(progress), key=lambda p: p.get('updated_at') or '')
        # A stale Oracle run clears only its own flag: a repair conversion on the same machine still counts.
        merged['convert_in_progress'] = any(r.get('convert_in_progress')
                                            and (not stale(r) or r.get('repair_convert_in_progress')) for r in rs)
        merged.pop('repair_convert_in_progress', None)
        counties[page] = merged
    return {
        'manifests': dict(sorted(manifests.items())),
        'property_counts': dict(sorted(by_cid.items())),
        'exported_at': max((b.get('exported_at') or '' for _, b in bodies), default=''),
        'counties': dict(sorted(counties.items())),
        'classes': [c for rows in classes_by_page.values() for c in rows],
        'mortgages': dict(sorted(mortgages.items())),
        'machines': [dict({'file': name, 'exported_at': b.get('exported_at')}, **(b.get('machine') or {}))
                     for name, b in bodies],
    }


def summary(body):
    mined = [c['mined'] for c in body['counties'].values() if c.get('mined') is not None]
    lines = [f'  {m["file"]}: exported {m.get("exported_at")}' + (f' by {m["gh_login"]}' if m.get('gh_login') else '')
             for m in body.get('machines', [])]
    return '\n'.join([f'merged {len(body.get("machines", []))} input files: {len(body["counties"])} counties, '
                      f'{len(mined)} mined ({sum(mined):,} properties), {len(body["property_counts"])} archives '
                      f'with property counts, {len(body["manifests"])} manifests, {len(body["classes"])} class rows']
                     + lines)


def read(paths):
    bodies = load(paths)
    if not bodies:
        raise SystemExit(f'no local inputs found in {", ".join(paths)}')
    return merge(bodies)


if __name__ == '__main__':
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    a.add_argument('inputs', nargs='+', help='local-inputs files, or directories of them')
    a.add_argument('-o', '--out', help='write the merged body here')
    args = a.parse_args()
    body = read(args.inputs)
    print(summary(body))
    if args.out:
        with open(args.out, 'w') as f:
            f.write(json.dumps(body, indent=1) + '\n')
