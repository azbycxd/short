from fetch import *
socket.setdefaulttimeout(35)
connect()
try:
 end='2026-12-30'
 idx=read(bars('sh.000300','2026-12-24',end))
 print('latest index',idx[-1][:5])
 if idx[-1][0]==end:
  a=fetch('tail/'+end,lambda:bs.query_daily_history_k_AStock(end))
  print(len(a))
  if len(a)>=4000:
   with gzip.open(root/'index.new','wt',encoding='utf8',newline='') as f:csv.writer(f).writerows(idx)
   (root/'index.new').replace(root/'index.csv.gz')
finally:bs.logout()
