import ssl,urllib3,json
from pathlib import Path
http=urllib3.PoolManager(ssl_context=ssl.create_default_context())
for beg,end in [(20260701,20261031),(20240101,20240331),(20160101,20160229)]:
 p=Path('cache/probe/east'+str(end)+'.json')
 if p.exists():continue
 try:
  r=http.request('GET',f'https://push2his.eastmoney.com/api/qt/stock/kline/get?secid=1.000300&klt=5&fqt=0&beg={beg}&end={end}&fields1=f1,f2,f3&fields2=f51,f52,f53,f54,f55,f56,f57',retries=False,timeout=15)
  if r.status!=200:print(r.status);break
  x=json.loads(r.data);p.write_bytes(r.data)
  y=(x.get('data') or {}).get('klines',[])
  print(end,len(y),y[:1],y[-1:],flush=True)
 except Exception as e:print(e)
