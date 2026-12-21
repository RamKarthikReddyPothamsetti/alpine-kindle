import sys,struct
d=open(sys.argv[1],'rb').read()
trt=14
for base in range(48+trt,48+trt+12):
    q=struct.unpack_from('<10Q',d,base)
    if all(0<x<len(d) for x in q[:8]): print("base",base,[hex(x) for x in q]); break
else: print(d[48:160].hex(' ')); raise SystemExit
print("temps",list(d[48:base]))
B=base; modes=[x for x in q[:8]]
tab={}
for m,mo in enumerate(modes):
    temps=struct.unpack_from('<%dQ'%(trt),d,B+mo)
    row=[]
    for k,a in enumerate(temps):
        n=struct.unpack_from('<Q',d,B+a)[0] if a+8<len(d)-B else -1
        row.append(n); tab[m,k]=(B+a+8,n)
    print("mode",m,"pushes per range",row)
print("--- bytes per push")
for m in (6,2): 
    a,n=tab[m,8]; b,_=tab[m,9]; print("mode",m,"n",n,"bytes to the next range",b-a-8 if b>a else None, (b-a-8)/n if n else 0)
def seqs(m,k):
    a,n=tab[m,k]; size=1024
    f=[d[B*0+a+i*size:a+(i+1)*size] for i in range(n)]
    return f
f=seqs(6,8)
from collections import Counter
print("values in A2 pushes",Counter(b for x in f for b in x).most_common(8))
for order in ("from*32+to","to*32+from"):
    for a,b,name in ((0,30,"black to white"),(30,0,"white to black"),(0,0,"black stays"),(30,30,"white stays"),(0,31,"0>31"),(31,0,"31>0")):
        i=a*32+b if order[0]=='f' else b*32+a
        print(order,name,''.join(str(x[i]) for x in f))
