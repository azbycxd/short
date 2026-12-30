from core.data import *
def pool(m,d):
 q=[]
 for z in d.itertuples():
  s,i=z.s,z.D
  v,e,n=m.cap(s,i)
  amt=m.amt[s,i];prev=m.amt[s,i-1]
  gate=m.pool(s,i,m.c[s,i],amt if i<m.post else np.nan)
  bound=(not m.eligible(s,i) and z.F<m.p['max_price_cny'] and (amt>=m.p['min_signal_amount_cny'] or (i>=m.post and prev>=m.p['min_signal_amount_cny'])) and (not np.isfinite(v) or min(m.p['max_price_cny'],m.h[s,i])*v>=m.p['min_total_cap_cny']-1))
  q.append([v,e,n,gate,bound,amt,prev,m.c[s,i],m.h[s,i],m.l[s,i],m.o[s,i],m.pc[s,i]])
 return pd.concat([d,pd.DataFrame(q,columns='shares effective notice gate bound amount prevamt C high low O pc'.split())],axis=1)
def need(m,d):
 hits=d[d.bound].copy();targets=[];ranges=collections.defaultdict(list);idx=[]
 for z in hits.itertuples():
  i=z.D;end=min(m.n-1,i+15);snap,name,peers=m.peers(z.s,z.W)
  targets.append([z.id,z.arm,z.code,m.d[i],m.d[i+1] if i+1<m.n else '',m.d[end],m.d[i-5],m.d[i-60],snap,name,[m.codes[k] for k in peers]])
  idx.append((i-60,i))
  if i>=m.md['2020-01-02']-15:
   for k in range(max(i-5,m.md['2020-01-02']),end+1):
    if (z.s,k) not in m.bars and m.trade[z.s,k]!=0:ranges[z.code].append((k,0 if z.arm!='H' else 1))
 write(pd.DataFrame(targets,columns='id arm code D E thru volume_from model_from snapshot industry peer_codes'.split()),m.out/'requests.parquet')
 def merge(vals):
  a=b=level=None
  for j,l in sorted(set(vals)):
   if a is None or j>b+1:
    if a is not None:yield a,b,level
    a=b=j;level=l
   b=j;level=min(level,l)
  if a is not None:yield a,b,level
 jobs=sorted([(level,-b,c,m.d[a],m.d[b]) for c,v in ranges.items() for a,b,level in merge(v)])
 print('potential',hits.groupby('arm').size().to_dict(),'jobs',len(jobs),sum(v[0]==0 for v in jobs),flush=True)
 write(pd.DataFrame([j[2:] for j in jobs],columns=['code','start','end']),m.out/'pending.csv')
 if m.out==Path('cache/pre'):
  with open('cache/jobs.csv','w',encoding='utf8') as f:
   for j in jobs:f.write(','.join(j[2:])+'\n')
if __name__=='__main__':
 out=Path('cache/pre');p=json.load(open('experiments/01/plan.json',encoding='utf8'));m=Market(p,out)
 x=pd.read_parquet(out/'minutes.parquet')
 m.bars={(m.ids[z.code],m.md[z.date]):1 for z in x.itertuples()}
 d=pool(m,pd.read_parquet(out/'D.parquet'));write(d,out/'pool.parquet')
 need(m,d)
