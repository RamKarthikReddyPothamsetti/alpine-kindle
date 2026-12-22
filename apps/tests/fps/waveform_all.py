import struct,sys
d=open(sys.argv[1],'rb').read(); trt=14
for base in range(48+trt,48+trt+12):
    q=struct.unpack_from('<10Q',d,base)
    if all(0<x<len(d) for x in q[:8]): break
names="init du gc16 gl16 reagl reagld a2 du4/gl4".split()
print("temperature edges",list(d[48:base]))
tab={}
for m in range(8):
    T=struct.unpack_from('<%dQ'%trt,d,base+q[m])
    for k,a in enumerate(T): tab[m,k]=(base+a+8,struct.unpack_from('<Q',d,base+a)[0])
def seq(m,k,fr,to):
    a,n=tab[m,k]; return [d[a+i*1024+fr*32+to] for i in range(n)]
def sh(v):
    out=[];
    for x in v:
        if out and out[-1][0]==x: out[-1][1]+=1
        else: out.append([x,1])
    return ' '.join('%s%d'%({0:'.',1:'B',2:'W'}.get(x,'?%d:'%x),n) for x,n in out)
k=8
print("range index",k)
for m in range(1,8):
    a,n=tab[m,k]
    print("\n%-8s pushes %3d = %4.0f ms   (cold, range 0: %d = %.0f ms)"%(names[m],n,n*11.76,tab[m,0][1],tab[m,0][1]*11.76))
    for f,t,l in ((0,30,'black->white'),(30,0,'white->black'),(0,0,'black stays'),(30,30,'white stays'),(30,20,'white->light grey'),(0,10,'black->dark grey')):
        x=seq(m,k,f,t); print("   %-18s B %2d  W %2d  | %s"%(l,x.count(1),x.count(2),sh(x)[:110]))
    levels=[t for t in range(0,32,2) if any(seq(m,k,30,t)) or any(seq(m,k,0,t))]; print("   greys it can draw:",len(levels), levels)
print("\n=== how many different greys, and does it leave what stays alone")
for m in (1,2,3,4,5,7):
    print("%-8s from white: %2d different, from black: %2d different; stays untouched for greys: %d of 16"%(names[m],len({tuple(seq(m,k,30,t)) for t in range(0,32,2)}),len({tuple(seq(m,k,0,t)) for t in range(0,32,2)}),sum(not any(seq(m,k,t,t)) for t in range(0,32,2))))
for a,b in ((3,4),(3,5),(4,5),(2,3)):
    diff=[(f,t) for f in range(32) for t in range(32) if seq(a,k,f,t)!=seq(b,k,f,t)]
    print(names[a],"and",names[b],"differ in",len(diff),"of 1024 cases",diff[:10])
print("DU4 from white:",{t:sh(seq(7,k,30,t)) for t in (0,10,20,26,28)})
