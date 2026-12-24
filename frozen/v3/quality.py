"""Coverage audit by ticker-date and corporate-action trace. No signal fitting."""
from analysis import *
def quality(out):
 x=pd.read_parquet(D/'market.parquet')
 s=pd.read_csv(D/'basic.csv.gz')
 valid=set(x.code)
 gaps=[];unusual=[]
 basic=s[s.code.isin(valid)].set_index('code')
 for c,d in x.groupby('code',sort=True):
  z=basic.loc[c]
  i=max(0,np.searchsorted(dates,str(z.ipoDate)))
  j=min(len(dates),np.searchsorted(dates,str(z.outDate))) if pd.notna(z.outDate) else len(dates)
  h=set(range(i,j));actual=set(d.i)
  if h!=actual:
   gaps.append(dict(code=c,ipo=z.ipoDate,end=z.outDate,expected=len(h),missing=len(h-actual),extra=len(actual-h),first_missing=dates[min(h-actual)] if h-actual else '',first_extra=dates[min(actual-h)] if actual-h else ''))
 dump(gaps,out,'observations_missing')
 v=pd.read_parquet(D/'features.parquet')
 for z in v[(v.pool=='signal')].itertuples():
  r=basic.loc[z.code];ttl=(np.searchsorted(dates,str(r.outDate))-z.T if pd.notna(r.outDate) else None)
  if ttl is not None and ttl<=35 or abs(z.hi/z.ref-1)>.105 or abs(z.lo/z.ref-1)>.105:unusual.append(dict(id=z.id,hi=z.hi,lo=z.lo,ref=z.ref,until_delist=ttl))
 dump(unusual,out,'status_review')
 w=pd.read_csv(out/'fills.csv')
 sample=w[w.strategy=='base']
 dat=[]
 for z in sample.itertuples():
  f=fees(z.price,z.q,z.buy)
  g=fees(z.sell_px,z.sell_q,int(z.sell),True) if z.sell>=0 else (0,0,0,0)
  dat.append(dict(id=z.id,segment=z.segment,commission=f[0]+g[0],transfer=f[1]+g[1],stamp=g[2],friction=f[3]+g[3],fees=sum(f)+sum(g),before=z.mark+sum(f)+sum(g),net=z.mark))
 dump(dat,out,'fee_detail')
 o=pd.read_csv(out/'orders.csv');q=o[o.q>0]
 e=pd.read_parquet(D/'bonus.parquet')
 outrows=[]
 for z in q.itertuples():
  if z.sell<0:continue
  for r in e[(e.code==z.code)&(e.date>dates[z.buy])&(e.date<=dates[int(z.sell)])].itertuples():
   outrows.append(dict(id=z.id,ex=r.date,cash=r.cash,stock=r.stock,announcement=r.notice,actual=z.dividend,quantity=z.q))
 dump(outrows,out,'entitlements')
 # Audit genuinely locked W features for signals used by the primary account.
 mv=getmarket()
 ids=set(sample[sample.segment=='check'].id)
 trunc=[]
 for c,d in mv[mv.code.isin(sample.code)].groupby('code'):
  for z in v[(v.code==c)&(v.id.isin(ids))].itertuples():
   w=scan(c,d[d.i<=z.W])[0][-1];t=scan(c,d[d.i<=z.T])[0][-1]
   for field in ('WH','WA','WU','G','W','R','B'):assert str(w[field])==str(getattr(z,field))
   for field in ('H','A','L','U','speed','giveback','rally','T'):assert str(t[field])==str(getattr(z,field))
   trunc.append(dict(id=z.id,W=dates[z.W],T=dates[z.T],W_features=True,T_features=True))
 assert len(trunc)==len(ids)
 dump(trunc,out,'truncated')
if __name__=='__main__':quality(Path(sys.argv[1]))
