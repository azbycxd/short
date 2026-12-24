"""Public BaoStock records. A single anonymous session. Only completed replies are cached."""
import baostock as bs
import csv,gzip,time,sys,socket,random,os,datetime as dt
from pathlib import Path
root=Path('data')
end='2026-12-23'
def read(r):
 if r.error_code!='0':raise ValueError(r.error_code+' '+r.error_msg)
 res=[]
 while r.next():
  res.extend(r.data)
  r.cur_row_num=len(r.data)
 if r.error_code!='0':raise ValueError(r.error_code+' '+r.error_msg)
 return [r.fields]+res
def cache(path,fn):
 p=root/(path+'.csv.gz')
 if p.exists(): 
  with gzip.open(p,'rt',encoding='utf8') as f:return list(csv.reader(f))
 z=read(fn())
 p.parent.mkdir(exist_ok=True,parents=True)
 t=p.with_suffix('.part')
 with gzip.open(t,'wt',encoding='utf8',newline='',compresslevel=2) as f:csv.writer(f).writerows(z)
 t.replace(p)
 return z
def bars(c,s='2015-01-01',e=end,m=False):
 return bs.query_history_k_data_plus(c,('date,time,open,high,low,close,volume,amount' if m else 'date,open,high,low,close,preclose,volume,amount,turn,tradestatus,isST'),s,e,frequency='5' if m else 'd',adjustflag='3')
def run(mode):
 socket.setdefaulttimeout(35)
 assert bs.login().error_code=='0'
 stocks=cache('basic',bs.query_stock_basic)
 print(len(stocks),stocks[0:2])
 idx=cache('index',lambda:bars('sh.000300'))
 print('index',len(idx),idx[-1])
 if mode=='init':
  for key,f in [('bulk',lambda:bs.query_daily_history_k_AStock(end)),('industry',lambda:bs.query_stock_industry(date='2016-01-05')),('minute',lambda:bars('sh.600000','2016-01-04','2016-02-05',True)),('dividend',lambda:bs.query_dividend_data('sh.600000','2021','operate')),('shares',lambda:bs.query_profit_data('sh.600000',2021,1))]:
   try:
    z=cache('probe/'+key,f)
    print(key,len(z),z[:2])
   except Exception as e:print(e)
  codes=[z[0] for z in stocks[1:] if z[0].startswith(('sh.60','sz.00')) and z[4]=='1' and (not z[3] or z[3]>='2015-01-01')]
  random.Random(420).shuffle(codes)
  jobs=[('day/'+c,lambda c=c:bars(c)) for c in list(dict.fromkeys(['sh.600000','sz.000001','sz.000002','sh.600519','sh.600030','sz.002594','sh.600001','sh.600005']+codes))]
 elif mode=='industry':
  months={}
  for a,*_ in idx[1:]:months.setdefault(a[:7],a)
  jobs=[('industry/'+d,lambda d=d:bs.query_stock_industry(date=d)) for d in months.values()]
 elif mode.startswith('min'):
  with open(mode+'.csv') as f:rows=list(csv.reader(f))
  jobs=[('min/'+c+'_'+s+'_'+e,lambda c=c,s=s,e=e:bars(c,s,e,True)) for c,s,e in rows]
 elif mode=='div':
  with open('div.csv') as f:rows=list(csv.reader(f))
  jobs=[('div/'+c+'_'+y,lambda c=c,y=y:bs.query_dividend_data(c,y,'operate')) for c,y in rows]
 else:raise ValueError(mode)
 print('jobs',len(jobs),flush=True)
 bad=0;start=time.time()
 for i,(key,fn) in enumerate(jobs):
  if (root/(key+'.csv.gz')).exists():continue
  try:
   d=cache(key,fn)
   if i<8 or i%100==0:print(i,key,len(d),d[-1],round(time.time()-start,1),flush=True)
   bad=0
  except Exception as e:
   print('failed',key,str(e)[:180],flush=True);bad+=1
   if bad>=3 or any(x in str(e) for x in ['频率','权限','上限','限制','次数']):break
   time.sleep(3)
 bs.logout()
if __name__=='__main__':run(sys.argv[1])
