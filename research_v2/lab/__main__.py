import os,sys,socket,argparse,shutil,datetime,time,json,hashlib
os.environ['OPENBLAS_NUM_THREADS']='1'
from pathlib import Path
from core.data import *
from core.intraday import minute_source
from lab.variants import variants
from lab.needs import pool,need
from lab.book import *
from lab.pilot import pilot
from lab.analysis import prepare,compare
from lab.diagnostic import forks,w_match,quintiles
from lab.checks import tests
from lab.audit import verify
from strategies.rebound_reaccel.shape import discover
from features.relative import closing
from setup01 import sha
home=Path('experiments/01')
def dump(p,value):atomic(p,json.dumps(value,indent=2,ensure_ascii=False,default=str))
def load(p):return json.loads(p.read_text('utf8'))
def status(out,msg):
 line=str(datetime.datetime.now().astimezone().isoformat(timespec='seconds'))+' '+str(out)+' '+msg
 target=Path('STATUS.md')
 atomic(target,target.read_text('utf8')+'\n- '+line+'\n')
 print(line,flush=True)
def files():
 return sorted([p for a in ['lab','core','strategies','features','tests'] for p in Path(a).rglob('*.py')]+list(Path('.').glob('*.py'))+[home/'任务书.md',home/'plan.json',home/'variants.json',Path('实验审查.md'),Path('requirements.txt')])
def freeze(p):
 assert (Path('cache/pre')/'pilot.csv').exists()
 folder=home/'frozen'
 folder.mkdir(exist_ok=False)
 dump(home/'variants.json',variants(p))
 for f in files():
  dest=folder/f;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,dest)
 dump(home/'freeze.json',dict(at=str(datetime.datetime.now().astimezone()),python=sys.version,old='56ecf2786d2fb4926d069663e37066b5ef3c22b5',hashes={str(f):sha(f) for f in files()}))
 status(folder,'已冻结规则、切分、试验和初版源码。下步运行 run --stage prepare，再用 run --resume。')
def fingerprints():
 raw=[f for a in ['cache','data'] for f in Path(a).rglob('*') if f.is_file() and 'pre' not in f.parts and f.suffix!='.part']
 return {str(f):sha(f) for f in sorted(raw)}
def stages(out,p,resume,early,offline):
 start=time.time();out.mkdir(parents=True,exist_ok=True)
 vs=variants(p);assert vs==load(home/'variants.json')
 assert p['money']=='fen' and p['lot_unit']=='shares' and p['version']=='1.0' and p['commission_each']==.00025 and p['commission_min_cny']==5
 def done(label):return resume and (out/(label+'.ok')).exists()
 def finish(label):
  atomic(out/(label+'.ok'),'ok');status(out,label+' 完成')
 def read(name):return pd.read_parquet(out/(name+'.parquet'))
 status(out,'读取冻结配置与历史名录，核对输入可用性。')
 required=['../data/market.parquet','../data/basic.csv.gz','../data/index.csv.gz','cache/index.csv.gz','../data/industry.parquet','cache/jobs.csv']
 dump(out/'availability.json',{k:Path(k).exists() for k in required});assert all(Path(k).exists() for k in required)
 if not early:
  assert {f.name:sha(f) for f in sorted((home/'payout').glob('*.csv'))}==load(home/'pay_hash.json')
  version=fingerprints()
  if not (home/'new_inputs.json').exists():
   assert not offline
   dump(home/'new_inputs.json',version)
  else:assert version==load(home/'new_inputs.json'),'inputs changed'
 m=Market(p,out)
 if not done('events'):
  w,d=discover(m);d=pool(m,d);write(d,out/'pool.parquet');pilot(m,out,d);finish('events')
 else:w=read('W');d=read('pool')
 if not done('features'):
  d=closing(m,d);finish('features')
 else:d=read('signals')
 if not done('watch'):
  w_match(m,w);finish('watch')
 if early:return
 minutes(m);minute_source(m,d);need(m,d)
 dump(out/'tests.json',tests(m,w,d,vs));finish('inputs')
 groups=prepare(m,w,d,vs)
 if not done('accounts'):
  store=collections.defaultdict(list);trades={}
  for j,(name,v) in enumerate(vs.items()):
   agent=registry[p['strategy']](p,v)
   by=groups[v['arm']]
   rows,book=independent(m,agent,[z for a in by.values() for z in a],name,store,name in ('M_E','H_E','M_SIMPLE'))
   if name in ('M_E','H_E','M_SIMPLE','M_D_price','M_E_price','H_D_price','H_E_price'):trades[name]=book
   store['ind'].extend(rows)
   for seg in periods(m):store['summary'].append(portfolio(m,agent,by,seg,name,store))
   if j%15==0:print(name,j,int(time.time()-start),flush=True)
  savebook(out,store)
  forks(m,vs,trades)
  quintiles(m,pd.DataFrame(store['ind']),d);finish('accounts')
  del store,trades
 if not done('pairs'):
  compare(m,w,d,vs,{k:read(k) for k in ['ind','summary']});finish('pairs')
 dump(out/'audit.json',verify(m,vs));finish('audit')
 from lab.report import publish
 publish(out,p,vs)
 finish('report')
def compare_offline(out,main):
 checks={}
 for f in sorted(main.iterdir()):
  if f.suffix not in ('.parquet','.json','.md','.csv'):continue
  g=out/f.name
  a=sha(f);b=sha(g) if g.exists() else None
  mode='identical' if a==b else 'different'
  if a!=b and b and f.suffix=='.parquet':
   if pd.read_parquet(f).equals(pd.read_parquet(g)):mode='table_equal'
  checks[f.name]=[a,b,mode]
 dump(out/'verification.json',checks)
 assert all(k[2]!='different' for k in checks.values()),[k for k,v in checks.items() if v[2]=='different']
 status(out,'离线独立重跑通过，校验表数 '+str(len(checks)))
def main():
 cli=argparse.ArgumentParser();cli.add_argument('cmd',choices=['run','freeze']);cli.add_argument('--resume',action='store_true');cli.add_argument('--offline',action='store_true');cli.add_argument('--verify',action='store_true');cli.add_argument('--stage');cli.add_argument('--config',default='experiments/01/plan.json');cli.add_argument('--out')
 args=cli.parse_args();p=load(Path(args.config))
 if args.cmd=='freeze':return freeze(p)
 if args.offline:
  def deny(action,params):
   if action in ('socket.connect','socket.getaddrinfo','socket.sendto','socket.bind'):raise PermissionError('offline')
  sys.addaudithook(deny)
 out=home/(args.out or (('offline_'+datetime.datetime.now().strftime('%m%d_%H%M%S')) if args.offline else 'main'))
 assert out.resolve().parent==home.resolve()
 if args.offline:assert not out.exists()
 stages(out,p,args.resume,args.stage=='prepare',args.offline)
 if args.verify and args.offline:compare_offline(out,home/'main')
if __name__=='__main__':main()
