import ssl,urllib3,time
from pathlib import Path
h=urllib3.PoolManager(ssl_context=ssl.create_default_context())
root='https://huggingface.co/datasets/neigezhu/china-a-share-1min-ohlcv/resolve/main/'
for f in ['viewer/instrument_coverage.parquet','data/stock_1m/SH/600000.parquet']:
 dest=Path('cache/probe')/Path(f).name
 if dest.exists():continue
 try:
  a=h.request('GET',root+f,timeout=25,retries=urllib3.Retry(total=2,redirect=2,backoff_factor=3))
  print(f,a.status,len(a.data),a.data[:20],flush=True)
  if a.status!=200:break
  if a.data[:4]==b'PAR1':dest.write_bytes(a.data)
 except Exception as e:print(type(e).__name__,str(e)[:155]);break
