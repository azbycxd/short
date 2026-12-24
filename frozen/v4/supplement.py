import sys,time,os,gzip,json,threading,datetime
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from capital import src
from urllib.parse import urlencode
import urllib3,ssl
pool=urllib3.PoolManager(maxsize=3,ssl_context=ssl.create_default_context())
def meta(job):
 k,y,i=job
 name,date,fields={'shares':('RPT_F10_EH_EQUITY','END_DATE','SECUCODE,END_DATE,NOTICE_DATE,TOTAL_SHARES,CHANGE_REASON,LISTING_DATE'),'bonus':('RPT_SHAREBONUS_DET','EX_DIVIDEND_DATE','SECUCODE,EX_DIVIDEND_DATE,EQUITY_RECORD_DATE,IMPL_PLAN_NOTICE_DATE,PRETAX_BONUS_RATIO,BONUS_RATIO,IT_RATIO_DIVIDEND,TRANSFER_RATIO,PAY_DATE')}[k]
 if k=='bonus':fields='ALL'
 p=Path('data')/k/f'{y}-{i:04}.json.gz'
 p.parent.mkdir(exist_ok=True,parents=True)
 if p.exists():return json.loads(gzip.decompress(p.read_bytes()))['result']['pages']
 q={'reportName':name,'columns':fields,'filter':f"({date}>='{y}-01-01')({date}<'{y+1}-01-01')",'sortColumns':date+',SECUCODE','sortTypes':'1,1','pageSize':1000,'pageNumber':i}
 for delay in [0,3,6]:
  try:
   time.sleep(delay+.18)
   r=pool.request('GET',src+urlencode(q),timeout=25,retries=False)
   if r.status in (403,429):raise PermissionError(r.status)
   d=json.loads(r.data)
   if not d.get('result'):
    if fields!='ALL' and k=='bonus':
     print(str(d)[:120],flush=True);fields=q['columns']='ALL';continue
    raise ValueError(str(d)[:120])
   tmp=p.with_suffix('.temp')
   tmp.write_bytes(gzip.compress(r.data,compresslevel=2))
   if not p.exists():tmp.replace(p)
   return d['result']['pages']
  except (ValueError,PermissionError):raise
  except Exception as e:print('retry',job,e,flush=True)
 raise TimeoutError
def bulk():
 from collect import cache,bs,socket
 socket.setdefaulttimeout(65)
 assert bs.login().error_code=='0'
 days=[a[0] for a in cache('index',None)[1:] if a[0]>'2026-09-24']
 for i,d in enumerate(days):
  for j in range(4):
   try:
    x=cache('tail/'+d,lambda:bs.query_daily_history_k_AStock(d))
    assert len(x)>4000 and x[1][0]==d
    break
   except Exception as e:
    print(d,e,flush=True)
    if j==3 or '限制' in str(e):raise
    time.sleep(3)
    assert bs.login().error_code=='0'
  if i%10==0:print(d,len(x),x[:2],flush=True)
 for d in ['2026-09-01','2026-10-09','2026-11-02','2026-12-01']:
  cache('industry/'+d,lambda:bs.query_stock_industry(date=d))
 bs.logout()
if __name__=='__main__':
 if 'tail' in sys.argv:bulk()
 else:
  with ThreadPoolExecutor(3) as ex:
   for y in range(2026,2004,-1):
    for k in (['shares','bonus'] if y>=2015 else ['shares']):
     pages=meta((k,y,1))
     list(ex.map(meta,[(k,y,i) for i in range(2,pages+1)]))
     print(k,y,pages,flush=True)
