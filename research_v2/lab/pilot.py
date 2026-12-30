from .book import *
from .needs import pool
from .variants import variants
from core.data import Market,minutes,Path,json
from strategies.rebound_reaccel.shape import scan
from features.relative import closing
def pilot(m,out,d):
 checks=[]
 for p in sorted((m.base/'check').glob('*.qq')):
  c,date,case=p.stem.split('_');s=m.ids[c];i=m.md[date]
  rows=json.loads(p.read_bytes())['data'][c.replace('.','')]['day']
  row=next(x for x in rows if x[0]==date)
  diff=max(abs(np.array(row[1:5],float)-[m.o[s,i],m.c[s,i],m.h[s,i],m.l[s,i]]))
  volume=float(row[5])*100-m.v[s,i]
  v,e,n=m.cap(s,i)
  assert diff<.005 and abs(volume)<100 and (np.isnan(v) or e<=date and n<date)
  checks.append((c,date,case,diff,volume,v,e,n))
 write(pd.DataFrame(checks,columns='code date case price_diff volume_diff shares effective notice'.split()),out/'source.csv')
 eligible=d[(d.arm=='M')&d.bound&(d.gate=='')&(d.low>=d.L)&(d.high<d.H)&(d.C>d.F)]
 runs=[];v=variants(m.p)['DAILY_SIMPLE'];strat=registry[m.p['strategy']](m.p,v)
 for ex in ('sh','sz'):
  for z in eligible[eligible.code.str.startswith(ex)].head(18).itertuples():
   w,t,a,b=scan(m,z.s,z.D)
   assert any(r['id']==z.id and r['arm']=='M' for r in a)
   r=plan(m,strat,z,1000000)
   if not r['reason']:
    r=recheck(m,strat,z,r,1000000)
    if not r['reason']:r=execute(m,strat,r,1000000)
   if r['q']:
    y=holding(m,strat,r,min(m.n-1,r['day']+30),True)
    assert y['exit_day']>r['day'] and y['pnl']==sum(k[4] for k in y['_sales'])+y['div']-r['paid']
    assert r['paid']<=r['reserve']<=1000000
   runs.append((z.id,r['reason'],r['q'],r.get('reserve'),r.get('paid')))
 write(pd.DataFrame(runs,columns='id result q frozen cash_out'.split()),out/'pilot.csv')
 assert all(any(r[0].startswith(ex) and r[2] for r in runs) for ex in ('sh','sz'))
 print('pilot checks',len(checks),len(runs),flush=True)
if __name__=='__main__':
 p=json.load(open('experiments/01/plan.json',encoding='utf8'));out=Path('cache/pre');m=Market(p,out)
 d=pd.read_parquet(out/'pool.parquet')
 pilot(m,out,d)
 closing(m,d)
