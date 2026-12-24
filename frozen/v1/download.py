from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,time,socket,urllib.request as req
root=Path('data')
def snapshot():
 a=json.loads((root/'probe/gh').read_bytes())['assets'][0]
 p=root/a['name']
 tmp=p.with_suffix('.tmp')
 for attempt in range(4):
  if p.exists():break
  off=tmp.stat().st_size if tmp.exists() else 0
  try:
   if off<a['size']:
    with req.urlopen(req.Request(a['browser_download_url'],headers={'Range':f'bytes={off}-'} if off else {}),timeout=50) as r:
     print('snapshot',r.status,r.headers.get('Content-Length'),flush=True)
     with tmp.open('ab' if r.status==206 else 'wb') as f:
      while buf:=r.read(1024*1024):f.write(buf)
   if tmp.stat().st_size==a['size']:
    with tmp.open('rb') as f: assert 'sha256:'+hashlib.file_digest(f,'sha256').hexdigest()==a['digest']
    tmp.rename(p)
    print('snapshot sha256 verified',flush=True);break
  except Exception as e:print('snapshot',str(e)[:140],flush=True);time.sleep(4)
def baotest():
 import baostock as bs
 socket.setdefaulttimeout(20)
 a=bs.login()
 print('BS',a.error_code,flush=True)
 if a.error_code=='0':
  for c,s in [('sh.600000','2016-01-04'),('sz.000001','2026-12-23')]:
   for freq in ['d','5']:
    d=bs.query_history_k_data_plus(c,'date,open,high,low,close,preclose,volume,amount,turn,tradestatus,isST' if freq=='d' else 'date,time,open,high,low,close,volume,amount',s,s,frequency=freq,adjustflag='3')
    dm=d.get_data()
    print(d.error_code,c,s,freq,len(dm),dm.head(1).to_dict(),flush=True)
    dm.to_csv(root/'probe'/f'{c}.{freq}.csv',index=False)
  bs.logout()
def extras():
 for k,url in {'fields':'https://huggingface.co/datasets/panxy1019/qtrade/resolve/main/docs/FIELDS.md','minutes':'https://huggingface.co/api/datasets/adrianteller8838/StockChina-Minute','emshare':'https://datacenter-web.eastmoney.com/api/data/v1/get?reportName=RPT_F10_EH_EQUITY&columns=ALL&filter=(SECUCODE%3D%22600000.SH%22)&pageSize=100','sina_shares':'https://vip.stock.finance.sina.com.cn/corp/go.php/vCI_StockStructure/stockid/600000.phtml'}.items():
  try:
   p=root/'probe'/k
   if not p.exists():p.write_bytes(req.urlopen(url,timeout=15).read())
   print(k,p.stat().st_size,flush=True)
  except Exception as e:print(k,e,flush=True)
if __name__=='__main__':
 with ThreadPoolExecutor(3) as ex:list(ex.map(lambda f:f(),[snapshot,baotest,extras]))
