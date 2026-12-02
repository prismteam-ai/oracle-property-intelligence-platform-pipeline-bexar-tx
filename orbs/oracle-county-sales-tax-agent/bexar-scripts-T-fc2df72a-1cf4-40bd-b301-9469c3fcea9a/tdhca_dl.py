# TDHCA MH ownership download for one county, by sale date, 6-month windows. 1 worker, polite.
# usage: tdhca_dl.py COUNTY outdir fromyear toyear [datetype]
import sys,os,re,time,urllib.request,urllib.parse,http.cookiejar
county,out,y0,y1=sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4]); dt=sys.argv[5] if len(sys.argv)>5 else 'sale'
os.makedirs(out,exist_ok=True)
UA="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
B="https://mhweb.tdhca.state.tx.us/mhweb/"
def opener():
    cj=http.cookiejar.CookieJar(); o=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj)); o.addheaders=[("User-Agent",UA)]; return o
def req(o,url,data=None,ref=None):
    for a in range(4):
        try:
            r=urllib.request.Request(url,data=urllib.parse.urlencode(data).encode() if data else None,headers={"Referer":ref} if ref else {})
            with o.open(r,timeout=120) as f: return f.read()
        except urllib.error.HTTPError as e:
            if e.code in (429,403,503): time.sleep(60*(a+1)); continue
            raise
        except Exception: time.sleep(15)
    raise RuntimeError("failed "+url)
for y in range(y0,y1+1):
    for (m0,m1) in (("01","06"),("07","12")):
        f=f"{out}/{county}_{dt}_{y}{m0}.zip"; fc=f+".count"
        if os.path.exists(f) or os.path.exists(fc): continue
        o=opener(); req(o,B+"download_title_info.jsp"); time.sleep(2)
        form=dict(status="ACTORCAN",date=dt,frmonth=m0,fryear=str(y),tomonth=m1,toyear=str(y),filesize="large",county=county,section="ALL",wind="ALL",newused="ALL",submit="Submit")
        t=req(o,B+"download_title_count.jsp",form,B+"download_title_info.jsp").decode('latin1'); time.sleep(2)
        m=re.search(r'([\d,]+) records were found',t)
        n=int(m.group(1).replace(',','')) if m else 0
        if n==0: open(fc,'w').write('0'); print(y,m0,0,flush=True); continue
        hid=dict(re.findall(r'name="(\w+)" value = "([^"]*)"',t))
        req(o,B+"download_title_wait.jsp",hid,B+"download_title_count.jsp"); time.sleep(2)
        p=req(o,B+"download_title_prepare.jsp?").decode('latin1')
        z=re.search(r'itemNameZip=(TTL\d+\.zip)',p).group(1); time.sleep(8)
        req(o,B+f"download_title_complete.jsp?itemNameZip={z}"); time.sleep(2)
        data=req(o,"https://mhweb.tdhca.state.tx.us/mhwebout/"+z)
        open(f,'wb').write(data); print(y,m0,n,len(data),flush=True); time.sleep(3)
