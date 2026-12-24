from events import *
def records(k):
 for p in sorted((D/k).glob('*.json.gz')):
  for z in json.loads(gzip.decompress(p.read_bytes()))['result']['data']:
   code=z['SECUCODE'];c=code[-2:].lower()+'.'+code[:6]
   if not c.startswith(('sh.60','sz.00')):continue
   n=(z.get('NOTICE_DATE') or '')[:10]
   if k=='shares':
    e=z['END_DATE'][:10]
    if n and z.get('TOTAL_SHARES'):yield (c,e,n,z['TOTAL_SHARES'])
   else:
    e=z['EX_DIVIDEND_DATE'][:10]
    if n and n<e:yield (c,e,n,(z['PRETAX_BONUS_RMB'] or 0)/10,(z['BONUS_IT_RATIO'] or 0)/10)
def info():
 c=collections.defaultdict(list)
 for code,e,n,q in records('shares'):c[code].append((e,n,q))
 return {code:sorted(set(x),reverse=True) for code,x in c.items()}
def shares(c,name,date):
 for e,n,q in c.get(name,[]):
  if e<=date and n<date:return q,e,n
 return np.nan,'',''
def jobs(v=None):
 if v is None:v=pd.read_parquet(D/'events.parquet')
 c=info();mx=int(pd.read_parquet(D/'market.parquet',columns=['i']).i.max())
 pool=v.query('T>=0 & st==0 & lo<=30 & H<30 & (amt>=5e8 | (T>=@after & prevamt>=5e8))',local_dict={'after':md['2026-07-06']})
 rows=[]
 for z in pool.itertuples():
  cap=shares(c,z.code,dates[z.T])[0]
  if np.isfinite(cap) and min(z.hi,30)*cap<2e10:continue
  rows.append([z.code,dates[z.T-7],dates[min(mx,z.T+15)]])
 random.Random(522).shuffle(rows)
 with open('min.csv','w') as f:
  for r in rows:f.write(','.join(r)+'\n')
 print('potential',len(pool),'jobs',len(rows))
if __name__=='__main__':jobs()
