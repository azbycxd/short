"""Check breadth and timestamp coverage from public index sources."""
from pathlib import Path
import ssl,urllib3,json
http=urllib3.PoolManager(ssl_context=ssl.create_default_context())
for name,url in {
 'sina':'https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData?symbol=sh000300&scale=5&ma=no&datalen=1023',
 'east':'https://push2his.eastmoney.com/api/qt/stock/kline/get?secid=1.000300&klt=5&fqt=0&beg=20150101&end=20261230&fields1=f1,f2,f3&fields2=f51,f52,f53,f54,f55,f56,f57',
 'qq':'https://ifzq.gtimg.cn/appstock/app/kline/mkline?param=sh000300,m5,,1023'
}.items():
 p=Path('cache/probe/'+name+'.json')
 if p.exists():continue
 try:
  r=http.request('GET',url,retries=False,timeout=12)
  print(name,r.status,len(r.data),r.data[:130],flush=True)
  if r.status==200:json.loads(r.data);p.write_bytes(r.data)
 except Exception as exc:print(name,exc)
