from pathlib import Path
import io,gzip,tarfile,hashlib,json,os
import pandas as pd,numpy as np,pyarrow as pa,pyarrow.parquet as pq,duckdb
D=Path('data')
def unpack():
 if (D/'archive.parquet').exists():return
 p=D/'a-share-raw-v0.tar'
 with p.open('rb') as src:assert hashlib.file_digest(src,'sha256').hexdigest()=='9e5d9d7386f695f5b255b4d44adb435aec410c5df4276f8db44be111deed0d35'
 batch=[];w=None
 with tarfile.open(p) as t:
  for f in t:
   if not f.name.endswith('.parquet') or '._' in f.name:continue
   if 'industry_monthly' in f.name:
    (D/'industry.parquet').write_bytes(t.extractfile(f).read());continue
   if '/bars_daily/' not in f.name or not f.name.split('_')[-1].startswith(('60','00')):continue
   a=pq.read_table(io.BytesIO(t.extractfile(f).read()),use_threads=False)
   if not a.num_rows:continue
   assert a.column('code')[0].as_py().startswith(('sh.60','sz.00'))
   batch.append(a)
   if w is None:w=pq.ParquetWriter(D/'temp.pq',a.schema,compression='zstd')
   if len(batch)>=90:w.write_table(pa.concat_tables(batch));batch=[]
  if batch:w.write_table(pa.concat_tables(batch))
  w.close()
 (D/'temp.pq').replace(D/'archive.parquet')
def build(prelim=False):
 unpack()
 q=duckdb.connect()
 q.execute("set threads=5; set memory_limit='3GB'")
 idx=pd.read_csv(D/'index.csv.gz');idx['i']=np.arange(len(idx))
 q.register('idx',idx)
 u='select * from read_parquet(\'data/archive.parquet\')'
 tail=list(sorted((D/'tail').glob('*.gz')))
 if tail and not prelim:
  x=pd.concat([pd.read_csv(p,dtype=str) for p in tail],ignore_index=True)
  print(x.columns,x.iloc[0].to_dict(),len(x),flush=True)
  x=x[x.code.str.startswith(('sh.60','sz.00'))].copy()
  x['date']=x.date.astype(str)
  assert x.groupby('date').size().min()>2900
  assert sorted(x.date.unique())==list(idx.loc[idx.date>'2026-09-24','date'])
  q.register('tail',x);u+=' union all by name select * from tail'
 fields='open high low close preclose volume amount turn tradestatus isST'.split()
 sql='select code,i::integer as i,'+','.join('try_cast(t."'+c+'" as double) as "'+c+'"' for c in fields)+' from ('+u+') t join idx using(date) order by code,i'
 q.execute("copy ("+sql+") to 'data/market.parquet' (format parquet,compression zstd)")
 print(q.execute("select count(*),count(distinct code),max(i),count(*) filter(where tradestatus=0),count(*) filter(where isST=1) from 'data/market.parquet'").fetchone())
if __name__=='__main__':build()
