from .data import *
import pyarrow.parquet as pq
def minute_source(m,d):
 # A fixed predeclared source priority, independent of end-of-day comparisons.
 requests=collections.defaultdict(set)
 for z in d[d.bound].itertuples():
  requests[z.s].update(range(z.D-5,min(z.D+16,m.n)))
 audits=[];coverage=[];m.source={k:'Bao' for k in m.bars}
 for s,dates in requests.items():
  code=m.codes[s];p=m.extra/'min1'/(code+'.parquet')
  if not p.exists():continue
  days=sorted(i for i in dates if m.d[i]<'2026-08-07')
  if not days:continue
  # Read only requested security days. One 09:30 print plus 240 end labels.
  x=pd.read_parquet(p,columns=['timestamp','open','high','low','close','volume','turnover'])
  times=x.timestamp.to_numpy().astype('datetime64[m]').astype('int64')
  data=x.iloc[:,1:].to_numpy()
  for i in days:
   k=(s,i);day=m.d[i];t=np.datetime64(day,'m').astype('int64')
   a,b=np.searchsorted(times,[t+570,t+901])
   if b==a:continue
   stamps=times[a:b]-t;target=np.r_[570:691,781:901]
   if np.array_equal(stamps,target):v=data[a:b].copy()
   else:
    v=np.full((241,6),np.nan)
    for j in np.intersect1d(stamps,target):
     if (stamps==j).sum()==1:v[target==j]=data[a:b][stamps==j]
   v[:,:4]=np.round(v[:,:4],2)
   rows=v[1:].reshape(48,5,6)
   out=np.column_stack([rows[:,0,0],rows[:,:,1].max(axis=1),rows[:,:,2].min(axis=1),rows[:,-1,3],rows[:,:,4].sum(axis=1),rows[:,:,5].sum(axis=1)])
   auc=v[0]
   if auc[4]>0:
    out[0,0]=auc[0];out[0,1]=max(out[0,1],auc[1]);out[0,2]=min(out[0,2],auc[2]);out[0,4:]+=auc[4:]
   old=m.bars.get(k)
   delta=(abs(old[:,3]-out[:,3])>.005).sum() if old is not None else -1
   same=old is not None and abs(old[1,3]-out[1,3])<=.005
   flags=''.join(f for f,j,y in zip('OHLC',[out[0,0],out[:,1].max(),out[:,2].min(),out[-1,3]],[m.o[k],m.h[k],m.l[k],m.c[k]]) if abs(j-y)>.005)
   if not good(out):flags+='clock'
   audits.append([code,day,b-a,flags or 'OK',m.qa.get(k,''),delta,same,auc[4],out[:,4].sum()-m.v[k],out[:,5].sum()-m.amt[k],old[1,3] if old is not None else np.nan,out[1,3]])
   # When the first minute packet is absent at 09:35 keep the native stream all day.
   if good(out[:1]) and out[0,4]>0:
    m.bars[k]=out;m.qa[k]=flags or 'OK';m.source[k]='HF'
 write(pd.DataFrame(audits,columns='code date n flag original Cdiff match0940 auction_qty volume_delta amount_delta old0940 new0940'.split()),m.out/'cross_min.parquet')
 for z in d[d.bound].itertuples():
  for i in range(z.D-5,min(z.D+16,m.n)):
   k=z.s,i
   b=m.bars.get(k)
   coverage.append([z.id,z.arm,z.code,m.d[i],i-z.D,m.source.get(k,''),m.qa.get(k,''),m.trade[k]==0,good(b[:2]) if b is not None else False,good(b),m.amt[k],m.c[k]])
 write(pd.DataFrame(coverage,columns='id arm code date offset source audit halt early full amount close'.split()),m.out/'coverage.parquet')
 print('cross-min',len(audits),collections.Counter(m.source.values()),flush=True)
