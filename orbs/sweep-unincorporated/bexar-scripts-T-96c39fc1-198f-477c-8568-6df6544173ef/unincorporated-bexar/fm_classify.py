#!/usr/bin/env python3
"""Classify Bexar County Fire Marshal occupancy notes into building-work events.
argv: page json files... ; prints counts and writes /tmp/bx/fm_events.jsonl"""
import json, re, sys

POS = [
    ('certificate_of_occupancy', re.compile(r'\b(C\.?\s?of\s?O|C\.O\.|\bCO\b|certificate of occupancy)\b[^.]{0,40}\b(issued|given|signed|approved|granted)', re.I)),
    ('certificate_of_occupancy', re.compile(r'\b(issued|received|got)\b[^.]{0,20}\b(C\.?\s?of\s?O|certificate of occupancy)', re.I)),
    ('final_inspection', re.compile(r'\bfinal(ed)?\b[^.]{0,30}\binspect|\binspect\w*\b[^.]{0,20}\bfinal\b|\bpassed\b[^.]{0,20}\bfinal', re.I)),
    ('building_permit', re.compile(r'\b(BLD|building|bldg|construction|IFO|system|sprinkler|alarm|fire alarm|hood|tank|renovation|remodel|addition|finish[- ]out|tenant finish)\b[^.]{0,25}\bpermit', re.I)),
    ('building_permit', re.compile(r'\bpermit\b[^.]{0,20}\b(issued|renewed|extended|paid|approved)\b|\b(renewed|issued|extended)\b[^.]{0,15}\bpermit', re.I)),
    ('plan_review', re.compile(r'\bplan(s)?\s+(review|set|submitted|approved)|\bcode consultation\b', re.I)),
]
NEG = re.compile(r'\b(no|without( a)?|unpermitted|not permitted|without any)\s+(building\s+)?permit|\bunpermitted\b|\bno BPA\b', re.I)

def main():
    rows = []
    for p in sys.argv[1:]:
        for f in json.load(open(p))['features']:
            rows.append(f['attributes'])
    events = []
    counts = {}
    for a in rows:
        n = (a.get('OccupancyNotes') or '').strip()
        if not n:
            continue
        kinds = sorted({k for k, rx in POS if rx.search(n)})
        if not kinds:
            continue
        neg_only = bool(NEG.search(n)) and not any(k in kinds for k in ('certificate_of_occupancy', 'final_inspection'))
        key = 'neg_only' if neg_only and len(kinds) == 1 and kinds[0] == 'building_permit' and not re.search(r'issued|renewed|extended|paid', n, re.I) else '+'.join(kinds)
        counts[key] = counts.get(key, 0) + 1
        if key != 'neg_only':
            events.append({'ObjectID': a['ObjectID'], 'kinds': kinds, 'note': n})
    print(len(rows), 'rows;', sum(1 for a in rows if a.get('OccupancyNotes')), 'with notes')
    for k, v in sorted(counts.items(), key=lambda x: -x[1]):
        print(v, k)
    with open('/tmp/bx/fm_events.jsonl', 'w') as o:
        for e in events:
            o.write(json.dumps(e) + '\n')
    print(len(events), 'events')


if __name__ == '__main__':
    main()
