# Compare permits per prepared city zip with property_improvement files per converted output.
import collections, json, os, sys, zipfile
P = os.path.expanduser("~/bexar-data/converted/_work/city-permits/prepared")
O = os.path.expanduser("~/bexar-data/converted/city-permits/props")
st = collections.Counter(); ex = []
for f in sorted(os.listdir(P)):
    with zipfile.ZipFile(os.path.join(P, f)) as z:
        recs = json.loads(z.read("captures/permits.json"))
    recs = recs if isinstance(recs, list) else recs.get("permits", recs)
    with zipfile.ZipFile(os.path.join(O, f)) as z:
        outs = [json.loads(z.read(n)) for n in z.namelist() if "/property_improvement_" in n]
    st["in"] += len(recs); st["out"] += len(outs)
    if len(recs) != len(outs):
        nums = collections.Counter(str(r.get("fields", {}).get("Project") or r.get("fields", {}).get("Record Number") or r.get("permit_number")) for r in recs)
        st["zips_diff"] += 1
        for r in recs:
            st["src:" + r.get("source", "?")] += 0
        on = {o.get("permit_number") for o in outs}
        for r in recs:
            fl = r.get("fields", {})
            n = fl.get("Project") or fl.get("Record Number") or fl.get("Record No") or fl.get("PERMIT_NUMBER")
            if n not in on:
                st[f"missing:{r.get('source')}:{fl.get('Project Type', '')[:40]}"] += 1
        dup = sum(c - 1 for c in nums.values() if c > 1)
        st["dup_numbers_in_zip"] += dup
        if len(ex) < 3: ex.append((f, len(recs), len(outs)))
print(json.dumps(dict(st.most_common()), indent=1)); print(ex)
