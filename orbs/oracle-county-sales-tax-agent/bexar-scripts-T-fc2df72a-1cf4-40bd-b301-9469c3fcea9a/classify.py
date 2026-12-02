import duckdb
c=duckdb.connect('/tmp/bx/bx.duckdb')
c.sql(r"""create or replace table nosale_c as select *,
 case
  when regexp_matches(upper(legal),'PARK ?#|LABEL ?#|\bMHP\b|SPACE \d') or property_type='MobileHome' then 'mobile_home_or_park_space'
  when regexp_matches(upper(legal),'DUPLICATE TO PID|R\.?O\.?W\.?\b|RIGHT OF WAY|OPEN SPACE|DRAINAGE|COMMON AREA|GREENBELT|LANDSCAPE|EASEMENT|\bDETENTION\b|\bLOT 9\d\d\b') then 'common_area_row_easement'
  when regexp_matches(upper(legal),'(20(1[5-9]|2\d))[- ]*NEW|NEW (ACCT|ACCOUNT|PER PLAT)|PER PLAT') and try_cast(regexp_extract(legal,'(20[12]\d)[- ]*NEW',1) as int)>=2015 then 'new_plat_2015plus'
  when regexp_matches(upper(legal),'SPLIT|REMAINS|OUT OF PID|COMBINE') then 'split_or_combine_account'
  when regexp_matches(upper(legal),'NEW|PLAT') then 'new_or_plat_other'
  else 'plain_legal' end cls from nosale""")
print(c.sql("select cls,count(*) from nosale_c group by 1 order by 2 desc").fetchall())
print(c.sql("select cls,property_usage_type,count(*) from nosale_c group by all order by 1,3 desc").fetchall())
