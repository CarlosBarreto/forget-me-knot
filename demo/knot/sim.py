# Two yarns tied in a square knot, relaxed with position-based dynamics. r = 1.
import numpy as np, numba as nb, json, time
def spline(P,n):
    P=np.array(P,float); t=np.r_[0,np.cumsum(np.linalg.norm(np.diff(P,axis=0),axis=1)**.5)]
    from scipy.interpolate import CubicSpline
    c=CubicSpline(t,P); f=c(np.linspace(0,t[-1],4000)); s=np.r_[0,np.cumsum(np.linalg.norm(np.diff(f,axis=0),axis=1))]
    return f,s
S=6.0
A=[(-60,7,0),(-40,6,0),(-20,S,0),(-6,S,0),(6,S,0),(13,3.5,0),(14.5,0,0),(13,-3.5,0),(6,-S,0),(-6,-S,0),(-20,-S,0),(-40,-6,0),(-60,-7,0)]
B=[(60,7,0),(40,5,-1),(22,3.4,-2.6),(14,3,-2.8),(7,3,0),(0,3.4,2.6),(-5,6,2.8),(-8,10,0),(-9,6,-2.8),(-9,0,-3),(-9,-6,-2.8),(-8,-10,0),(-5,-6,2.8),(0,-3.4,2.6),(7,-3,0),(14,-3,-2.8),(22,-3.4,-2.6),(40,-5,-1),(60,-7,0)]
SP=0.9
strands=[]
for P in (A,B):
    f,s=spline(P,0); n=int(s[-1]/SP)+1
    strands.append(np.stack([np.interp(np.linspace(0,s[-1],n),s,f[:,k]) for k in range(3)],1))
n0=len(strands[0]); X=np.concatenate(strands); N=len(X); sid=np.r_[np.zeros(n0,int),np.ones(N-n0,int)]
print(n0,N-n0)
@nb.njit(cache=True)
def step(X,V,sid,rest,iters,pull,ends,damp):
    N=len(X); O=X.copy()
    for i in range(N): X[i]+=V[i]*damp
    for i in range(N):
        if X[i,0]<-15 and sid[i]==0: X[i,0]-=pull[0]
        if X[i,0]>17 and sid[i]==1: X[i,0]+=pull[0]
    for it in range(iters):
        for i in range(N-1):
            if sid[i]!=sid[i+1]: continue
            d=X[i+1]-X[i]; l=np.sqrt((d*d).sum()); c=d*(0.5*(l-rest)/l); X[i]+=c; X[i+1]-=c
        for i in range(N-4):                     # bending: keep every 4 nodes from folding
            if sid[i]!=sid[i+4]: continue
            d=X[i+4]-X[i]; l=np.sqrt((d*d).sum()); m=rest*4*0.90
            if l<m: c=d*(0.5*0.35*(l-m)/l); X[i]+=c; X[i+4]-=c
        for i in range(N):
            for j in range(i+1,N):
                if sid[i]==sid[j] and j-i<4: continue
                dx=X[j,0]-X[i,0]
                if dx>2.0 or dx<-2.0: continue
                dy=X[j,1]-X[i,1]
                if dy>2.0 or dy<-2.0: continue
                dz=X[j,2]-X[i,2]; l2=dx*dx+dy*dy+dz*dz
                if l2<4.0 and l2>1e-9:
                    l=np.sqrt(l2); c=0.5*(l-2.0)/l
                    X[i,0]+=c*dx;X[i,1]+=c*dy;X[i,2]+=c*dz;X[j,0]-=c*dx;X[j,1]-=c*dy;X[j,2]-=c*dz
        for i in range(N): X[i,2]*=0.9995          # lies on the cloth
    for i in range(N): V[i]=X[i]-O[i]
V=np.zeros_like(X); ends=np.array([0,n0-1,n0,N-1]); frames=[]; t=time.time()
def minsep():
    m=9
    for i in range(N):
        j=np.arange(i+1,N); j=j[(sid[j]!=sid[i])|(j-i>=6)]
        if len(j): m=min(m,np.linalg.norm(X[j]-X[i],axis=1).min())
    return m
for k in range(400): step(X,V,sid,SP,12,np.zeros(4),ends,0.0)
frames.append(X.copy()); p=0.012
for k in range(1,3001):
    step(X,V,sid,SP,20,np.full(4,p),ends,0.6)
    st=np.linalg.norm(np.diff(X[:n0],axis=0),axis=1).max()/SP
    if k%25==0: frames.append(X.copy())
    w=X[:n0,0].max()-X[n0:,0].min()
    if k%300==0: print(k,round(w,2),round(st,3))
    if st>1.05: print("tight at",k); break
frames.append(X.copy()); F=np.array(frames); print(F.shape,"sep",minsep(),"stretch",st,time.time()-t)
np.savez("frames.npz",F=F,n0=n0)
