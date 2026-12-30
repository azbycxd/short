"""Audit-only timestamp query. Never feeds the frozen strategy."""
import baostock as bs
from fetch import connect,read,socket
import csv,time,pandas as pd
from pathlib import Path
out=Path('experiments/01/payout')
out.mkdir(exist_ok=True)
b=pd.read_parquet('../data/bonus.parquet')
dates=pd.read_csv('experiments/01/main/calendar.csv').date.tolist()
z=pd.read_parquet('experiments/01/main/signals.parquet')
e=z[z.bound].merge(b,on='code');e['pay']=e.date.map({v:i for i,v in enumerate(dates)})
u=e[(e.pay-e.D).between(1,15)]
socket.setdefaulttimeout(25)
connect()
try:
 for j,(code,year) in enumerate(sorted(set(zip(u.code,u.date.str[:4])))):
  p=out/(code+'_'+year+'.csv')
  if p.exists():continue
  try:r=read(bs.query_dividend_data(code,year,'operate'))
  except Exception as ex:print(ex);break
  if not j:print(r[0],r[1:2],flush=True)
  if not any('pay' in x.lower() or 'cashdate' in x.lower() for x in r[0]):print('no payment date');break
  with open(p,'w',encoding='utf-8-sig',newline='') as f:csv.writer(f).writerows(r)
  time.sleep(.2)
finally:bs.logout()
