from events import *
from urllib.request import urlopen
from urllib.parse import urlencode
import ssl,urllib3
def fetch():
 p=D/'check';p.mkdir(exist_ok=True)
 x=pd.read_parquet(D/'market.parquet')
 x=x[x.code.isin(['sh.600000','sh.600030','sh.600519','sh.600362','sh.600005','sz.000001','sz.000002','sz.002594','sz.000768','sz.002202'])].copy()
 x['last']=x.groupby('code').close.shift(1)
 x['halt']=x.groupby('code').tradestatus.shift(1)==0
 y=x[(x.tradestatus==1)&(x.i>245)]
 v=[]
 for exch in ['sh','sz']:
  for lo,hi in [('2016','2020'),('2024','2027')]:
   u=y[(y.code.str.startswith(exch))&(dates[y.i]>=lo)&(dates[y.i]<hi)]
   for name,mask in [('resume',u.halt),('upper',u.high>=u.preclose*1.0999),('lower',u.low<=u.preclose*.9001),('ex',abs(u.preclose-u['last'])>.009),('gap',abs(u.open/u.preclose-1)>.07),('normal',u.volume>0)]:
    for z in u[mask].head(1).itertuples():v.append((name,z.code,z.i))
 pool=urllib3.PoolManager(ssl_context=ssl.create_default_context())
 for name,c,i in v:
  a,b=dates[i-8],dates[i+3];key=f'{c}_{dates[i]}_{name}'
  for src,url in [('em','https://push2his.eastmoney.com/api/qt/stock/kline/get?'+urlencode(dict(secid=('1.' if c[0:2]=='sh' else '0.')+c[3:],klt=101,fqt=0,beg=a.replace('-',''),end=b.replace('-',''),fields1='f1,f2,f3',fields2='f51,f52,f53,f54,f55,f56,f57'))),('qq',f'https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={c.replace(".","")},day,{a},{b},640,')]:
   dest=p/(key+'.'+src)
   if dest.exists():continue
   try:
    r=pool.request('GET',url,timeout=12,retries=False)
    if r.status==200 and json.loads(r.data).get('data'):dest.write_bytes(r.data)
    if r.status in (403,429):return
   except Exception as e:print(e)
def verify(x):
 out=[]
 for p in sorted((D/'check').glob('*')):
  code,date,case=p.stem.split('_');j=json.loads(p.read_bytes())['data']
  raw=[s.split(',') for s in j['klines']] if p.suffix=='.em' else j[code.replace('.','')]['day']
  d=x[x.code==code].set_index('i'); found=[]
  for a in raw:
   if a[0] not in md or md[a[0]] not in d.index:continue
   z=d.loc[md[a[0]]];found.append(z.name)
   out.append([code,case,p.suffix,a[0],a[0]==date,max(abs(np.array(a[1:5],float)-[z.open,z.close,z.high,z.low])),float(a[5])*100-z.volume,float(a[6])-z.amount if p.suffix=='.em' else None,False])
  if case=='resume':
   out.append([code,case,p.suffix,dates[md[date]-1],False,None,None,None,md[date]-1 not in found and md[date]-1 not in d.index])
 return pd.DataFrame(out,columns='code case src date target max_price_diff volume_diff amount_diff suspended_absent'.split())
if __name__=='__main__':fetch()
