import pandas as pd,urllib3,ssl,time,threading,shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import pyarrow.parquet as pq
root='https://huggingface.co/datasets/neigezhu/china-a-share-1min-ohlcv/resolve/main/data/stock_1m/'
out=Path('cache/min1');out.mkdir(exist_ok=True)
h=urllib3.PoolManager(maxsize=3,ssl_context=ssl.create_default_context())
stop=threading.Event()
def download(code):
 if stop.is_set():return
 p=out/(code+'.parquet')
 if p.exists():return
 url=root+code[:2].upper()+'/'+code[3:]+'.parquet'
 for delay in [0,5,15]:
  if stop.is_set():return
  try:
   time.sleep(delay+.2)
   r=h.request('GET',url,timeout=50,retries=urllib3.Retry(total=2,redirect=2,backoff_factor=3))
   if r.status in (401,403,429):
    print('stop',code,r.status,flush=True);stop.set();return
   if r.status!=200 or r.data[:4]!=b'PAR1':raise ValueError(r.status)
   t=p.with_suffix('.part');t.write_bytes(r.data)
   assert pq.ParquetFile(t).metadata.num_rows>0
   t.replace(p);return
  except Exception as e:
   if delay==15:print('error',code,type(e).__name__,flush=True)
if __name__=='__main__':
 x=pd.read_parquet('cache/pre/pool.parquet');x=x[x.bound & (x.D<2850)].copy()
 x['priority']=10*(x.arm=='H').astype(int)+5*(x.D>=1220).astype(int)+2*(x.C<=x.F).astype(int)
 x.loc[(x.arm!='H')&(x.low>=x.L)&(x.high<x.H)&(x.C>x.F),'priority']=-2
 x.loc[(x.arm=='H')&(x.C>x.F)&(x.high<x.U)&(x.C>x.O)&(x.C>x.pc)&(x.C-x.F+x.A<1.9),'priority']=-1
 jobs=list(x.sort_values(['priority','code']).code.unique())
 if not (out/'sh.600000.parquet').exists():shutil.copy2('cache/probe/600000.parquet',out/'sh.600000.parquet')
 t=time.time()
 with ThreadPoolExecutor(3) as ex:
  for j,r in enumerate(ex.map(download,jobs)):
   if stop.is_set():break
   if j%25==0:print(j,len(jobs),len(list(out.glob('*.parquet'))),int(time.time()-t),flush=True)
