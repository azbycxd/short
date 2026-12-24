"""Only --resume goes online. Rebuild all derived observations in deterministic order."""
from pathlib import Path
import sys,subprocess,json,hashlib,datetime
from freeze import manifest,digest,verify
def step(*args):
 print(datetime.datetime.now().isoformat(timespec='seconds'),*args,flush=True)
 subprocess.run([sys.executable,'-u',*args],check=True)
def acquire():
 if not Path('data/probe/gh').exists():step('probe.py')
 if not Path('data/a-share-raw-v0.tar').exists():step('download.py')
 step('supplement.py');step('supplement.py','tail')
def derive():
 step('market.py');step('events.py');step('features.py');step('tests.py')
def daily(path):
 path.mkdir(parents=True,exist_ok=True)
 step('daily.py',str(path))
 step('audit.py',str(path))
 step('diagnostics.py',str(path))
 step('quality.py',str(path))
def finish(path):
 step('intraday.py',str(path))
 step('extra.py',str(path))
def compare(a,b):
 files=lambda p:{z.name:digest(z) for z in sorted(p.glob('*')) if z.suffix in ['.csv','.json']}
 l,r=files(a),files(b);report={name:l.get(name)==r.get(name) for name in sorted(set(l)|set(r))}
 Path('verification.json').write_text(json.dumps(dict(equal=report,hashes=r),indent=2))
 assert report and all(report.values()),[k for k,v in report.items() if not v]
 print('Identical files',len(report))
if __name__=='__main__':
 mode=sys.argv[1]
 if mode=='--resume':
  acquire();derive();step('minutes.py');manifest('manifest.csv',True)
  daily(Path('results'));finish(Path('results'))
 elif mode=='--offline':
  verify('manifest.csv')
  out=Path(sys.argv[2] if len(sys.argv)>2 else 'offline')
  if out.exists() and list(out.iterdir()):out=out.parent/(out.name+'_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
  derive();daily(out);finish(out);compare(Path('results'),out)
 elif mode=='--day':
  derive();manifest('daily_manifest.csv',False);daily(Path('results'))
 elif mode=='--minute':
  manifest('manifest.csv',True);finish(Path('results'))
 elif mode=='--verify':compare(Path('results'),Path(sys.argv[2]))
 else:raise SystemExit('choose --resume or --offline')
