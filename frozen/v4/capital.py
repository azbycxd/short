"""Public capital changes and implemented distributions by calendar year. No API keys."""
import json,gzip,time,datetime,sys
from pathlib import Path
from urllib.request import urlopen
from urllib.parse import urlencode
src='https://datacenter-web.eastmoney.com/api/data/v1/get?'
def page(kind,y,n):
 name,date,fields={'shares':('RPT_F10_EH_EQUITY','END_DATE','SECUCODE,END_DATE,NOTICE_DATE,TOTAL_SHARES,CHANGE_REASON,LISTING_DATE'),'bonus':('RPT_SHAREBONUS_DET','EX_DIVIDEND_DATE','ALL')}[kind]
 p=Path('data')/kind/f'{y}-{n:04}.json.gz'
 p.parent.mkdir(exist_ok=True,parents=True)
 if p.exists():return json.loads(gzip.decompress(p.read_bytes()))['result']
 q={'reportName':name,'columns':fields,'filter':f"({date}>='{y}-01-01')({date}<'{y+1}-01-01')",'sortColumns':date+',SECUCODE','sortTypes':'1,1','pageSize':1000,'pageNumber':n}
 for delay in [0,2,6]:
  try:
   time.sleep(delay)
   with urlopen(src+urlencode(q),timeout=24) as r:raw=r.read()
   d=json.loads(raw)
   if not d.get('result'):raise ValueError(str(d)[:240])
   tmp=p.with_suffix('.part')
   tmp.write_bytes(gzip.compress(raw,compresslevel=2));tmp.replace(p)
   return d['result']
  except Exception as e:
   print('error',kind,y,n,e,flush=True)
   if isinstance(e,ValueError) or '403' in str(e) or '429' in str(e):raise
 raise TimeoutError
if __name__=='__main__':
 for k in ['shares','bonus']:
  try:
   for yr in list(range(2026,2012,-1))+list(range(2012,2004,-1) if k=='shares' else []):
    d=page(k,yr,1)
    print(k,yr,d['pages'],d['count'],len(d['data']),str(d['data'][0])[:280],flush=True)
    for i in range(2,d['pages']+1):page(k,yr,i)
  except Exception as e:print(k,e,flush=True)
