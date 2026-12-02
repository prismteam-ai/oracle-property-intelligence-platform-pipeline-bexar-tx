import tarfile, subprocess, os
want={'329082','246402','1369016','595168','737277','555377','1068537'}
T='/home/user/levers/review/tars/'
L=[l.split()[0] for l in open(T+'cids.txt')]
groups=[[k for k in L if k.startswith('bcad-laptop/')]]+[[k] for k in L if k.startswith('bcad-orb/')]
for g in groups:
    p=subprocess.Popen(['cat']+[T+k.replace('/','__') for k in g], stdout=subprocess.PIPE)
    with tarfile.open(fileobj=p.stdout, mode='r|') as t:
        for m in t:
            b=os.path.basename(m.name)[:-4]
            if m.name.endswith('.zip') and b in want:
                open(f'/tmp/h1zips/{b}.zip','wb').write(t.extractfile(m).read()); print('got', b, g[0], flush=True)
    p.wait()
print('END', flush=True)
