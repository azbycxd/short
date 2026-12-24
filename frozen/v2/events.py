"""Price-only finite state machine, measured on a chained as-of scale."""
from pathlib import Path
import numpy as np,pandas as pd,math,sys,collections,json,gzip,random
from market import D
ix=pd.read_csv(D/'index.csv.gz')
dates=ix.date.to_numpy()
md={v:i for i,v in enumerate(dates)}
def getmarket():
 x=pd.read_parquet(D/'market.parquet')
 assert not x.duplicated(['code','i']).any()
 x=x[(x.tradestatus==1)&(x.volume>0)&(x.low>0)&(x.high>=x.close)&(x.high>=x.open)&(x.low<=x.close)&(x.low<=x.open)].copy()
 x['f']=(x.close.shift()/x.preclose.where(x.preclose>0)).where(x.code==x.code.shift(),1).fillna(1).groupby(x.code,sort=False).cumprod()
 return x
def scan(code,d):
 I=d.i.to_numpy();F=d.f.to_numpy()
 o,h,l,c,pc=np.round(d[['open','high','low','close','preclose']].to_numpy().T*F,8)
 vol,amt=d[['volume','amount']].to_numpy().T
 n=len(I);out=[];stat=collections.Counter()
 tr=np.maximum(h-l,np.maximum(abs(h-pc),abs(l-pc)))
 def roll(x,k,op='min'):
  return getattr(pd.Series(x).shift().rolling(k),op)().to_numpy()
 a=roll(tr,20,'mean')
 prev=roll(h,40,'max')
 starts=np.flatnonzero((l<roll(l,19)-1e-7)&(prev-l>=3*a-1e-7)&(a>0))
 piv=np.flatnonzero((h>np.roll(h,2))&(h>np.roll(h,1))&(h>np.roll(h,-1))&(h>np.roll(h,-2)))
 piv=piv[(piv>=2)&(piv<n-2)]
 stop=-1
 for b in starts:
  if b<=stop:continue
  A=a[b];stat['B']+=1; r=None
  for j in range(b,min(b+5,n)):
   if l[j]<l[b]-1e-7:break
   if c[j]>=l[b]+2*A-1e-7 and c[j]>pc[j]+1e-7 and h[j]>l[j] and c[j]>=(h[j]+l[j])/2-1e-7:
    r=j;break
  if r is None:stat['noR']+=1;continue
  stat['R']+=1
  H=max(h[b:r+1]);g=b+np.flatnonzero(abs(h[b:r+1]-H)<1e-7)[-1];last=g;w=None
  bad=False
  for j in range(r+1,min(n,r+21)):
   if c[j]<l[r]-1e-7:bad=True;break
   if h[j]>H+1e-7:H=h[j];g=j;last=j;continue
   if abs(h[j]-H)<1e-7:last=j
   if H-c[j]>=A-1e-7 or j-g>=3:w=j;break
  stop=min(j if r<n-1 else r,n-1)
  if w is None:
   stat['R_broken' if bad else 'noW' if r+20<n else 'cut_R']+=1;continue
  stat['W']+=1
  t=None;why='timeout' if w+20<n else 'censored'
  end=w
  for j in range(w+1,min(w+21,n)):
   end=j
   if h[j]>H+1e-7:t=j;why='touch';break
   if c[j]<l[r]-1e-7:why='broken';break
  stop=end
  if dates[I[w]]<'2016':continue
  J=t if t is not None else w
  f=F[J]; z=piv[(piv>=b-60)&(piv<b)&(piv+2<=w)]
  up=z[h[z]>H+1e-7];u=up[np.argmin(h[up])] if len(up) else None
  top=b-1-np.argmax(h[b-40:b][::-1]);res=z[z+2<=b]
  row=dict(id=code+'_'+dates[I[w]],code=code,B=I[b],R=I[r],G=I[g],lastH=I[last],W=I[w],T=I[J] if t is not None else -1,end=I[end],status=why,
   WA=A/F[w],WH=H/F[w],WU=h[u]/F[w] if u is not None else np.nan,A=A/f,H=H/f,Blo=l[b]/f,Rlo=l[r]/f,U=h[u]/f if u is not None else np.nan,Udate=I[u] if u is not None else -1,
   resistance=h[res[-1]]/f if len(res) else np.nan,prevtop=h[top]/f,drop=100*(1-l[b]/h[top]),fall_days=b-top,
   rally=100*(H/l[b]-1),rally_days=g-b,recover=(H-l[b])/(h[top]-l[b]),Wtype='atr' if H-c[w]>=A-1e-7 else 'time',Wamt=amt[w])
  if t is not None:
   k=g+1+np.argmin(l[g+1:t]);L=l[k];days=k-g;rise=t-k
   down=(H-L)/H/days
   pull=vol[g+1:k+1].mean();renew=vol[k+1:t+1].mean()
   small=h[w+1:t];earlier=any(h[p]>max(h[p-1],h[p+1]) and max(h[p+1:t])>h[p]+1e-7 for p in range(w+1,t-1))
   cash=amt[k+1:t+1].sum()/1e8
   low2=np.nan
   # Two separate lows confirmed by a full A reversal on later bars, never using T.
   trough=None;peak=None;confirmed=[]
   for j in range(g+1,t):
    if peak is not None:
     if h[j]>peak:peak=h[j]
     elif l[j]<=peak-A:peak=None;trough=l[j]
    elif trough is None or l[j]<trough:trough=l[j]
    elif h[j]>=trough+A:confirmed.append(trough);peak=h[j];trough=None
   if len(confirmed)>=2:low2=(confirmed[-1]/confirmed[-2]-1)*100
   row.update(K=I[k],L=L/f,Tlow_new=bool(l[t]<L),pullback=down*days*100,pull_days=days,perday=down*100,giveback=(H-L)/(H-l[b]),low_change=low2,
    shrink=pull/vol[b:g+1].mean(),renew=renew/pull,speed=(c[t]/L-1)/rise/down if down>0 else np.nan,eff=(c[t]/L-1)*100/cash if cash else np.nan,
    gap=(o[t]/pc[t]-1)*100,gap_share=(o[t]-pc[t])/(c[t]-L) if abs(c[t]-L)>1e-7 else np.nan,smaller=earlier,
    vol5=vol[t]/np.mean(vol[t-5:t]),O=o[t]/f,hi=h[t]/f,lo=l[t]/f,C=c[t]/f,amt=amt[t],prevamt=amt[t-1] if I[t-1]==I[t]-1 else np.nan,
    Rheld=bool(c[t]>=l[r]-1e-7),stood=bool(c[t]>H+1e-7 and h[t]>l[t] and 3*(c[t]-l[t])>=2*(h[t]-l[t])-1e-7),st=d.isST.iloc[t],ref=pc[t]/f)
  out.append(row)
 return out,stat
def create():
 x=getmarket();rows=[];stats=collections.Counter()
 for code,d in x.groupby('code',sort=False):
  a,b=scan(code,d);rows.extend(a);stats.update(b)
 v=pd.DataFrame(rows).sort_values(['W','code']).reset_index(drop=True)
 assert v.id.is_unique
 v.to_parquet(D/'events.parquet',index=False)
 print(len(v),v.status.value_counts(),stats,flush=True)
 (D/'state.json').write_text(json.dumps(stats))
if __name__=='__main__':create()
