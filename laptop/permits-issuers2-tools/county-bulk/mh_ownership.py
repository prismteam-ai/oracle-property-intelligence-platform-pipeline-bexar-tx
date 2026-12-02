"""TDHCA MHWeb 'Download Ownership Records' (Statement of Ownership) for one county, half-year issue-date windows.
usage: python3 -I mh_ownership.py <out_dir> <county> <from_year> <to_year>
GET-only session flow per window: download_title_count -> download_title_wait (hidden fields parsed from count page)
-> download_title_prepare -> download_title_complete -> /mhwebout/<zip>. Every step is recorded in the receipt.
Resumable: skips windows whose receipt exists. Stops (exit 3, _STOPPED.json) on any HTTP error/refusal/challenge; no retry."""
import sys,os,re,json,time,hashlib,datetime,urllib.request,urllib.error,urllib.parse,http.cookiejar
out,county,y0,y1=sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4])
os.makedirs(out,exist_ok=True); B='https://mhweb.tdhca.state.tx.us/mhweb/'; GAP=3
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
CH=re.compile(r'captcha|Just a moment|cf-chl|Access Denied|Performing security verification',re.I)
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def stop(reason,url,status):
    json.dump({'reason':reason,'url':url,'http_status':status,'at':now()},open(os.path.join(out,'_STOPPED.json'),'w'),indent=1)
    print('STOPPED',reason,status,url,flush=True); sys.exit(3)
t0=time.time(); done=skipped=0
for y in range(y0,y1+1):
    for h,(m0,m1) in (('H1',('01','06')),('H2',('07','12'))):
        tag=f'{y}{h}'; fz=os.path.join(out,f'mh-ownership-{county.lower()}-{tag}.zip'); rec=fz+'.receipt.json'
        if os.path.exists(rec): skipped+=1; continue
        op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        steps=[]
        def get(u,binary=False):
            s=time.time()
            try:
                r=op.open(urllib.request.Request(u,headers={'User-Agent':UA,'Accept-Language':'en-US,en;q=0.9'}),timeout=300); b=r.read(); st=r.status
            except urllib.error.HTTPError as e: stop(f'http_{e.code}',u,e.code)
            except Exception as e: stop(f'error:{type(e).__name__}:{e}',u,None)
            steps.append({'method':'GET','url':u,'http_status':st,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'elapsed_s':round(time.time()-s,2),'at':now()})
            if not binary and CH.search(b[:30000].decode('latin-1')): stop('challenge_in_200',u,st)
            time.sleep(GAP); return b
        q=urllib.parse.urlencode({'status':'ACTORCAN','date':'issue','frmonth':m0,'fryear':y,'tomonth':m1,'toyear':y,'filesize':'large','county':county,'section':'ALL','wind':'ALL','newused':'ALL','submit':'Submit'})
        c=get(B+'download_title_count.jsp?'+q).decode('latin-1')
        m=re.search(r'([\d,]+) records were found',c); n=int(m.group(1).replace(',','')) if m else 0
        base={'window':tag,'issue_date_from':f'{y}-{m0}-01','issue_date_to':f'{y}-{m1}-{"30" if m1=="06" else "31"}','county':county,'reported_count':n}
        f=re.search(r'<form action="download_title_wait.jsp".*?</form>',c,re.S)
        if n==0 or not f:
            json.dump({**base,'source_http_request':steps[0],'session_steps':steps,'zip':None,'captured_at':now(),'note':'no records / no create-file form'},open(rec,'w'),indent=1)
            print(tag,n,'no-file',flush=True); done+=1; continue
        hidden=urllib.parse.urlencode(re.findall(r'name="([^"]+)"\s+value\s*=\s*"([^"]*)"',f.group(0)))
        w=get(B+'download_title_wait.jsp?'+hidden).decode('latin-1')
        pr=re.search(r'URL=(download_title_prepare\.jsp[^"\s]*)',w); pr=pr.group(1) if pr else 'download_title_prepare.jsp?'
        p=get(B+pr).decode('latin-1')
        z=re.search(r'download_title_complete\.jsp\?itemNameZip=([A-Za-z0-9_]+\.zip)',p)
        if not z: stop('no_zip_link',B+pr,None)
        get(B+'download_title_complete.jsp?itemNameZip='+z.group(1))
        zu='https://mhweb.tdhca.state.tx.us/mhwebout/'+z.group(1); b=get(zu,binary=True)
        if b[:2]!=b'PK': stop('not_a_zip',zu,None)
        open(fz,'wb').write(b)
        json.dump({**base,'source_http_request':{'method':'GET','url':zu},'session_steps':steps,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest(),'captured_at':now(),
                   'note':'zip name is generated per session; reproduce by replaying session_steps in one cookie session. Raw CSV holds owner/lienholder names (private).'},open(rec,'w'),indent=1)
        print(tag,n,len(b),flush=True); done+=1
print(json.dumps({'done_this_run':done,'skipped':skipped,'wall_s':round(time.time()-t0,1)}),flush=True)
