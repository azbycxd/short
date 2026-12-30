"""Point-in-time market and industry factors. No use of a later industry snapshot."""
from core.data import np,pd,math,write
import warnings
def fit(x,y,i=-1):
 if np.linalg.matrix_rank(x[:i])!=x.shape[1]:return np.nan,np.nan
 b=np.linalg.lstsq(x[:i],y[:i],rcond=None)[0]
 return float(y[i]-x[i]@b),float(np.std(y[:i]-x[:i]@b,ddof=x.shape[1]))
def segment(m,s,a,b,u):
 y=m.c[s,b]*m.f[s,b]/(m.c[s,a]*m.f[s,a])-1
 obs=m.c[u,b]*m.f[u,b]/(m.c[u,a]*m.f[u,a])-1;obs=obs[np.isfinite(obs)]
 return y-(m.ix.close.iat[b]/m.ix.close.iat[a]-1),y-np.median(obs) if len(obs)>=m.p['peer_min'] else np.nan,len(obs)
def common(m,s,w,i,n=60):
 snap,industry,u=m.peers(s,w)
 if len(u)<m.p['peer_min']:return None
 t=m.valid[s];t=t[t<=i]
 if not len(t) or t[-1]!=i:return None
 for count in [n+12,len(t)]:
  a=t[-count:]
  valid=m.ok[np.ix_(u,a)]
  enough=valid.sum(axis=0)>=m.p['peer_min']
  if not enough[-1]:return None
  if enough.sum()>=n+1:break
 else:return None
 a=a[enough][-n-3:]
 mret=[];ix=m.ix
 for start in ['pc','o']:
  z=getattr(m,start)
  r=m.c[s,a]/z[s,a]-1
  other=m.c[np.ix_(u,a)]/z[np.ix_(u,a)]-1
  other[~m.ok[np.ix_(u,a)]]=np.nan
  peer=np.nanmedian(other,axis=0)
  ind=ix.close.to_numpy()[a]/(ix.preclose if start=='pc' else ix.open).to_numpy()[a]-1
  X=[np.ones(len(a)),ind,peer]
  if start=='o':X.append(m.o[s,a]/m.pc[s,a]-1)
  mret.append((np.array(X).T,r,other))
 return u,a,mret
def relative(m,s,w,i,controls=True):
 N=m.p['model_n'];data=common(m,s,w,i,N);row={}
 if data is None:return row
 u,a,r=data
 for side,(x,y,z) in zip(('pc','o'),r):
  X=x[-N-1:];Y=y[-N-1:];Z=z[:,-N-1:]
  res,std=fit(X,Y)
  row['res_'+side]=res;row['sd_'+side]=std
  if not controls or not math.isfinite(res):continue
  # Lag on actual market days only. No pretending a missing day is yesterday.
  if len(a)==N+3 and (np.diff(a)==1).all():
   neg=np.minimum(x[:,1:3],0)
   lag=np.column_stack([X,neg[1:-1],neg[:-2]])
   corr,_=fit(lag,Y)
   row['lag_'+side]=corr;row['drag_'+side]=res-corr
   row['lag_mae_'+side]=np.mean([abs(fit(lag,Y,j)[0]) for j in range(40,60)])
  # Common residuals estimated only in the first 40. Refit sequentially in validation.
  mask=np.isfinite(Z[:,:40]).all(axis=1)
  names=u[mask];members=Z[mask].T
  xx=X[:40,:3];b=np.linalg.lstsq(xx,np.column_stack([Y[:40],members[:40]]),rcond=None)[0]
  e=np.column_stack([Y[:40],members[:40]])-xx@b
  def corr(e):
   f=e-e.mean(axis=0)
   with np.errstate(invalid='ignore',divide='ignore'):
    return f[:,0]@f[:,1:]/(np.linalg.norm(f[:,0])*np.linalg.norm(f[:,1:],axis=0))
  ok=np.flatnonzero((corr(e[:20])>0)&(corr(e[20:])>0))
  sel=ok[np.argsort(-corr(e)[ok],kind='stable')[:5]]
  row['friends_'+side]='|'.join(m.codes[j] for j in names[sel])
  row['dynamic_'+side]=res;row['enabled_'+side]=False
  base=np.array([abs(fit(X,Y,j)[0]) for j in range(40,60)])
  row['base_mae_'+side]=np.mean(base)
  if len(sel)<5:continue
  extra=members[:,sel]-X[:,:3]@b[:,sel+1]
  if not np.isfinite(extra).all():continue
  ext=np.column_stack([X,np.median(extra,axis=1)])
  err=np.array([abs(fit(ext,Y,j)[0]) for j in range(40,60)])
  row['dyn_mae_'+side]=np.mean(err);delta=base-err
  if delta.sum()-delta.max()>0:
   row['enabled_'+side]=True;row['dynamic_'+side]=fit(ext,Y)[0]
 return row
def effort(m,z):
 s=z.s;i=z.D;t=m.valid[s];t=t[(t>=z.G)&(t<=i)]
 v=m.c[s,t]*m.f[s,t]/m.f[s,i];amount=m.amt[s,t]
 k=int(np.where(t==z.K)[0][0]);n=min(k,len(t)-k-1)
 down=v[k]/v[k-n]-1;up=v[k+n]/v[k]-1
 a=amount[k-n+1:k+1].sum();b=amount[k+1:k+n+1].sum()
 waves=[];sign=0;at=0
 for j,p in enumerate(v):
  if (sign==0 and p>=v[at]+z.A) or sign<0 and p>=v[at]+z.A:
   waves.append(('low',int(t[at]),int(t[j]),float(v[at])));sign=1;at=j
  elif (sign==0 and p<=v[at]-z.A) or sign>0 and p<=v[at]-z.A:
   waves.append(('high',int(t[at]),int(t[j]),float(v[at])));sign=-1;at=j
  elif sign*(p-v[at])>0:at=j
 lows=[p for kind,_,_,p in waves if kind=='low']
 qs=[j for j in range(k+1,len(t)) if v[j]>=v[k-n]]
 return dict(eq_days=n,eq_down=down,eq_up=up,amt_dn_min=a/n/240,amt_up_min=b/n/240,eff_dn=-down*1e8/a if a else np.nan,eff_up=up*1e8/b if b else np.nan,
  recover_days=qs[0]-k if qs else np.nan,waves=str(waves),low_delta=lows[-1]-lows[-2] if len(lows)>1 else np.nan,
  sequence='no_second' if len(lows)<2 else 'held_then_shrank' if lows[-1]>=lows[-2] and z.shrink<1 and amount[1:k+1].max()>amount[0] else 'shrunk' if z.shrink<1 else 'expanded')
def closing(m,d):
 rows=[];memo={}
 for z in d.itertuples():
  s=z.s;i=z.D
  if not z.bound:rows.append({});continue
  snap,name,u=m.peers(s,z.W)
  a,b,n=segment(m,s,z.G,z.K,u);c,e,h=segment(m,s,z.K,i,u)
  gap=z.O-z.pc;den=z.H-z.L
  vs=m.valid[s];hist=vs[vs<i][-5:]
  row=dict(snapshot=snap,industry=name,npeer=len(u),index_dn=a,peer_dn=b,n_dn=n,index_up=c,peer_up=e,n_up=h,
     speed=((z.C-z.L)/z.rise_days)/(den/z.pull_days) if den>0 else np.nan,
     speed_pct=(z.C/z.L-1)/z.rise_days/(z.fall/z.pull_days) if z.fall>0 else np.nan,
     gap=gap/z.pc,keep=(z.low-z.pc)/gap if gap>0 else np.nan,refill=(z.C/z.pc-1) if gap<0 else np.nan,
     flow=m.v[s,i]/np.mean(m.v[s,hist]) if len(hist)==5 else np.nan,
     double=z.C>max(z.O,z.pc),flat=z.C==z.O>z.pc and z.low>z.pc,progress=z.C/z.O-1)
  x=(s,z.W,i)
  if x not in memo:memo[x]=relative(m,*x)
  row.update(memo[x]);row.update(effort(m,z))
  if z.arm!='H':
   cus=0.
   for j in vs[(vs>=z.W)&(vs<=i)]:
    key=(s,z.W,j)
    if key not in memo:memo[key]=relative(m,*key,False)
    v=memo[key];vals=[v['res_'+k]/v['sd_'+k] if v.get('sd_'+k,0)>0 else np.nan for k in ['pc','o']]
    if not np.isfinite(vals).all():cus=np.nan;break
    cus=max(0,cus+min(vals)-.5)
   row['cusum']=cus
  rows.append(row)
 result=pd.concat([d,pd.DataFrame(rows)],axis=1)
 write(result,m.out/'signals.parquet')
 return result
