from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import urllib.request as u, socket, json
urls={
'gh':'https://api.github.com/repos/noblechang/a-share-data/releases/latest',
'ghread':'https://raw.githubusercontent.com/noblechang/a-share-data/main/README.md',
'hf':'https://huggingface.co/api/datasets/panxy1019/qtrade',
'qq':'https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=sh600000,day,2015-01-01,2015-01-15,640,',
'sina':'https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData?symbol=sh600000&scale=5&ma=no&datalen=1023',
'east':'https://push2his.eastmoney.com/api/qt/stock/kline/get?secid=1.600000&klt=101&fqt=0&beg=20150101&end=20150202&fields1=f1,f2,f3&fields2=f51,f52,f53,f54,f55,f56,f57',
'bsfiles':'https://pypi.org/pypi/baostock/json',
'baostock':'https://baostock.com',
'gh2':'https://api.github.com/repos/iwerevip/free-stockdb_1/contents/',
'cninfo':'https://www.cninfo.com.cn/',
'tdx':'https://data.tdx.com.cn/tdxfin/gpcw.txt'
}
Path('data/probe').mkdir(exist_ok=True,parents=True)
def check(key):
 try:
  with u.urlopen(urls[key],timeout=12) as r: a=r.read(4000000)
  print(key,len(a),a[:100],flush=True)
  Path('data/probe/'+key).write_bytes(a)
 except Exception as e:print(key,e,flush=True)
with ThreadPoolExecutor(5) as e: list(e.map(check,urls))
