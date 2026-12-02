"""TDHCA MHWeb 'Download Installation Records' (Form T) for one county, one calendar-year window per file.
usage: python3 -I mh_install.py <out_dir> <county> <year> [<year>...]  (GET-only session flow: count -> wait -> prepare -> complete -> zip; receipts per step)"""
import sys,os,re,json,time,hashlib,datetime,urllib.request,http.cookiejar,urllib.parse
out,county,years=sys.argv[1],sys.argv[2],sys.argv[3:]
os.makedirs(out,exist_ok=True); B='https://mhweb.tdhca.state.tx.us/mhweb/'
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
for y in years:
    fz=os.path.join(out,f'mh-install-{county.lower()}-{y}.zip')
    if os.path.exists(fz+'.receipt.json'): continue
    cj=http.cookiejar.CookieJar(); op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    steps=[]
    def get(u):
        s=time.time(); r=op.open(urllib.request.Request(u,headers={'User-Agent':UA}),timeout=180); b=r.read()
        steps.append({'method':'GET','url':u,'http_status':r.status,'bytes':len(b),'elapsed_s':round(time.time()-s,2),'at':now()}); time.sleep(3); return b
    ty='11' if y=='2026' else '12'
    q=urllib.parse.urlencode({'p_frmonth':'1','p_fryear':y,'p_tomonth':ty,'p_toyear':y,'p_county_name':county,'p_new_used':'','p_seller_name':'','p_retailer_lic_nbr':'','p_install_date':'','p_deposit_date':'','p_process_date':'','p_inspected_date':'','p_pass_fail':''})
    c=get(B+'installer_download_count.jsp?status=ACTORCAN&'+q+'&p_installer_lic_nbr=&submit=Submit').decode('latin-1')
    if re.search(r'captcha|Just a moment',c,re.I): print('challenge',y); sys.exit(3)
    m=re.search(r'([\d,]+) records were found',c); n=int(m.group(1).replace(',','')) if m else None
    get(B+'installer_download_wait.jsp?'+q)
    p=get(B+'installer_download_prepare.jsp?').decode('latin-1')
    z=re.search(r'installer_download_complete\.jsp\?itemNameZip=([A-Za-z0-9_]+\.zip)',p)
    if not z: print('no zip link',y,n); continue
    get(B+'installer_download_complete.jsp?itemNameZip='+z.group(1))
    zu='https://mhweb.tdhca.state.tx.us/mhwebout/'+z.group(1); s=time.time()
    b=op.open(urllib.request.Request(zu,headers={'User-Agent':UA}),timeout=300).read()
    open(fz,'wb').write(b)
    json.dump({'source_http_request':{'method':'GET','url':zu},'session_steps':steps,'reported_count':n,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'elapsed_s':round(time.time()-s,2),'captured_at':now(),
               'note':'zip name is generated per session; reproduce by replaying session_steps in one cookie session'},open(fz+'.receipt.json','w'),indent=1)
    print(y,n,len(b)); sys.stdout.flush(); time.sleep(3)
