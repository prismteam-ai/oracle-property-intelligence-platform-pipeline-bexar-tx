import sys,json,hashlib,os,shutil,datetime
src,dst,url,method,params,status=sys.argv[1:7]
os.makedirs(os.path.dirname(dst),exist_ok=True); shutil.copyfile(src,dst)
b=open(dst,'rb').read()
t=datetime.datetime.fromtimestamp(os.path.getmtime(src),datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
json.dump({"url":url,"method":method,"params":json.loads(params),"http_status":int(status),"captured_at":t,"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest()},open(dst+'.receipt.json','w'),indent=1)
print(dst,len(b),hashlib.sha256(b).hexdigest())
