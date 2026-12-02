# Dedupe Balcones Heights packet permits against #199 and count first-permit properties.
# usage: venv-pq/bin/python -I dedupe_bh.py <permits.csv> <pi.parquet> <addr.parquet> <out_dir>
import sys, re, json, duckdb
csv, pi, addr, out = sys.argv[1:5]
c = duckdb.connect()
c.sql(f"create view pi as select * from '{pi}'")
c.sql(f"create view addr as select * from '{addr}'")
c.sql(f"create table pk as select * from read_csv_auto('{csv}', all_varchar=true)")
# normalized "number street" key, e.g. "714 BERYL"
norm = r"regexp_replace(upper(trim({})), '\s+(DR|DRIVE|ST|STREET|RD|ROAD|AVE|AVENUE|LN|LANE|BLVD|CT|CIR|PL|WAY|PKWY|TRL)\.?(\s.*)?$', '')"
c.sql(f"""create table pk2 as select *, {norm.format('address')} k from pk""")
c.sql(f"""create table ak as select property_cid,
  {norm.format("split_part(unnormalized_address, ',', 1)")} k,
  unnormalized_address from addr where regexp_matches(unnormalized_address, 'TX 782(01|28|13|29)$')""")
pub = {r[0] for r in c.sql("select distinct permit_number from pi where source_http_request ilike '%cloudpermit%'").fetchall()}
c.sql("create table m as select pk2.*, ak.property_cid, ak.unnormalized_address from pk2 left join ak using (k)")
c.sql("create table prior as select property_cid, count(*) n from pi group by 1")
rows = c.sql("""select m.*, coalesce(prior.n,0) prior_permits from m left join prior using (property_cid)""").df()
rows["already_published"] = rows["permit_number"].isin(pub)
new = rows[~rows["already_published"]]
# #199 holds only properties with permits, so an address absent from it is a first-permit property
first = new[new["property_cid"].isna()]
rows.to_csv(f"{out}/bh_dedupe_all.csv", index=False)
first.to_csv(f"{out}/bh_first_permit.csv", index=False)
print(json.dumps({
  "packet_rows": len(rows), "distinct_permits": int(rows["permit_number"].nunique()),
  "already_in_199": int(rows["already_published"].sum()), "published_cloudpermit_total": len(pub),
  "new_permits": int(new["permit_number"].nunique()),
  "new_on_properties_with_prior_permits": int(new[new["prior_permits"] > 0]["permit_number"].nunique()),
  "first_permit_properties": int(first["k"].nunique()),
  "first_permit_permits": int(first["permit_number"].nunique())}, indent=1))
