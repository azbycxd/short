import shutil,hashlib,os,sys,subprocess,json,re,csv
from pathlib import Path
exp=Path('experiments/01')
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def original():
 root=Path('..')
 return {p.relative_to(root).as_posix():sha(p) for pat in ['*.py','*.md','*.json','*.csv','frozen/**/*','results/**/*','data/**/*','attribution/**/*'] for p in sorted(root.glob(pat)) if p.is_file()}
def setup():
 p=exp/'old.json'
 if not p.exists():
  old=original()
  for r in csv.DictReader(open('../manifest.csv',encoding='utf-8-sig')):
   assert old[r['path']]==r['sha256'],r
  p.write_text(json.dumps(old,indent=1))
 doc=(exp/'任务书.md').read_text('utf8')
 conf=json.loads(doc.split('~~~json'.replace('~',chr(96)))[1].split(chr(96)*3)[0])
 conf.update(strategy='rebound_reaccel',version='1.0',lot_unit='shares',money='fen',input='../data',extras='cache',post='2026-07-06',exclude_sme_before='2021-04-06',maturity=34,entry_delay_bars=0,strict_amount='unknown_after_post',cash_release='on_confirm',partial_round='lot',register=[l.strip('| ').split(' | ') for l in doc.splitlines() if re.match(r'^\| \d\d \|',l)])
 assert len(conf['register'])==14
 if not (exp/'plan.json').exists():(exp/'plan.json').write_text(json.dumps(conf,ensure_ascii=False,indent=2),'utf8')
 print('original ok',flush=True)
def old_replay(folder):
 d=folder/'legacy'; d.mkdir(parents=True,exist_ok=True)
 for pat in ['*.py','plan.json','data/market.parquet','data/basic.csv.gz','data/index.csv.gz','data/industry.parquet','data/industry/*gz','data/check/*','data/min/*.gz','data/bonus/*.gz','data/shares/*.gz']:
  for p in Path('..').glob(pat):
   dst=d/p.relative_to('..')
   dst.parent.mkdir(parents=True,exist_ok=True)
   if not dst.exists():shutil.copy2(p,dst)
 code="""
import events,features,analysis as a
events.create()
features.create()
b=a.Book()
x=b.active();valid=sum((z.code,z.T) in b.bars for z in x)
out=dict(W=len(b.ev),H=len(x),pass5=valid)
ev=list(b.ev[b.ev.pool=='signal'].itertuples())
for seg in ['train','select','check','whole']:
 s,t,eq,m=a.account(b,ev,seg)
 a.dump(t,a.Path('.'),seg+'_fills')
 a.dump(eq,a.Path('.'),seg+'_equity')
 ix=[z for z in ev if a.interval(b,seg)[0]<=z.W<=a.interval(b,seg)[1]]
 z,_,_=a.independent(b,ix,cut=a.interval(b,seg)[1])
 a.dump(z,a.Path('.'),seg+'_ind')
 out[seg]=s
print(out)
a.Path('check.json').write_text(a.json.dumps(out,default=str))
"""
 subprocess.run([sys.executable,'-B','-c',code],cwd=d,check=True)
if __name__=='__main__':
 setup()
 if 'old' in sys.argv:old_replay(exp)
 if 'verify' in sys.argv:assert original()==json.loads((exp/'old.json').read_text())

