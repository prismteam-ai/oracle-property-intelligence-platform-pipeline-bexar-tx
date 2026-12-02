import json, subprocess, sys, time, hashlib, os
W='/home/user/bexar-bcad/sa-work/legal/'
AB=['agent-browser','--namespace','lpdp','--session','site','--cdp','9222','--pin-tab']
JS=open('/home/user/workspace/.amp/in/orb-backup/sa/rec_js.txt').read()
URL='https://legacypermitdataportal.sanantonio.gov/'
def ab(*a,t=60):
    p=subprocess.run(AB+list(a),capture_output=True,text=True,timeout=t); return p.returncode,p.stdout
jobs=[]
for name in ['sample_unmatched','sample_holdout']:
    for l in open(W+name+'.jsonl'):
        r=json.loads(l); jobs.append((name, r.get('ap_number') or r.get('ap')))
out=W+'raw.jsonl'; done=set()
if os.path.exists(out):
    for l in open(out): done.add(json.loads(l)['ap'])
bad=0
with open(out,'a') as f, open(W+'receipts.jsonl','a') as rc:
    for name,ap in jobs:
        if ap in done: continue
        t0=time.time()
        try:
            ab('open',URL); ab('wait','2500')
            ab('find','label','A/P #','fill',ap); ab('find','role','button','click','--name','Search')
            code,s=ab('eval',JS.replace('__AP__',ap),t=120)
            rec=json.loads(json.loads(s.strip()))
        except Exception as e:
            rec={'ap':ap,'err':'exc:'+str(e)[:200]}
        rec['set']=name; rec['t']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()); rec['secs']=round(time.time()-t0,1)
        line=json.dumps(rec); f.write(line+'\n'); f.flush()
        rc.write(json.dumps({'t':rec['t'],'ap':ap,'set':name,'secs':rec['secs'],'err':rec.get('err'),'sha256':hashlib.sha256(line.encode()).hexdigest()})+'\n'); rc.flush()
        txt=(rec.get('site','')+rec.get('text','')).lower()
        if any(w in txt for w in ['access denied','captcha','too many requests','an error has occurred','unhandled error']):
            print('STOP challenge/error', ap, flush=True); sys.exit(2)
        bad = bad+1 if rec.get('err') in ('noopen','nodialog') or str(rec.get('err','')).startswith('exc') else 0
        if bad>=3: print('STOP 3 consecutive failures', flush=True); sys.exit(3)
        print(name,ap,rec['secs'],rec.get('err',''),rec.get('nparcels'),flush=True)
        time.sleep(1.5)
print('DONE',flush=True)
