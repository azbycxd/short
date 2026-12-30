from .book import *
from core.evaluation import tail
def w_match(m,w):
 """Contemporaneous control universe. Matching consumes neither outcomes nor future eligibility."""
 a=m.ok&(m.st==0)&(m.c<=m.p['max_price_cny'])&(m.amt>=m.p['min_signal_amount_cny'])
 watch=collections.defaultdict(set)
 for r in w.itertuples():
  for i in range(r.W,r.end+1):watch[i].add(r.s)
 rows=[];evidence=[]
 def execution(s,i):
  if i>=m.n:return 'cut',None
  if m.trade[s,i]==0:return 'halt',None
  if not m.ok[s,i]:return 'missing?',None
  pc=m.pc[s,i];lower,upper=limits(pc,m.st[s,i],m.d[i])
  px=min(down(pc*1.01),upper-1,down(m.p['max_price_cny']))
  if m.eligible(s,i):return m.eligible(s,i),None
  if not isfinite(m.cap(s,i)[0]):return 'shares?',None
  if px/100*m.cap(s,i)[0]<m.p['min_total_cap_cny']:return 'size',None
  cash=m.p['cash_cny']*100;bp=m.p['friction_bps_each'];lot=m.p['lot_shares'];q=cash//px//lot*lot
  while q and buy(px,q,m.d[i],bp)>cash:q-=lot
  if not q:return 'lot',None
  if tick(m.o[s,i])>=px:return ('equal?' if tick(m.o[s,i])==px else 'above'),None
  price=tick(m.o[s,i]);cost=buy(price,q,m.d[i],bp)
  return 'filled',dict(s=s,day=i,price=price,q=q,paid=cost,P=px,confirmed=-1,budget=0,F=0,H=0,L=0,U=0,J=0)
 for i,g in w.groupby('W'):
  if i>=m.post:continue
  candidates=g[a[g.s,i]]
  if candidates.empty:continue
  uu={}
  for s in np.flatnonzero(a[:,i]):
   if m.eligible(s,i):continue
   cap=m.cap(s,i)[0]*m.c[s,i]
   if not cap>=m.p['min_total_cap_cny']:continue
   t=m.valid[s];t=t[t<=i][-20:]
   if len(t)<20:continue
   uu[s]=[cap,np.std(m.c[s,t]/m.pc[s,t]-1,ddof=1)]
  if not uu:continue
  rnk=pd.DataFrame(uu).T.rank(pct=True).T.to_dict('list');used=set()
  for z in candidates.itertuples():
   if z.s not in uu:continue
   snap,name,peers=m.peers(z.s,i)
   dists=[(.5*sum(abs(x-y) for x,y in zip(rnk[s],rnk[z.s])),s) for s in peers if s in uu and s not in watch[i] and s not in used]
   if not dists:evidence.append((z.id,'',name,np.nan));continue
   dist,r=min(dists);used.add(r)
   evidence.append((z.id,m.codes[r],name,dist))
   for side,s in [('W',z.s),('control',r)]:
    why,order=execution(s,i+1)
    for h in [1,3,5]:
     seg=next(k for k,(left,end) in periods(m).items() if left<=i<=end)
     end=periods(m)[seg][1]
     val=0;rate=0;uncertain=why.endswith('?') or why=='cut' or i+6>end
     if order and i+1<=end:
      ag=registry[m.p['strategy']](m.p,dict(bp=m.p['friction_bps_each'],cap=.01,stage='daily',fixed=h))
      x=holding(m,ag,order,end)
      val=x['pnl'];rate=val/order['paid'] if val is not None else None
      uncertain|=bool(x['unknown']) or val is None
     rows.append(dict(id=z.id,segment=seg,side=side,symbol=m.codes[s],i=i,h=h,why=why,net=np.nan if uncertain else val,rate=np.nan if uncertain else rate,q=order['q'] if order else 0,price=order['price'] if order else None))
 x=pd.DataFrame(rows);write(x,m.out/'w_control.parquet')
 write(pd.DataFrame(evidence,columns='id matched industry distance'.split()),m.out/'w_matches.csv')
 summaries=[]
 for (seg,h),u in x.groupby(['segment','h']):
  a=u[u.side=='W'].set_index('id');b=u[u.side=='control'].set_index('id');ok=a.net.notna()&b.net.notna()
  summaries.append(dict(segment=seg,h=h,pairs=len(a),known=ok.sum(),Wfilled=(a.q>0).sum(),Bfilled=(b.q>0).sum(),Wnet=a.net[ok].sum(),Bnet=b.net[ok].sum(),delta=(a.net-b.net)[ok].sum(),equal_rate=(a.rate-b.rate)[ok].mean()))
 write(pd.DataFrame(summaries),m.out/'w_summary.csv')
def forks(m,vs,trades):
 waits=[];alarms=[];common=[]
 for name,book in trades.items():
  if name not in ('M_E','H_E','M_SIMPLE'):continue
  ag=registry[m.p['strategy']](m.p,vs[name])
  for oid,r in book.items():
   for x in r['_closes']:
    i=x['i'];tag=dict(id=oid,variant=name,day=r['day'],W=r['W'],**x)
    if x['locked'] or i+2>=m.n:
     waits.append(dict(tag,skip='locked' if x['locked'] else 'cut'));continue
    a,b=[holding(m,ag,r,m.n-1,forced=j) for j in [i+1,i+2]]
    ok=a['pnl'] is not None and b['pnl'] is not None and not (a['unknown'] or b['unknown'])
    same=(a['exit_day'],a['exit_j'])==(b['exit_day'],b['exit_j'])
    waits.append(dict(tag,skip='unknown' if not ok else 'same' if same else '',A=a['pnl'],B=b['pnl'],delta=b['pnl']-a['pnl'] if ok and not same else np.nan,extra_days=b['exit_day']-a['exit_day']))
   y=next((x for x in r['_opens'] if x['first_alarm']),None)
   if not y:continue
   a,b,c=[holding(m,ag,r,m.n-1,once=mode) for mode in ('fast','repair','wait')]
   ok=all(u['pnl'] is not None and not u['unknown'] for u in (a,b,c))
   assert all(u['_sales']==[] or u['_sales'][0][0]>=y['i'] for u in (a,b,c))
   early=(a['sold']-tick(y['open'])*y['q']) if a['exit_day']==y['i'] else None
   band=np.searchsorted([.01,.02,.03,.05],-y['gap']+1e-8,side='right') if y['gap']<0 else -1
   alarms.append(dict(id=oid,variant=name,W=r['W'],**y,band=int(band),fast=a['pnl'],repair=b['pnl'],wait=c['pnl'],move=early,
    delta=b['pnl']-a['pnl'] if ok else np.nan,save=a['pnl']-c['pnl'] if ok else np.nan,after=c['pnl']-a['pnl'] if ok else np.nan,ok=ok))
 for name in ['M','H']:
  a=trades[name+'_D_price'];b=trades[name+'_E_price']
  for key in sorted(a.keys()&b.keys()):
   sellat=max(a[key]['day'],b[key]['day'])+3
   pair=[]
   for label,r in [(name+'_D_price',a[key]),(name+'_E_price',b[key])]:
    ag=registry[m.p['strategy']](m.p,dict(vs[label],fixed=sellat-r['day']))
    x=holding(m,ag,r,m.n-1)
    pair.append(x['pnl'] if not x['unknown'] else None)
   common.append(dict(id=key,arm=name,day=sellat,pD=a[key]['price'],pE=b[key]['price'],D=pair[0],E=pair[1]))
 write(pd.DataFrame(waits),m.out/'wait.parquet');write(pd.DataFrame(alarms),m.out/'alarm.parquet')
 write(pd.DataFrame(common),m.out/'joint_exit.csv')
def quintiles(m,ind,d):
 # Entry-only calibration: no future return enters cutpoints.
 x=d[d.arm=='M'];u=ind[ind.variant=='M_line_T3'].merge(x[['id','rally','giveback','speed','peer_up','flow','amount','sd_pc','peer_dn','eff_up','eff_dn','sequence']],on='id')
 bounds={};out=[];matched=[];rng=np.random.default_rng(m.p['seed'])
 valid=u[(u.q>0)&u.unknown.fillna('').eq('')&u.pnl.notna()]
 train=valid[valid.W<=periods(m)['train'][1]]
 for f in ['rally','giveback','speed','peer_up']:
  cuts=train[f].dropna().quantile([.2,.4,.6,.8]).values
  bounds[f]=cuts.tolist()
  for seg,(l,h) in periods(m).items():
   z=valid[valid.W.between(l,h-34)&(valid.exit_day<=h)].copy()
   z['band']=np.where(z[f].isna(),0,1+np.searchsorted(cuts,z[f]))
   for j in range(6):
    a=z[z.band==j]
    out.append(dict(feature=f,segment=seg,band=j,n=len(a),mean=a.pnl.mean(),total=a.pnl.sum(),es=tail(a.pnl),overall=z.pnl.mean(),lift=a.pnl.mean()-z.pnl.mean(),direction=j in ([1,2] if f=='giveback' else [4,5])))
   target=z[z.band.isin([1,2] if f=='giveback' else [4,5])]
   for r in target.itertuples():
    q=z[(z.id!=r.id)&(z.loss//2500==int(r.loss//2500))&(m.d[z.day.astype(int)].astype('datetime64[M]')==np.datetime64(m.d[int(r.day)],'M'))]
    b=q.iloc[rng.integers(len(q))] if len(q) else None
    matched.append([seg,f,r.id,b.id if b is not None else '',r.pnl,b.pnl if b is not None else np.nan])
 write(pd.DataFrame(out),m.out/'quintiles.csv')
 write(pd.DataFrame(matched,columns='segment feature id control net reference'.split()),m.out/'balance.csv')
 write(u,m.out/'factors.parquet')
 import json
 (m.out/'cuts.json').write_text(json.dumps(bounds,indent=2))
