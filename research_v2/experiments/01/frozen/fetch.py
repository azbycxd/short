"""Only public data, always write to a separate cache. No credentials."""
from pathlib import Path
import sys,time,os,json,datetime
assert Path('experiments/01/任务书.md').is_file()
import csv,gzip,socket,baostock as bs
root=Path('cache')
sys.path.append('..')
from collect import read,bars
from minutes import Reader
def connect():
 import baostock.common.context as ctx
 assert bs.login().error_code=='0'
 ctx.default_socket=Reader(ctx.default_socket)
def fetch(key,fn):
 p=root/(key+'.csv.gz')
 if p.exists():
  with gzip.open(p,'rt',encoding='utf8') as f:return list(csv.reader(f))
 p.parent.mkdir(parents=True,exist_ok=True)
 for n in range(3):
  try:
   r=read(fn())
   t=p.with_suffix('.part')
   with gzip.open(t,'wt',encoding='utf8',newline='',compresslevel=2) as f:csv.writer(f).writerows(r)
   t.replace(p)
   return r
  except Exception as ex:
   print(key,ex,flush=True)
   if n==2 or any(w in str(ex) for w in ['权限','次数','限制','频率','上限','拒绝']):raise
   time.sleep(5*(n+1));connect()
def ext():
 import supplement,inspect
 # Reuse legacy paging with destination isolated by working directory
 for k in ('shares','bonus'):
  for i in range(1,supplement.meta((k,2026,1))+1):supplement.meta((k,2026,i))
  print(k,i,flush=True)
def tail():
 a,b='2026-12-24','2026-12-30'
 days=fetch('index',lambda:bars('sh.000300',a,b))[1:]
 print('index',days,flush=True)
 for c in ['sh.000300','sz.000001']:
  for start,end in [('2026-12-10','2026-12-23'),('2018-05-02','2018-05-10')]:
   try:
    t=fetch('probe/'+c+'_'+start,lambda:bars(c,start,end,True));print(c,start,len(t),t[:2],flush=True)
   except ValueError:pass
 for d,*_ in days:
  rows=fetch('tail/'+d,lambda:bs.query_daily_history_k_AStock(d))
  print(d,len(rows),rows[:2],flush=True)
  if len(rows)<4000:break
 if days:
  fetch('basic',bs.query_stock_basic)
  fetch('industry/'+days[-1][0],lambda:bs.query_stock_industry(date=days[-1][0]))
def minutes():
 jobs=list(csv.reader(open('cache/jobs.csv',encoding='utf8')))
 t=time.time()
 for j,(c,a,b) in enumerate(jobs):
  k='min/'+c+'_'+a+'_'+b
  z=fetch(k,lambda:bars(c,a,b,True))
  if j<5 or j%50==0:print(j,len(jobs),c,a,b,len(z),int(time.time()-t),flush=True)
if __name__=='__main__':
 socket.setdefaulttimeout(75)
 if sys.argv[1]=='meta':ext()
 else:
  connect()
  try:{'tail':tail,'min':minutes}[sys.argv[1]]()
  finally:bs.logout()
