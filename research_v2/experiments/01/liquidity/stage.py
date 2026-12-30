"""Reuse original data adapters in batches while public minute files are arriving."""
from universe import *
import pickle,copy,time
from core.data import Market,minutes,write,good
from core.intraday import minute_source

WORK=HERE/'work'
WORK.mkdir(exist_ok=True)
def market():
    m=Market(P,WORK)
    assert np.array_equal(m.d,CAL)
    minutes(m)
    m.source={k:'Bao' for k in m.bars}
    return m

def supplement(m):
    tmp=copy.copy(m)
    tmp.base=CACHE
    tmp.extra=WORK
    tmp.out=WORK/'bao'
    tmp.out.mkdir(exist_ok=True)
    tmp.bars={}
    tmp.qa={}
    minutes(tmp)
    for k,v in tmp.bars.items():
        if k not in m.bars:
            m.bars[k]=v
            m.source[k]='Bao'
            m.qa[k]=tmp.qa[k]

def ingest(m,y,folder):
    tmp=copy.copy(m)
    tmp.extra=folder
    tmp.out=WORK/'packet'
    tmp.out.mkdir(exist_ok=True)
    tmp.bars=m.bars.copy()
    minute_source(tmp,y.assign(bound=True))
    for k,v in tmp.source.items():
        if v=='HF':
            m.source[k]=v
            m.bars[k]=tmp.bars[k]

def gaps(m,y):
    defects=[]
    for z in y[y.prefetch].itertuples():
        for i in range(z.E,min(m.n,z.E+14)):
            k=(z.s,i)
            if m.trade[k]==0:continue
            if not good(m.bars.get(k)):
                defects.append((z.id,z.code,m.d[i],i-z.E,z.fixed_q,'missing' if k not in m.bars else 'incomplete'))
    q=pd.DataFrame(defects,columns='id code date offset lot reason'.split())
    write(q,WORK/'missing.csv')
    jobs=q[q.date.ge('2020-01-01')].groupby(['id','code']).date.agg(['min','max']).reset_index()
    write(jobs[['code','min','max']],WORK/'extra.csv')
    print('gaps',len(q),'at E',len(q[q.offset.eq(0)]),'jobs',len(jobs),flush=True)

def build():
    y=pool()
    m=market()
    supplement(m)
    f=y[y.prefetch & y.E_date.lt('2026-08-07')]
    needed=set(f.code)
    for folder in [Path('cache'),CACHE]:
        while needed:
            codes=sorted(set(p.stem for p in (folder/'min1').glob('*.parquet')) & needed)
            done=folder!=CACHE or (WORK/'download.done').exists() or len(codes)==len(needed)
            if codes and (done or len(codes)>=40):
                ingest(m,f[f.code.isin(codes)],folder)
                needed-=set(codes)
                print('HF left',len(needed),flush=True)
            if done:break
            time.sleep(15)
    gaps(m,y)
    # A disposable same-machine checkpoint, built solely from the frozen files above.
    dest=WORK/'market.bin'
    with dest.with_suffix('.tmp').open('wb') as fp:pickle.dump(m,fp,5)
    dest.with_suffix('.tmp').replace(dest)
    print('ready',len(m.bars),flush=True)

if __name__=='__main__':build()
