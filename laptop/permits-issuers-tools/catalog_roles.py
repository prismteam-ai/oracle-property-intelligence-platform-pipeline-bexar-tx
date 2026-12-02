import re, sys, json
path = sys.argv[1]; roles = json.load(open(sys.argv[2]))
lines = open(path).read().split('\n'); out = []; cur = None; i = 0
in_permits = False
for ln in lines:
    if re.match(r'^permits:', ln): in_permits = True
    elif re.match(r'^[a-z_]+:', ln): in_permits = False
    m = re.match(r'^      key: (\S+)$', ln) if in_permits else None
    if m: cur = m.group(1)
    if in_permits and cur in roles and re.match(r'^      (source_role|issuer_portal_minable|issuer_portal_minable_evidence):', ln):
        continue  # replace existing
    out.append(ln)
    if in_permits and cur in roles and re.match(r'^      status: ', ln):
        r = roles[cur]
        out.append(f'      source_role: {r[0]}')
        out.append(f'      issuer_portal_minable: {str(r[1]).lower()}')
        out.append(f'      issuer_portal_minable_evidence: "{r[2]}"')
open(path, 'w').write('\n'.join(out))
