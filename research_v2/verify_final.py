"""Run after lab run --offline --verify. No network. Keep supplemental checks in their own trees."""
import sys
def deny(event,args):
 if event in ('socket.connect','socket.bind','socket.sendto','socket.getaddrinfo'):raise PermissionError('offline')
sys.addaudithook(deny)
from setup01 import original,sha,exp
from lab.supplemental import extra
from lab.evidence import check
from lab.__main__ import dump,load,files,fingerprints
from pathlib import Path
import pandas as pd,numpy as np
def run(name):
 a=exp/'main';b=exp/name
 assert b.resolve().parent==exp.resolve() and b!=a
 assert fingerprints()==load(exp/'new_inputs.json')
 assert {p.name:sha(p) for p in sorted((exp/'payout').glob('*.csv'))}==load(exp/'pay_hash.json')
 ok={}
 for k,v in load(b/'verification.json').items():
  assert sha(a/k)==v[0]==v[1]==sha(b/k),k
  ok[k]=v[0]
 print('main',len(ok),flush=True)
 for src in (a,b):
  extra(src);check(src)
 left=exp/'main_checks';right=exp/(name+'_checks')
 diff={}
 for p in sorted(left.iterdir()):
  h=sha(p);assert h==sha(right/p.name),p
  diff[p.name]=h
 print('extra',len(diff),flush=True)
 old=load(exp/'old.json')
 assert original()==old
 print('old',len(old),flush=True)
 y=pd.read_parquet(a/'summary.parquet');x=pd.read_parquet(exp/'run_v1'/'summary.parquet')
 assert (x.variant==y.variant).all() and (x.segment==y.segment).all()
 delta=y[['variant','segment']].copy()
 for k in ['net','dd','n','first_gap']:delta[k+'_v1']=x[k];delta[k+'_final']=y[k]
 delta[(x.net!=y.net)|(x.dd!=y.dd)|(x.n!=y.n)|(x.first_gap!=y.first_gap)].to_csv(exp/'版本影响.csv',encoding='utf-8-sig',index=False)
 import pyarrow.parquet as pq
 rows=pq.ParquetFile(a/'outcomes.parquet').metadata.num_rows
 assert rows==len(pd.read_parquet(a/'W.parquet'))*len(load(exp/'variants.json'))
 dump(exp/'final.json',dict(files_verified=ok,checks_verified=diff,protected=len(old),outcomes=rows,net_changes=int((x.net!=y.net).sum()),count_changes=int((x.n!=y.n).sum()),offline=name,code={str(p):sha(p) for p in files()}))
if __name__=='__main__':run(sys.argv[1])
