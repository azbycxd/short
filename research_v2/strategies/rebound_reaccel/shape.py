"""Consume valid quotes in ascending order. Peak confirmation is delayed by its right-hand side."""
from core.data import np,pd,write,collections
eps=1e-7
def local(h,l,g,H,first=False):
 # arrays stop at yesterday, g is first H, indices local to the supplied prefix
 L=min(l[g+1:]);lo=[k for k in range(g+1,len(l)) if abs(l[k]-L)<eps]
 k=lo[0 if first else -1]
 for a in range(k-1,g,-1):
  if h[a]>max(h[a-1],h[a+1],L)+eps and h[a]<H-eps:
   return k,a,L,h[a],max(h[a+1:])>h[a]+eps,len(lo)
 return k,-1,L,np.nan,False,len(lo)
def scan(m,s,cut=None,trace=True):
 cfg=m.p['shape'];t=m.valid[s];t=t if cut is None else t[t<=cut]
 if len(t)<41:return [],[],[],[]
 f=m.f[s,t]
 h,l,c,pc=[np.round(v[s,t]*f,8) for v in [m.h,m.l,m.c,m.pc]]
 tr=np.maximum(h-l,np.maximum(abs(h-pc),abs(l-pc)))
 def roll(a,k,op):return getattr(pd.Series(a).shift().rolling(k),op)().values
 atr=roll(tr,cfg['tr_n'],'mean');pr=roll(h,cfg['prior_high_n'],'max')
 start=np.flatnonzero((l<roll(l,cfg['low_n']-1,'min')-eps)&(pr-l>=cfg['fall_a']*atr-eps)&(atr>0))
 watch=[];days=[];attempt=[];base=[];stop=-1;n=len(t);code=m.codes[s]
 for b in start:
  if b<=stop:continue
  A=atr[b];r=None;w=None;cause='no_R' if b+cfg['r_window']<=n else 'cut_B'
  for j in range(b,min(b+cfg['r_window'],n)):
   if l[j]<l[b]-eps:cause='new_low';break
   if c[j]>=l[b]+cfg['r_a']*A-eps and c[j]>pc[j]+eps and h[j]>l[j] and c[j]>=(h[j]+l[j])/2-eps:r=j;break
  if r is not None:
   H=max(h[b:r+1]);same=np.flatnonzero(abs(h[b:r+1]-H)<eps)+b
   g=same[0];anchor=last=same[-1];stop=r
   cause='no_W' if r+cfg['w_window']<n else 'cut_R'
   for j in range(r+1,min(n,r+1+cfg['w_window'])):
    stop=j
    if c[j]<l[r]-eps:cause='lost_R';break
    if h[j]>H+eps:H=h[j];g=anchor=last=j;continue
    if abs(h[j]-H)<eps:last=j
    if H-c[j]>=cfg['pullback_a']*A-eps or j-anchor>=cfg['flat_days']:w=j;cause='W';break
  base.append((s,t[b],t[r] if r is not None else -1,t[w] if w is not None else -1,cause))
  if w is None:continue
  top=b-1-np.argmax(h[b-cfg['prior_high_n']:b][::-1])
  peaks=[a for a in range(max(2,b-cfg['prior_resistance_n']),min(w-1,b)) if h[a]>max(h[a-2],h[a-1],h[a+1],h[a+2])+eps]
  above=[a for a in peaks if h[a]>H+eps]
  u=min(above,key=lambda a:(h[a],-a)) if above else -1
  resist=[a for a in peaks if top<a and a+2<=b]
  U=h[u] if u>=0 else np.nan
  oid=code+'_'+m.d[t[w]];F=f[w]
  row=dict(id=oid,code=code,s=s,B=t[b],R=t[r],W=t[w],G=t[g],last=t[last],anchor=t[anchor],Uday=t[u] if u>=0 else -1,Uknown=t[u+2] if u>=0 else -1,
   prior=t[top],resistance=h[resist[-1]]/F if resist else np.nan,Blo=l[b]/F,Rlo=l[r]/F,H=H/F,A=A/F,U=U/F,decline=1-l[b]/h[top],fall_days=b-top,rally=H/l[b]-1,rally_days=g-b,recovery=(H-l[b])/(h[top]-l[b]),amount=m.amt[s,t[w]],Wtype='atr' if H-c[w]>=A-eps else 'time')
  status='cut' if w+cfg['watch_days']>=n else 'timeout'
  md=fd=hd=visible=old=ht=-1;late=False;available={}
  for j in range(w+1,min(n,w+1+cfg['watch_days'])):
   stop=j;i=t[j];v=f[j]
   k,a,L,M,expired,nlo=local(h[g:j],l[g:j],0,H)
   k+=g;a=a+g if a>=0 else -1
   if a>=0:available.setdefault(a,i)
   if expired and old<0:old=i
   alive=ht<0 and md<0
   if alive and not expired and a>=0 and visible<0:visible=i
   if a<0 and any(h[y]>max(h[y-1],h[y+1])+eps and L<h[y]<H for y in range(k+1,j-1)):late=True
   if trace:days.append((oid,i,t[j-1],t[k],L/v,t[a] if a>=0 else -1,t[a+1] if a>=0 else -1,available.get(a,-1),M/v,expired,alive,nlo,H/v,U/v,A/v))
   arms=[]
   if alive and a>=0 and not expired and h[j]>M+eps:md=i;arms.append(('M',M,a,k))
   if ht<0 and fd<0:
    if nlo>1:k0,a0,_,M0,ex0,_=local(h[g:j],l[g:j],0,H,True)
    else:k0,a0,M0,ex0=k-g,a-g,M,expired
    if a0>=0 and not ex0 and h[j]>M0+eps:fd=i;arms.append(('first',M0,a0+g,k0+g))
   if h[j]>=H-eps and ht<0:ht=i
   if h[j]>H+eps:hd=i;arms.append(('H',H,-1,k))
   for label,line,a1,k1 in arms:
    near=[h[z] for z in range(g+1,j-1) if h[z]>max(h[z-1],h[z+1],line)+eps and h[z]<H-eps]
    attempt.append(dict(id=oid,code=code,s=s,W=t[w],arm=label,D=i,G=t[g],K=t[k1],peak=t[a1] if a1>=0 else -1,F=line/v,H=H/v,L=L/v,U=U/v,A=A/v,Rlo=l[r]/v,near=min(near,default=H)/v,
      rally=row['rally'],giveback=(H-L)/(H-l[b]),fall=(H-L)/H,pull_days=k1-g,rise_days=j-k1,shrink=m.v[s,t[g+1:k1+1]].mean()/m.v[s,t[b:g+1]].mean()))
   if hd>=0:status='cross';break
   if c[j]<l[r]-eps:status='broken';break
  if m.d[t[w]]>=m.p['train'][0]:
   watch.append(dict(row,end=t[stop],status=status,MD=md,HD=hd,FD=fd,visible=visible,expired=old,touch=ht,late=late))
 return watch,days,attempt,base
def discover(m):
 W=[];T=[];D=[];B=[]
 for s in range(m.sn):
  w,t,d,b=scan(m,s)
  W.extend(w);T.extend(t);D.extend(d);B.extend(b)
 w=pd.DataFrame(W).sort_values(['W','code']).reset_index(drop=True)
 assert w.id.is_unique
 d=pd.DataFrame(D);d=d[d.id.isin(w.id)].sort_values(['D','code','arm']).reset_index(drop=True)
 t=pd.DataFrame(T,columns='id i known K L peak confirmed available M expired alive low_ties H U A'.split())
 write(t[t.id.isin(w.id)],m.out/'trace.parquet')
 write(w,m.out/'W.parquet');write(d,m.out/'D.parquet')
 write(pd.DataFrame(B,columns='s B R W reason'.split()),m.out/'B.parquet')
 print('W',len(w),w.status.value_counts().to_dict(),d.arm.value_counts().to_dict(),flush=True)
 return w,d
