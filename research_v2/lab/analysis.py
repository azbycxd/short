from .book import *
from core.evaluation import paired,tail
import pyarrow.parquet as pq,pyarrow as pa
def prepare(m,w,d,vs):
 # Raw exchange highs and total traded value upper-bound possible crossings and size.
 z=d[d.bound].copy()
 groups={}
 for arm,u in z.groupby('arm'):
  groups[arm]=collections.defaultdict(list)
  for r in u.itertuples():groups[arm][r.D].append(r)
 return groups
def compare(m,w,d,vs,store):
 import gc
 out=m.out;ids=pd.Index(w.id);pos=ids.get_indexer
 cal=m.d[w.W];stocks=w.code.values;months=cal.astype('datetime64[M]')
 ind=pd.DataFrame(store['ind'])
 acc=pd.DataFrame(store['summary'])
 reasons=[];pairs=[];trials=[];details=[];labels=[];sides=[];attributes=[];mat={}
 # One outcome per W, even when no first crossing existed.

 writer=None;miss=w.status.eq('cut').values
 dindex={arm:u.set_index('id') for arm,u in d.groupby('arm')}
 for name,v in vs.items():
  a=ind[ind.variant==name].set_index('id')
  hit=np.zeros(len(w),bool);net=np.zeros(len(w));default=np.full(len(w),'no_D',object)
  x=dindex[v['arm']];j=pos(x.index)
  default[miss]='cut';net[miss]=np.nan;net[j]=0
  default[j]=np.where(x.gate.isin(['shares?','quote?']),'source?',np.where(x.gate.eq(''),'upper_bound',x.gate))
  # No model is claimed to have run on missing intraday index history.
  net[default=='source?']=np.nan
  j=pos(a.index);assert np.min(j)>=0 and a.index.is_unique
  default[j]=a.reason.to_numpy();hit[j]=(a.q>0).to_numpy()
  net[j]=np.where(a.q>0,a.pnl,np.where(a.reason.str.endswith('?')|a.reason.eq('cut'),np.nan,0))
  net[j[a.unknown.fillna('').ne('').values]]=np.nan
  mat[name]=NS(net=net,hit=hit)
  t=pa.Table.from_pandas(pd.DataFrame(dict(id=w.id,variant=name,reason=default,hit=hit,net=net)),preserve_index=False)
  if writer is None:writer=pq.ParquetWriter(out/'outcomes.tmp',t.schema,compression='zstd')
  writer.write_table(t)
  for seg,(lo,hi) in periods(m).items():
   sel=(w.W.values>=lo)&(w.W.values<=hi)
   known=sel&np.isfinite(net)&(w.W.values<=hi-m.p['maturity'])&(w.end.values<=hi)
   # Require a common maturity window, and do not import post-cutoff fills.
   known[j[(a.day>hi).values|((a.q>0)&(a.exit_day>hi)).values]]=False
   z=known&hit
   trials.append(dict(variant=name,segment=seg,W=sel.sum(),known=known.sum(),active=z.sum(),stocks=len(set(stocks[z])),months=len(set(months[z])),total=net[z].sum(),per_fill=net[z].mean() if z.any() else np.nan,es=tail(net[z]),all_filled=(hit&sel&(w.W.values<=hi-m.p['maturity'])).sum(),coverage=known.sum()/max(1,sel.sum())))
   reasons.extend([(name,seg,str(k),n) for k,n in collections.Counter(default[sel]).items()])
  for r in a[a.q>0].itertuples():
   z=x.loc[r.Index];u=w.iloc[ids.get_loc(r.Index)]
   if v['arm']!='H':
    labels.append(dict(id=r.Index,variant=name,W=u.W,D=z.D,buy=r.day,late=r.decision>=41 and r.decision<47,
      am=0<=r.decision<=23,close_failed=z.C<=z.F,never_H=u.HD<0 and u.status!='cut',early_exit=r.exit_day>=0 and (u.HD<0 and u.status!='cut' or u.HD>r.exit_day),
      cost_loss=bool(r.pnl is not None and r.pnl<=0 and r.pnl+r.fees>0),pnl=r.pnl))
 if writer:writer.close();(out/'outcomes.tmp').replace(out/'outcomes.parquet')
 mat['CASH']=NS(net=np.zeros(len(w)),hit=np.zeros(len(w),bool))
 comps=[('M_E','M_SIMPLE'),('M_E','H_E'),('M_D','M_E'),('H_D','H_E'),('M_D_price','M_E_price'),('H_D_price','H_E_price'),('DAILY_ONLY','DAILY_SIMPLE'),('DAILY_ONLY','DAILY_H'),('M_E_price','M_line'),('M_E','M_E_price'),('M_E_T3','M_E_price_T3')]
 comps+=[(a+'_T3',b+'_T3') for a,b in comps[:6]]
 comps+=[('M_E_price_T3','M_line_T3'),('M_line_T3','M_E_price_T3'),('M_highflat_T3','M_E_price_T3'),('M_E_equal','M_SIMPLE_equal'),('M_E_touch','M_SIMPLE_touch')]
 comps+=[(a,'CASH') for a in ['M_E','M_SIMPLE','H_E','M_D','H_D','DAILY_ONLY','DAILY_H','M_D_price','H_D_price']]
 for name in vs:
  if name not in ('M_E','H_E','M_SIMPLE','M_D','H_D','M_D_price','H_D_price') and not name.startswith('DAILY'):
   base=next((t for t in ['M_SIMPLE','M_D_price','H_D_price','H_E'] if name.startswith(t+'_')),'H_E' if name.startswith('H_') else 'M_E')
   if name.endswith('_T3') and base+'_T3'!=name:base+='_T3'
   if base!=name:comps.append((name,base))
 un={name:x.set_index('id') for name,x in ind.groupby('variant')}
 for seg,(lo,hi) in periods(m).items():
  scope=(w.W.values>=lo)&(w.W.values<=hi)
  if not scope.any():continue
  eligible=(w.W.values<=hi-m.p['maturity'])&(w.end.values<=hi)
  cache={}
  for name,a in mat.items():
   n=a.net.copy();n[~eligible]=np.nan
   if name in un:
    r=un[name];n[pos(r.index[(r.day>hi)|((r.q>0)&(r.exit_day>hi))])]=np.nan
   cache[name]=NS(net=n[scope],hit=a.hit[scope])
  for A,B in dict.fromkeys(comps):
   a,b=cache[A],cache[B]
   vals=paired(ids.values[scope],cal[scope],stocks[scope],a,b,m.d[lo],m.d[hi],m.p)
   pairs.append(dict(segment=seg,left_name=A,right_name=B,**vals))
   if B=='CASH':continue
   bi=np.isfinite(a.net)&np.isfinite(b.net)&(a.hit|b.hit)
   for key,ax,bx,ah,bh in zip(ids.values[scope][bi],a.net[bi],b.net[bi],a.hit[bi],b.hit[bi]):
    ra=un[A].loc[key] if ah else None;rb=un[B].loc[key] if bh else None
    side='both' if ah and bh else 'left' if ah else 'right'
    eff=[0.]*5
    if ah and bh:
     eff=[(rb.price-ra.price)*rb.q,(ra.q-rb.q)*(rb.sold/rb.q-ra.price),ra.sold-rb.sold*ra.q/rb.q,ra['div']-rb['div'],rb.fees-ra.fees]
     assert abs(sum(eff)-(ax-bx))<.01
    details.append([seg,A,B,key,side,ax,bx,ax-bx,*eff])
 write(pd.DataFrame(details,columns='segment A B id side netA netB delta entry size disposal dividends fees'.split()),out/'pairs.parquet')
 write(pd.DataFrame(labels),out/'failures.parquet')
 write(pd.DataFrame(reasons,columns='variant segment reason n'.split()),out/'reasons.csv')
 write(pd.DataFrame(trials),out/'trials.csv')
 write(pd.DataFrame(pairs),out/'pairs.csv')
 return pd.DataFrame(pairs)
