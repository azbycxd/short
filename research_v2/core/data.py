"""Read-only historical sources. All day indexes refer to the exchange calendar."""
from pathlib import Path
import numpy as np,pandas as pd,json,gzip,collections,math,hashlib
from types import SimpleNamespace
from functools import lru_cache
def write(df,p):
 t=p.with_suffix('.tmp')
 if p.suffix=='.csv':df.to_csv(t,encoding='utf-8-sig',index=False)
 else:df.to_parquet(t,index=False,compression='zstd')
 t.replace(p)
def atomic(p,s):
 t=p.with_suffix('.tmp')
 t.write_text(s,'utf8');t.replace(p)
def records(folder,k):
 for p in sorted((folder/k).glob('*.json.gz')):
  for z in json.loads(gzip.decompress(p.read_bytes()))['result']['data']:
   c=z['SECUCODE'];c=c[-2:].lower()+'.'+c[:6]
   n=(z.get('NOTICE_DATE') or '')[:10]
   if n and k=='shares' and z.get('TOTAL_SHARES'):yield c,z['END_DATE'][:10],n,int(z['TOTAL_SHARES'])
   if n and k=='bonus':
    e=z['EX_DIVIDEND_DATE'][:10]
    if n<e:yield c,e,n,(z['PRETAX_BONUS_RMB'] or 0)/10,(z['BONUS_IT_RATIO'] or 0)/10,(z.get('PAY_DATE') or '')[:10]
class Market:
 def __init__(self,p,out,small=None):
  self.p=p;self.out=out;D=self.base=Path(p['input']);C=self.extra=Path(p['extras'])
  ix=pd.read_csv(D/'index.csv.gz')
  x=pd.read_parquet(D/'market.parquet',filters=[('code','in',small)] if small else None)
  add=[]
  for r in pd.read_csv(C/'index.csv.gz').itertuples(index=False):
   a=C/'tail'/(r.date+'.csv.gz')
   if not a.exists():break
   u=pd.read_csv(a)
   if len(u)<4000:break
   assert u.date.eq(r.date).all() and (u.adjustflag==3).all()
   u=u[u.code.str.startswith(('sh.60','sz.00'))]
   if small:u=u[u.code.isin(small)]
   u=u.copy();u['i']=len(ix);add.append(u[x.columns])
   ix.loc[len(ix)]=list(r)
  self.ix=ix;self.d=ix.date.to_numpy();self.md={d:i for i,d in enumerate(self.d)}
  self.n=len(ix);assert self.n==len(self.md)
  write(ix.assign(i=np.arange(self.n)),out/'calendar.csv')
  if add:x=pd.concat([x]+add,ignore_index=True)
  assert not x.duplicated(['code','i']).any()
  stocks=pd.read_csv(D/'basic.csv.gz').fillna('')
  if (C/'basic.csv.gz').exists():
   stocks=pd.concat([stocks,pd.read_csv(C/'basic.csv.gz').fillna('')]).drop_duplicates('code',keep='first')
  self.stocks=stocks[stocks.type==1].set_index('code')
  self.codes=sorted(x.code.unique());self.ids={v:i for i,v in enumerate(self.codes)}
  self.post=self.md[p['post']];self.merge=self.md[p['exclude_sme_before']]
  self.sme=np.array([s.startswith(('sz.002','sz.003')) for s in self.codes])
  self.start=np.array([self.d.searchsorted(self.stocks.loc[s,'ipoDate']) if s in self.stocks.index else self.n for s in self.codes])
  self.stop=np.array([self.d.searchsorted(self.stocks.loc[s,'outDate'] or '9999') if s in self.stocks.index else self.n for s in self.codes])
  self.sn=len(self.codes)
  idx=(x.code.map(self.ids).to_numpy(),x.i.to_numpy())
  for field,key in zip('open high low close preclose volume amount isST tradestatus'.split(),'o h l c pc v amt st trade'.split()):
   a=np.full((self.sn,self.n),np.nan);a[idx]=x[field].to_numpy()
   setattr(self,key,a)
  del x,idx
  self.ok=(self.trade==1)&(self.v>0)&(self.l>0)&(self.h>=np.maximum(self.o,self.c))&(self.l<=np.minimum(self.o,self.c))&(self.pc>0)
  self.f=np.full_like(self.c,np.nan)
  self.valid=[];gaps=[];stats=[]
  for s,code in enumerate(self.codes):
   t=np.flatnonzero(self.ok[s]);self.valid.append(t)
   self.f[s,t]=np.cumprod(np.r_[1.,self.c[s,t[:-1]]/self.pc[s,t[1:]]]) if len(t) else []
   left,right=self.start[s],self.stop[s]
   mask=np.isnan(self.trade[s])|((self.trade[s]==1)&~self.ok[s])
   for i in np.flatnonzero(mask[left:right])+left:gaps.append((code,self.d[i],self.trade[s,i]))
   stats.append((code,left,right,len(t),sum(self.trade[s]==0),np.sum(mask[left:right]),code in self.stocks.index))
  write(pd.DataFrame(gaps,columns=['code','date','trade']),out/'daily_gaps.parquet')
  write(pd.DataFrame(stats,columns='code ipo delist valid halted missing listed'.split()),out/'universe.csv')
  self.shares=collections.defaultdict(set);self.bonus={}
  for folder in (D,Path('data')):
   for c,e,n,v in records(folder,'shares'):
    if c in self.ids and (folder==D or max(e,n)>='2026-12-24'):self.shares[self.ids[c]].add((e,n,v))
   for c,e,n,v,a,pay in records(folder,'bonus'):
    if c in self.ids and e in self.md and (folder==D or e>='2026-12-24'):self.bonus[self.ids[c],self.md[e]]=v,a,pay,n
  self.shares={s:sorted(v,reverse=True) for s,v in self.shares.items()}
  # Separate audit feed only supplies payment timestamps. Ex-date values remain unchanged.
  import csv
  for file in sorted(Path('experiments/01/payout').glob('*.csv')):
   with file.open(encoding='utf-8-sig') as rf:
    for z in csv.DictReader(rf):
     key=(self.ids.get(z['code']),self.md.get(z['dividOperateDate']))
     if key in self.bonus and z.get('dividPayDate'):
      cash,split,_,n=self.bonus[key]
      self.bonus[key]=(cash,split,z['dividPayDate'],n)
  self.membership()
  self.bars={};self.qa={}
  print('market',self.n,self.sn,'gaps',len(gaps),flush=True)
 def membership(self):
  ind=[pd.read_parquet(self.base/'industry.parquet')]
  for root in [self.base,self.extra]:
   for p in sorted((root/'industry').glob('*.gz')):
    a=pd.read_csv(p);a['snapshot_date']=p.name[:10];ind.append(a)
  x=pd.concat(ind,ignore_index=True)
  x=x[x.code.isin(self.ids)&(x.industry.fillna('')!='')&(x.updateDate<=x.snapshot_date)]
  self.groups={};self.names={}
  for d,z in x.groupby('snapshot_date'):
   z=z.drop_duplicates('code',keep='last')
   self.names[d]={self.ids[t]:n for t,n in zip(z.code,z.industry)}
   self.groups[d]={k:np.array(sorted(self.ids[s] for s in u.code),int) for k,u in z.groupby('industry')}
  self.snaps=np.array(sorted(self.names))
 def peers(self,s,i):
  j=self.snaps.searchsorted(self.d[i])-1
  if j<0:return '','',np.empty(0,int)
  snap=self.snaps[j];name=self.names[snap].get(s,'')
  a=self.groups[snap].get(name,np.empty(0,int))
  return snap,name,a[(a!=s)&((i>=self.merge)|~self.sme[a])&(self.start[a]<=i)]
 @lru_cache(400000)
 def cap(self,s,i):
  d=self.d[i]
  for e,n,v in self.shares.get(s,()):
   if n<d and e<=d:return v,e,n
  return np.nan,'',''
 def eligible(self,s,i):
  if i<self.merge and self.sme[s]:return 'SME'
  if self.trade[s,i]==0:return 'halt'
  if not self.ok[s,i] or not np.isfinite(self.st[s,i]):return 'quote?'
  if self.st[s,i]:return 'ST'
  if i<self.start[s]+5:return 'IPO_or_list?'
  return ''
 def pool(self,s,i,px,amt):
  why=self.eligible(s,i)
  if why:return why
  if px>self.p['max_price_cny']:return 'price'
  if amt<self.p['min_signal_amount_cny']:return 'amount'
  v=self.cap(s,i)[0]
  if not np.isfinite(v):return 'shares?'
  if px*v<self.p['min_total_cap_cny']:return 'size'
  return '' if np.isfinite(amt) else 'amount?'
def endtime(j):
 if j<0:return '09:15' if j==-2 else '09:25'
 t=(575+5*j) if j<24 else 785+5*(j-24)
 return '%02d:%02d'%(t//60,t%60)
clock=np.array([int(endtime(j).replace(':','')) for j in range(48)])
def minutes(m):
 audit=[];dups=empty=0
 for root in (m.base,m.extra):
  for p in sorted((root/'min').glob('*.csv.gz')):
   c=p.name.split('_')[0]
   if c not in m.ids:continue
   s=m.ids[c]
   with gzip.open(p,'rt') as f:
    next(f)
    a=np.fromstring(''.join(r[11:].strip()+',' for r in f if len(r)>20),sep=',').reshape(-1,7)
   if not len(a):empty+=1;continue
   for part in np.split(a,np.flatnonzero(np.diff(a[:,0]//1e9))+1):
    v=str(int(part[0,0]))[:8];d=v[:4]+'-'+v[4:6]+'-'+v[6:]
    if d not in m.md:continue
    i=m.md[d];k=s,i;times=np.rint((part[:,0]%1e9)/1e5).astype(int)
    bars=np.full((48,6),np.nan)
    for t in np.intersect1d(times,clock) if not np.array_equal(times,clock) else []:
     if sum(times==t)==1:bars[clock==t]=part[times==t,1:]
    if np.array_equal(times,clock):bars=part[:,1:].copy()
    if k in m.bars:
     dups+=1
     if not np.array_equal(bars,m.bars[k],equal_nan=True):m.qa[k]='conflict'
     continue
    m.bars[k]=bars
    o,h,l,cl,q,amt=bars.T
    flags=''.join(f for f,a,b in zip('OHLC',[o[0],h.max(),l.min(),cl[-1]],[m.o[k],m.h[k],m.l[k],m.c[k]]) if abs(a-b)>.005)
    if not np.isfinite(bars).all() or len(part)!=48:flags+='clock'
    m.qa[k]=flags or 'OK'
    audit.append([c,d,len(part),m.qa[k],o[0],m.o[k],cl[-1],m.c[k],q.sum(),m.v[k],amt.sum(),m.amt[k],str(p)])
 write(pd.DataFrame(audit,columns='code date n flag barO O barC C barV V barA A src'.split()),m.out/'minutes.parquet')
 print('minutes',len(m.bars),dups,empty,collections.Counter(m.qa.values()).most_common(8),flush=True)
def good(b):
 return b is not None and np.isfinite(b).all() and (b[:,4:]>=0).all() and (b[:,1]>=np.maximum(b[:,0],b[:,3])).all() and (b[:,2]<=np.minimum(b[:,0],b[:,3])).all() and (b[:,2]>0).all()
