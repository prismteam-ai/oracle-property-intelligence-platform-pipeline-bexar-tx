import random,time,string
r=lambda:random.choice(string.ascii_lowercase)
val=r()+str(int(time.time())*1000)+r(); p=random.randrange(10)
print(val[:p]+r()+r()+r()+val[p:])
