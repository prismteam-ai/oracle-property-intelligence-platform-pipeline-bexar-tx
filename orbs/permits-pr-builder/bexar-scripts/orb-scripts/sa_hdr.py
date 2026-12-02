import importlib.machinery, importlib.util, sys, glob, os
T='/home/user/code/oracle-bexar-convert/bexar-convert/tracks/sa-permits/'
sys.path.insert(0,T+'lib')
spec=importlib.util.spec_from_loader('sab', importlib.machinery.SourceFileLoader('sab', T+'build'))
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
f=sorted(glob.glob('/home/user/bexar-data/sa-permits/raw/export/*.xlsx'))[-1]
rows=list(m.xlsx_rows(f)); print(rows[0]); [print(r) for r in rows[1:4]]
