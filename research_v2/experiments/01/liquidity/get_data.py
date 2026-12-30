"""Only public minute bars for the fixed universe. Isolated cache."""
from universe import *
import time,ssl,urllib3,socket,threading,pyarrow.parquet as pq
from concurrent.futures import ThreadPoolExecutor
def hf(y):
    import stockminutes as api
    api.out=CACHE/'min1'
    api.out.mkdir(exist_ok=True)
    q=y[y.prefetch & y.E_date.lt('2026-08-07')].sort_values(['fixed_q','E'],ascending=[False,True])
    codes=[s for s in q.code.unique() if not Path('cache/min1',s+'.parquet').exists() and not (api.out/(s+'.parquet')).exists()]
    print('HF requested',len(codes),flush=True)
    if not codes:return
    c=codes[0]
    url=api.root+c[:2].upper()+'/'+c[3:]+'.parquet'
    r=api.h.request('GET',url,timeout=45,retries=urllib3.Retry(total=2,redirect=2,backoff_factor=1))
    print(c,r.status,len(r.data),flush=True)
    if r.status!=200 or r.data[:4]!=b'PAR1':raise ValueError(r.status)
    dest=api.out/(c+'.parquet')
    dest.write_bytes(r.data)
    assert pq.ParquetFile(dest).metadata.num_rows
    start=time.time()
    with ThreadPoolExecutor(3) as ex:
        for j,_ in enumerate(ex.map(api.download,codes[1:]),2):
            if api.stop.is_set():break
            if j%40==0 or j==len(codes):print('HF',j,len(codes),int(time.time()-start),flush=True)
def bao(y,extra=False):
    import fetch
    fetch.root=CACHE
    socket.setdefaulttimeout(70)
    if extra:
        jobs=pd.read_csv(HERE/'work/extra.csv').values.tolist()
    else:
        jobs=[(z.code,CAL[max(z.D,int(CAL.searchsorted('2026-08-07')))],CAL[min(z.D+16,len(CAL)-1)])
              for z in y[y.prefetch & (y.D+16>=CAL.searchsorted('2026-08-07'))].itertuples()]
    jobs=[j for j in jobs if not (CACHE/'min'/('_'.join(j)+'.csv.gz')).exists()]
    print('bao requests',len(jobs),flush=True)
    if not jobs:return
    fetch.connect()
    try:
        for c,a,b in jobs:
            data=fetch.fetch('min/'+c+'_'+a+'_'+b,lambda:fetch.bars(c,a,b,True))
            print(c,a,b,len(data),flush=True)
    finally:
        fetch.bs.logout()
def pay():
    import csv,fetch
    import baostock as bs
    # Expanded holdings not covered by 01's original payment cache.
    d=CACHE/'pay'
    d.mkdir(exist_ok=True)
    eligible={(z.code,CAL[z.i][:4]) for z in pd.read_parquet(HERE/'work/replay/rights.parquet').itertuples()}
    todo=[(c,y) for c,y in sorted(eligible) if not any((p/(c+'_'+y+'.csv')).exists() for p in [d,HERE.parent/'payout'])]
    print('pay requests',len(todo),flush=True)
    if not todo:return
    socket.setdefaulttimeout(30)
    fetch.connect()
    try:
        for c,y in todo:
            r=fetch.read(bs.query_dividend_data(c,y,'operate'))
            with (d/(c+'_'+y+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(r)
            time.sleep(.2)
    finally:bs.logout()

if __name__=='__main__':
    y=pool()
    if sys.argv[1]=='hf':hf(y)
    elif sys.argv[1]=='pay':pay()
    else:bao(y,sys.argv[1]=='extra')
