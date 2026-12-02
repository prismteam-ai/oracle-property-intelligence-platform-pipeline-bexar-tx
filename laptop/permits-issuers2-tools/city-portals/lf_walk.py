# Walk a Laserfiche cloud WebLink repo folder tree (folders only, depth-limited). 2 s gap. usage: lf_walk.py repo rootId maxdepth out.json
import json,sys,time,urllib.request,http.cookiejar
repo,root,maxd,out=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]),sys.argv[4]
cj=http.cookiejar.CookieJar();op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36'
op.open(urllib.request.Request(f'https://portal.laserfiche.com/Portal/Browse.aspx?id={root}&repo={repo}',headers={'User-Agent':UA})).read()
def ls(fid):
    allr=[];s=0
    while True:
        b=json.dumps({"repoName":repo,"folderId":fid,"getNewListing":True,"start":s,"end":s+200,"sortColumn":"","sortAscending":True}).encode()
        r=op.open(urllib.request.Request('https://portal.laserfiche.com/Portal/FolderListingService.aspx/GetFolderListing2',data=b,headers={'User-Agent':UA,'Content-Type':'application/json'}),timeout=60)
        if r.status!=200: raise SystemExit(f'http {r.status}')
        d=json.load(r)['data']; time.sleep(2)
        allr+=d['results']; s+=200
        if s>=d['totalEntries']: return d['path'],d['totalEntries'],allr
tree=[]
def walk(fid,depth,path):
    p,n,res=ls(fid)
    docs=[x for x in res if x['type']!=0]
    tree.append({'id':fid,'path':path,'entries':n,'docs':len(docs),'sample_docs':[x['name'] for x in docs[:5]]})
    print(depth,fid,path,n,'docs',len(docs),flush=True)
    if depth<maxd:
        for x in res:
            if x['type']==0: walk(x['entryId'],depth+1,path+'/'+x['name'])
walk(root,0,'')
json.dump(tree,open(out,'w'),indent=1)
