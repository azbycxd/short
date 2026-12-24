from pathlib import Path
import hashlib,sys,shutil,datetime,csv
def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def freeze(folder):
 folder.mkdir(parents=True,exist_ok=False)
 with (folder/'SHA256.txt').open('w',encoding='utf8') as f:
  for p in sorted([*Path('.').glob('*.py'),Path('plan.json'),Path('requirements.txt'),Path('追强实验任务书.md')]):
   shutil.copyfile(p,folder/p.name)
   print(digest(p),p.name,file=f)
 (folder/'time.txt').write_text(datetime.datetime.now().astimezone().isoformat())
def manifest(output,minute):
 with Path(output).open('w',newline='',encoding='utf-8-sig') as f:
  w=csv.writer(f);w.writerow(['path','bytes','saved_local','sha256'])
  for p in sorted(Path('data').rglob('*')):
   if not p.is_file() or p.name.endswith(('.temp','.part')) or p.suffix=='.tmp' or (not minute and p.parent.name=='min'):continue
   w.writerow([p.as_posix(),p.stat().st_size,datetime.datetime.fromtimestamp(p.stat().st_mtime).astimezone().isoformat(),digest(p)])
def verify(path):
 for z in csv.DictReader(open(path,encoding='utf-8-sig')):
  p=Path(z['path'])
  if p.parent==Path('data') and p.suffix in ['.parquet','.csv','.json']:continue
  assert digest(p)==z['sha256'],p
if __name__=='__main__':
 if sys.argv[1]=='manifest':manifest(sys.argv[2],len(sys.argv)>3)
 else:freeze(Path('frozen')/sys.argv[1])
