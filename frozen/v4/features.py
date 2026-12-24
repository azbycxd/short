from inputs import *
import checksource
def peers(x,v):
 codes=list(x.code.unique());ci={s:i for i,s in enumerate(codes)}
 prices=np.full((len(dates),len(ci)),np.nan)
 prices[x.i.to_numpy(),x.code.map(ci).to_numpy()]=(x.close*x.f).to_numpy()
 ind=pd.read_parquet(D/'industry.parquet')
 frames=[ind]
 for p in sorted((D/'industry').glob('*.gz')):
  # Use only snapshots present when the daily features were first sealed.
  if p.name[:10]>'2026-10-09':continue
  a=pd.read_csv(p);a['snapshot_date']=p.name[:10];frames.append(a)
 ind=pd.concat(frames,ignore_index=True)
 ind=ind[ind.code.isin(ci)&(ind.industry.fillna('')!='')&(ind.updateDate<=ind.snapshot_date)]
 bydate={}
 for date,d in ind.groupby('snapshot_date'):
  bydate[date]=(dict(zip(d.code,d.industry)),{k:np.array([ci[c] for c in g.code.unique()]) for k,g in d.groupby('industry')})
 snapshots=np.array(sorted(bydate));values=[]
 for z in v.itertuples():
  j=snapshots.searchsorted(dates[z.W],side='right')-1
  if j<0 or z.T<0:values.append({});continue
  day=snapshots[j];group,members=bydate[day];name=group.get(z.code)
  own=ci[z.code];k=int(z.K);m=members.get(name,np.array([],dtype=int));m=m[m!=own]
  a={'snapshot':day,'industry':name}
  for side,b,e in [('dn',z.G,k),('up',k,z.T)]:
   val=(prices[e,own]/prices[b,own]-1)*100
   a['index_'+side]=val-(ix.close.iat[e]/ix.close.iat[b]-1)*100
   obs=(prices[e,m]/prices[b,m]-1)*100;obs=obs[np.isfinite(obs)]
   a['n_'+side]=len(obs)
   if len(obs)>=5:a['peer_'+side]=val-np.median(obs)
  values.append(a)
 return pd.DataFrame(values,index=v.index),prices,ci,bydate
def blind(x,v,folder):
 sam=v[v['status']=='touch'].sample(20,random_state=637)
 q=v[v['status']=='touch']
 tests=[q[q.smaller.eq(True)],q[(q.O>q.H)&(q.C<=q.H)],q[q.Wtype=='time'],v[v.status=='broken'],q[q.C<q.Rlo]]
 sam=pd.concat([sam]+[a.head(1) for a in tests]);rows=[]
 for z in sam.itertuples():
  d=x[(x.code==z.code)&x.i.between(z.B,z.end)].copy()
  d['adjHigh']=d.high*d.f/d.f.iloc[-1]
  if z.T<0:d['adjHigh']=d.high*d.f/d.loc[d.i==z.W,'f'].iloc[0]
  d['id']=z.id;d['day']=dates[d.i];d['H']=z.H
  assert abs(d.loc[d.i<=z.W,'adjHigh'].max()-z.H)<1e-5
  assert (d.loc[(d.i>z.W)&(d.i<z.end),'adjHigh']<z.H+1e-6).all()
  if z.T>=0:assert d.adjHigh.iloc[-1]>z.H+1e-7
  rows.append(d)
 pd.concat(rows).to_csv(folder/'blind_bars.csv',index=False,encoding='utf-8-sig')
 sam.to_csv(folder/'blind.csv',index=False,encoding='utf-8-sig')
def create():
 x=getmarket();v=pd.read_parquet(D/'events.parquet')
 blind(x,v,D)
 checksource.verify(x).to_csv(D/'cross.csv',index=False)
 sh=info()
 a=pd.DataFrame([shares(sh,z.code,dates[z.T]) if z.T>=0 else (np.nan,'','') for z in v.itertuples()],columns=['shares','effective','notice'])
 pr,prices,ci,bd=peers(x,v)
 v=pd.concat([v,a,pr],axis=1)
 v['mv']=v.C*v.shares/1e8
 v['day']=dates[v.W]
 v['touch']=np.where(v['T']>=0,dates[v['T']],'')
 after=v.touch>='2026-07-06'
 v['amount_proxy']=after
 v['known_amount']=v.amt.where(~after,v.prevamt)
 v['pool']=np.select([v['T']<0,v.st.isna(),v.st!=0,v.C>30.000001,v.known_amount.isna(),v.known_amount<5e8,v.mv.isna(),v.mv<200-1e-7,~v.stood.eq(True)],['untriggered','status?','ST','price','amount?','turnover','shares?','size','close_fail'],default='signal')
 v.to_parquet(D/'features.parquet',index=False)
 print(v.pool.value_counts(),v[v.pool=='signal'].groupby(v.day.str[:4]).size())
 s=pd.DataFrame(records('bonus'),columns='code date notice cash stock'.split()).drop_duplicates()
 s.to_parquet(D/'bonus.parquet',index=False)
 jobs(v)
if __name__=='__main__':create()
