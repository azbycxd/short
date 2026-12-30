"""Post-freeze availability check, cannot alter the frozen input set."""
from fetch import *
socket.setdefaulttimeout(35)
connect()
try:
 day='2026-12-30'
 result=read(bars('sh.000300','2026-12-29',day))
 print('last complete daily benchmark',result[-1][:5],flush=True)
 p=Path('experiments/01/cutoff_probe')
 p.mkdir(exist_ok=True)
 with open(p/'last.csv','w',newline='') as f:csv.writer(f).writerows(result)
 if result[-1][0]==day:
  pool=read(bs.query_daily_history_k_AStock(day))
  print('day rows',len(pool),flush=True)
  with gzip.open(p/'tail.csv.gz','wt',encoding='utf8',newline='') as f:csv.writer(f).writerows(pool)
finally:bs.logout()
