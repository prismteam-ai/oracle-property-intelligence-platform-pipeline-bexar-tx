"""Merge Balcones Heights monthly permit reports (issued permits with address) and building
inspection logs (permit # with address) by permit number, keep building-related permit types,
link each permit to exactly one BCAD property and write staged/balcones_heights_permits.jsonl."""
import json, sys, os, re, collections
sys.path.insert(0, os.path.dirname(__file__))
from linker import Index

ROOT, OUT = sys.argv[1], sys.argv[2]
ix = Index(["78201", "78228", "78213"])
NON_BUILDING = re.compile(r"contractor|registration|special event|vendor|exhibitor|garage sale|yard sale|alarm permit|"
                          r"massage|animal|rprip|rental|peddler|rogiers|pavilion|zoning verification|board of|"
                          r"right of way|sign-banner|banner|food|liquor|solicit", re.I)

monthly = [json.loads(l) for l in open(f"{ROOT}/parsed_monthly.jsonl")]
insp = [json.loads(l) for l in open(f"{ROOT}/parsed_inspections.jsonl")]
fees = [json.loads(l) for l in open(f"{ROOT}/parsed_fees.jsonl")]
fee_by = collections.defaultdict(list)
for f in fees:
    fee_by[f["permit_no"]].append(f)
m_by = collections.defaultdict(list)
for m in monthly:
    m_by[m["permit_no"]].append(m)
i_by = collections.defaultdict(list)
for r in insp:
    i_by[r["permit_no"]].append(r)


def ptype(pno):
    for m in m_by.get(pno, []):
        if m["permit_type"]:
            return m["permit_type"]
    for f in fee_by.get(pno, []):
        if f.get("permit_type"):
            return f["permit_type"]
    return None


out, stats = [], collections.Counter()
for pno in sorted(set(m_by) | set(i_by), key=int):
    t = ptype(pno)
    if t and NON_BUILDING.search(t):
        stats["non_building_type"] += 1
        continue
    cands = []  # (source_kind, row, pid, how, key)
    for m in m_by.get(pno, []):
        pid, how, key = ix.link(m["address_text"])
        cands.append(("monthly_permit_report", m, pid, how, key))
    for r in i_by.get(pno, []):
        pid, how, key = ix.link(r["address_text"])
        cands.append(("inspection_log", r, pid, how, key))
    pids = {c[2] for c in cands if c[2]}
    if len(pids) != 1:
        stats["conflict" if len(pids) > 1 else (cands[0][3] if cands else "no_rows")] += 1
        continue
    pid = next(iter(pids))
    good = [c for c in cands if c[2] == pid]
    kind, first = good[0][0], good[0][1]
    mrow = next((c[1] for c in good if c[0] == "monthly_permit_report"), None) or (m_by.get(pno) or [None])[0]
    frow = next((f for f in fee_by.get(pno, []) if f.get("permit_date")), None)
    issue = (mrow or {}).get("permit_date") or (frow or {}).get("permit_date")
    out.append(dict(
        source="balcones_heights_council_packets",
        request_identifier=f"BH-{pno}",
        source_http_request={"method": "GET", "url": first["packet_url"]},
        source_document={"url": first["packet_url"], "embedded_file": first["embedded"], "page": first["page"],
                         "raw_file": first["packet_file"], "table": kind},
        permit_number=pno,
        permit_type=t,
        permit_issue_date=issue,
        valuation=(mrow or {}).get("valuation") or (frow or {}).get("valuation"),
        applicant_or_project_name=(mrow or {}).get("name"),
        address_as_printed=first["address_text"],
        address_key=good[0][4],
        bcad_property_id=pid,
        link_method="unique_exact_normalized_address_in_city_zips",
        situs_address=ix.addr.get(pid),
        first_permit_property=pid not in ix.permitted,
        evidence=[dict(table=c[0], packet_url=c[1]["packet_url"], embedded_file=c[1]["embedded"], page=c[1]["page"],
                       date=c[1].get("inspection_date") or c[1].get("permit_date"),
                       inspection_type=c[1].get("inspection_type"), row_text=c[1]["row_text"]) for c in good],
    ))
    stats["linked"] += 1

with open(OUT, "w") as f:
    for o in out:
        f.write(json.dumps(o) + "\n")
fp = {o["bcad_property_id"] for o in out if o["first_permit_property"]}
print(dict(stats), "linked permits", len(out), "properties", len({o['bcad_property_id'] for o in out}),
      "first-permit properties", len(fp))
yrs = collections.Counter((o["permit_issue_date"] or o["evidence"][0]["date"] or "")[-4:] for o in out)
print(sorted(yrs.items()))
