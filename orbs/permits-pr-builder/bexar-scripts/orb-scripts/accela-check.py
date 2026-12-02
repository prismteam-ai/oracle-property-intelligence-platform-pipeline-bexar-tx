import json, os, re, zipfile, collections
H = os.path.expanduser("~")
pubnums = collections.Counter()
suffix = {}
for l in open(f"{H}/bexar-data/converted/_work/publish/published-pi/rebuilt/index.jsonl"):
    for n in json.loads(l)["permit_numbers"]:
        n = str(n); pubnums["all"] += 1
        if "-" in n: suffix[n.split("-", 1)[1].strip()] = n
print("published permit numbers", pubnums["all"], "with '-'", len(suffix), "examples", list(suffix.items())[:3])
D = f"{H}/bexar-data/converted/sa-permits/props"
hit, tot, ex = 0, 0, []
for f in os.listdir(D):
    with zipfile.ZipFile(os.path.join(D, f)) as z:
        for n in z.namelist():
            if re.search(r"/property_improvement_\d+\.json$", n):
                num = str(json.loads(z.read(n)).get("permit_number")); tot += 1
                if num in suffix:
                    hit += 1
                    if len(ex) < 5: ex.append((num, suffix[num]))
print("new SA permits", tot, "whose A/P # is the suffix of a published number", hit, ex)
