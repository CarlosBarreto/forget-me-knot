import numpy as np, sys
from scipy.ndimage import gaussian_filter1d
d=np.load("frames.npz"); F=d["F"]; n0=int(d["n0"]); K=[i for i in range(4,28)]
print(len(F))
F=F[K]
c=np.array([[ (f[:n0,0].max()+f[n0:,0].min())/2,0,0] for f in F]); F=F-c[:,None]
F=np.concatenate([gaussian_filter1d(F[:,:n0],1.2,axis=1,mode="nearest"),gaussian_filter1d(F[:,n0:],1.2,axis=1,mode="nearest")],1)
w=[round(float(f[:n0,0].max()-f[n0:,0].min()),1) for f in F]; print(w)
q=np.round(F*256).astype("<i2"); head=np.array([len(F),n0,F.shape[1]-n0,0],"<i2")
open(sys.argv[1],"wb").write(head.tobytes()+q.tobytes()); print(q.nbytes, abs(F).max())
